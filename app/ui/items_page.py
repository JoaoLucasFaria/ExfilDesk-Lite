"""Lightweight item encyclopedia page for Tarkov Wiki Lite.

This page never interacts with the game. Item data comes from the public API;
quest requirements are read from the existing local PvP/PvE quest caches.
"""

from __future__ import annotations

import html
from datetime import datetime
from collections import OrderedDict
from collections.abc import Callable
from urllib.parse import urlparse

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.models.game_modes import is_seasonal
from app.ui import desktop_theme as theme
from app.ui.quests_presentation import QuestBrowserSplitter
from app.ui.key_details_html import key_details_html
from app.ui.guide_viewer import GuideDialog
from app.services.item_key_guides import KEY_FIELDS
from app.services.item_browser import ITEM_ID_PATTERN, ItemBrowser
from app.services.item_spawn_locations import ItemSpawnLocations
from app.services.item_loot_guides import get_container_guide
from app.services.trader_price_catalog import TraderPriceCatalog
from app.services.trader_purchase_offers import TraderPurchaseOffers
from app.services.item_recipe_catalog import ItemRecipeCatalog, resolve_recipe_source_name
from app.services.item_hideout_requirements import ItemHideoutRequirements
from app.services.item_image_decoder import decode_item_pixmap
from app.services.item_requirements import extract_item_requirements
from app.services.item_requirement_summary import (
    get_item_requirements,
    summarize_quest_requirements,
)


IMAGE_LIMIT_BYTES = 3 * 1024 * 1024
IMAGE_CACHE_SIZE = 12
IMAGE_TARGET_SIZE = 144


def esc(value: object) -> str:
    """Escape dynamic values for insertion into QTextBrowser HTML."""
    return html.escape(str(value), quote=True)


class ItemsPage(QWidget):
    """Item search, item details and general quest requirements."""

    def __init__(
        self,
        api,
        cache,
        initial_mode: str = "regular",
        open_quest: Callable[[str, str], None] | None = None,
        parent: QWidget | None = None,
        *, hideout_catalog: ItemHideoutRequirements | None = None, item_thumbnails=None,
        key_catalog=None, guide_images=None,
    ) -> None:
        super().__init__(parent)

        self.api = api
        self.cache = cache
        self.thumbnails = item_thumbnails
        self.key_catalog = key_catalog
        self.guide_images = guide_images
        cache_dir = cache.cache_dir
        self.browser = ItemBrowser(
            api,
            cache_path=cache_dir / "items_search_index_en.json",
        )
        self.open_quest = open_quest
        self.trader_prices = TraderPriceCatalog(
            cache_dir, self
        )
        self.trader_prices.updated.connect(self._on_trader_prices_updated)
        self.purchase_offers = TraderPurchaseOffers(
            api, cache_dir
        )
        self.recipes = ItemRecipeCatalog(
            api, cache_dir
        )
        self.hideout_requirements = hideout_catalog or ItemHideoutRequirements(
            api, cache_dir
        )
        self.spawn_locations = ItemSpawnLocations(
            api, cache_dir / "item_spawn_locations"
        )
        self._where_requested = False
        self._where_view = "all"  # all, containers, loose
        self._where_show_more = False
        self._recipe_show_all = False
        self._recipe_names: dict[str, str] = {}
        self._recipe_names_length = -1
        self._started = False
        self._direct_item = False
        self._quest_summaries: dict[str, list[dict] | None] = {}

        # Small decoded-image cache, separate from JSON detail caching.
        self._image_cache: OrderedDict[str, QPixmap] = OrderedDict()
        self._image_reply = None
        self._image_generation = 0
        self._image_item_id: str | None = None
        self._image_candidates: list[str] = []
        self._image_errors: list[str] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(8)
        banner = QFrame()
        banner.setProperty("role", "card")
        banner_layout = QVBoxLayout(banner)
        banner_layout.setContentsMargins(12, 8, 12, 8)
        banner_layout.setSpacing(5)
        title = QLabel("Items")
        title.setProperty("role", "sectionTitle")
        banner_layout.addWidget(title)

        toolbar = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by item name or short name...")
        toolbar.addWidget(self.search_input, 1)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("PvP requirements", "regular")
        self.mode_combo.addItem("PvE requirements", "pve")
        if is_seasonal(initial_mode):
            self.mode_combo.addItem("Seasonal PvP requirements", initial_mode)
        chosen_mode = self.mode_combo.findData(initial_mode)
        if chosen_mode >= 0:
            self.mode_combo.setCurrentIndex(chosen_mode)
        toolbar.addWidget(self.mode_combo)

        self.refresh_button = QPushButton("Refresh")
        toolbar.addWidget(self.refresh_button)
        banner_layout.addLayout(toolbar)
        root.addWidget(banner)

        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(350)
        self.search_timer.timeout.connect(self._start_search)
        self.search_input.textChanged.connect(self._schedule_search)
        self.refresh_button.clicked.connect(self._start_search)
        self.mode_combo.currentIndexChanged.connect(self._render_details)

        splitter = QuestBrowserSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)

        self.results_status = QLabel("Open Items to search the item catalog.")
        self.results_status.setProperty("role", "muted")
        self.results_status.setWordWrap(True)
        left_layout.addWidget(self.results_status)

        self.items_list = QListWidget()
        self.items_list.setObjectName("CatalogResults")
        self.items_list.setAccessibleName("Item search results")
        self.items_list.setMouseTracking(True)
        self.items_list.setAlternatingRowColors(True)
        self.items_list.setMinimumHeight(72)
        self.items_list.currentItemChanged.connect(self._select_item)
        left_layout.addWidget(self.items_list, 1)

        pagination = QHBoxLayout()
        self.previous_button = QPushButton("Previous")
        self.previous_button.clicked.connect(self._previous_page)
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(self._next_page)
        self.page_label = QLabel("Page 1")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pagination.addWidget(self.previous_button)
        pagination.addWidget(self.page_label, 1)
        pagination.addWidget(self.next_button)
        left_layout.addLayout(pagination)
        splitter.addWidget(left)

        right = QFrame()
        right.setProperty("role", "card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(8, 8, 8, 8)
        right_layout.setSpacing(10)

        header = QHBoxLayout()
        self.image_label = QLabel("No image")
        self.image_label.setFixedSize(84, 84)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setProperty("role", "catalogImage")
        header.addWidget(self.image_label)

        self.item_title = QLabel("Select an item")
        self.item_title.setWordWrap(True)
        self.item_title.setTextFormat(Qt.TextFormat.PlainText)
        self.item_title.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.item_title.setProperty("role", "identity")
        header.addWidget(self.item_title, 1)
        right_layout.addLayout(header)

        self.details = QTextBrowser()
        self.details.document().setDefaultStyleSheet(theme.CATALOG_DETAIL_CSS)
        self.details.setMinimumHeight(64)
        self.details.setOpenLinks(False)
        self.details.setOpenExternalLinks(False)
        self.details.anchorClicked.connect(self._open_link)
        self.details.setHtml(
            "<p>Search for an item, then select it to view its details.</p>"
        )
        right_layout.addWidget(self.details, 1)
        splitter.addWidget(right)

        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([330, 560])
        root.addWidget(splitter, 1)

        self.status = QLabel("Data is loaded on demand from the public API.")
        self.status.setProperty("role", "muted")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self._update_pagination()

    def ensure_loaded(self) -> None:
        """Lazy-load the first page only when the tab is opened."""
        if not self._started:
            self._started = True
            self._start_search()

    def open_item(self, item_id: str, name: str) -> bool:
        """Select an exact catalog ID and use the normal item details loader."""
        if not ITEM_ID_PATTERN.fullmatch(item_id):
            return False
        self._started = self._direct_item = True
        self.search_input.clear()
        self.search_timer.stop()
        self.items_list.clear()
        row = QListWidgetItem(name)
        row.setData(Qt.ItemDataRole.UserRole, item_id)
        self.items_list.addItem(row)
        self.items_list.setCurrentItem(row)
        self.results_status.setText("1 selected item")
        self._update_pagination()
        return True

    def set_mode(self, mode: str) -> None:
        """Optionally synchronize with an external PvP/PvE mode."""
        index = self.mode_combo.findData(mode)
        if index < 0 and is_seasonal(mode):
            self.mode_combo.addItem("Seasonal PvP requirements", mode)
            index = self.mode_combo.findData(mode)
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)

    def _schedule_search(self, _text: str) -> None:
        if self._started:
            self.search_timer.start()

    def _start_search(self, offset: int = 0) -> None:
        # Qt clicked(bool) passes a boolean; it must not become the offset.
        if type(offset) is not int:
            offset = 0
        self._direct_item = False
        self.search_timer.stop()
        self._clear_image()
        self._recipe_show_all = False
        self._where_show_more = False
        self.item_title.setText("Select an item")
        self.details.setHtml("<p>Searching...</p>")
        self.browser.search_items(
            self.search_input.text(), self._on_search_updated, offset=offset
        )

    def _on_search_updated(self) -> None:
        if self._direct_item:
            return
        if self.browser.searching:
            self.results_status.setText("Searching items...")
            self.items_list.clear()
            self._update_pagination()
            return

        self.items_list.blockSignals(True)
        self.items_list.clear()
        for item in self.browser.results:
            item_id = str(item.get("id") or "")
            if not item_id:
                continue
            name = str(item.get("name") or "Unknown item")
            category = item.get("category")
            group = category.get("name") if isinstance(category, dict) else ""
            short_name = str(item.get("shortName") or "")
            caption = " • ".join(part for part in (short_name, str(group or "")) if part)
            label = f"{name}\n{caption}" if caption else name
            row = QListWidgetItem(label)
            row.setData(Qt.ItemDataRole.UserRole, item_id)
            row.setToolTip(name)
            self.items_list.addItem(row)
        self.items_list.blockSignals(False)

        if self.browser.search_error:
            self.results_status.setText("Item search failed")
            self.details.setHtml(
                f"<h3>Connection error</h3><p>{esc(self.browser.search_error)}</p>"
                "<p>Try Refresh when the connection is available.</p>"
            )
            self.status.setText("Could not retrieve item search results.")
        else:
            count = self.items_list.count()
            noun = "item" if count == 1 else "items"
            self.results_status.setText(f"{count} {noun} on this page" if count else "No matching items")
            index = self.browser.index
            if index is not None and index.loading:
                self.status.setText(
                    "Building local name/short-name index in the background "
                    f"(page {index.pages_loaded + 1}). Search results may update."
                )
            elif index is not None and index.error and not index.ready:
                self.status.setText(
                    "Name search is available; short-name index could not be "
                    "updated. See terminal for details."
                )
            else:
                self.status.setText(
                    "Search by full name or short name. Images load on selection."
                )
            if count:
                self.items_list.setCurrentRow(0)
            else:
                self._clear_image()
                self.item_title.setText("No items found")
                self.details.setHtml("<p>No items match this search.</p>")
        self._update_pagination()

    def _update_pagination(self) -> None:
        if self._direct_item:
            self.page_label.setText("")
            self.previous_button.setEnabled(False)
            self.next_button.setEnabled(False)
            return
        offset = self.browser.offset
        limit = self.browser.limit
        page = offset // limit + 1
        meta_total = self.browser.meta.get("total")
        known_total = (
            int(meta_total)
            if type(meta_total) is int and meta_total >= 0
            else None
        )
        total_pages = (
            max(1, (known_total + limit - 1) // limit)
            if known_total is not None
            else None
        )
        self.page_label.setText(
            f"Page {page}" + (f" / {total_pages}" if total_pages else "")
        )
        ready = not self.browser.searching and not self.browser.search_error
        self.previous_button.setEnabled(ready and offset > 0)
        if known_total is not None:
            has_next = offset + len(self.browser.results) < known_total
        else:
            has_next = len(self.browser.results) == limit
        self.next_button.setEnabled(bool(ready and has_next))

    def _previous_page(self) -> None:
        self._start_search(max(0, self.browser.offset - self.browser.limit))

    def _next_page(self) -> None:
        self._start_search(self.browser.offset + self.browser.limit)

    def _select_item(self, current: QListWidgetItem | None, _previous) -> None:
        if current is None:
            return
        item_id = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(item_id, str):
            return
        self._clear_image()
        self._recipe_show_all = False
        self._where_show_more = False
        self.item_title.setText(current.text().split("\n", 1)[0])
        self.details.setHtml("<p>Loading item details...</p>")
        self.browser.load_item_details(item_id, self._on_details_updated)

    def _on_details_updated(self) -> None:
        self._render_details()

    def _render_details(self, _index: int | None = None) -> None:
        selected = self.items_list.currentItem()
        if selected is None:
            return
        selected_id = selected.data(Qt.ItemDataRole.UserRole)
        if selected_id != self.browser.selected_item_id:
            return
        if self.browser.details_loading:
            self.details.setHtml("<p>Loading item details...</p>")
            return
        if self.browser.details_error:
            self.details.setHtml(
                f"<h3>Could not load item</h3>"
                f"<p>{esc(self.browser.details_error)}</p>"
            )
            return
        item = self.browser.selected_item
        if not isinstance(item, dict):
            return

        self.item_title.setText(str(item.get("name") or "Unknown item"))
        self._load_image(item)

        parts: list[str] = []
        description = item.get("description")
        if description:
            parts.append(f"<p>{esc(description)}</p>")

        category = item.get("category")
        if isinstance(category, dict) and category.get("name"):
            parts.append(f"<p><b>Category:</b> {esc(category['name'])}</p>")
        if item.get("shortName"):
            parts.append(f"<p><b>Short name:</b> {esc(item['shortName'])}</p>")
        types = item.get("types")
        if isinstance(types, list) and types:
            parts.append(f"<p><b>Types:</b> {esc(', '.join(map(str, types)))}</p>")

        width, height = item.get("width"), item.get("height")
        if type(width) is int and type(height) is int:
            parts.append(
                f"<p><b>Stash size:</b> {width} × {height} "
                f"({width * height} slots)</p>"
            )
        if isinstance(item.get("weight"), (int, float)):
            parts.append(f"<p><b>Weight:</b> {esc(item['weight'])} kg</p>")

        wiki = item.get("wikiLink")
        if isinstance(wiki, str):
            parsed = urlparse(wiki)
            if parsed.scheme == "https" and parsed.netloc:
                parts.append(
                    f'<p><a href="{esc(wiki)}">Open original wiki page</a></p>'
                )

        if parts:
            parts.insert(0, "<h3>Overview</h3>")

        # Key usage and acquisition notes are curated independently of
        # the game's personal progress, and require no additional network calls.
        parts.extend(key_details_html(item, self.key_catalog, self.guide_images is not None))

        # Recorded map markers are opt-in and do not promise guaranteed loot.
        parts.extend(self._where_to_find_html(item))

        # Trader data is requested only after an item is selected.
        mode = str(self.mode_combo.currentData() or "regular")
        self.trader_prices.ensure(mode)
        parts.extend(self._trader_prices_html(item, mode))
        self.purchase_offers.ensure(
            mode, str(item.get("id") or ""), self._render_details
        )
        parts.extend(self._purchase_offers_html(str(item.get("id") or ""), mode))
        price = item.get("basePrice")
        if isinstance(price, (int, float)) and not isinstance(price, bool):
            parts.append(
                f"<p><small>Base value (reference only): {int(price):,} ₽ — "
                "not a trader or Flea Market selling price.</small></p>"
            )

        parts.append("<hr><h3>Quest requirements</h3>")
        parts.extend(self._quest_requirements_html(str(item.get("id") or "")))
        # Craft and barter relationships belong to the public encyclopedia.
        self.recipes.ensure(mode, self._on_recipes_updated)
        parts.extend(self._recipe_html(str(item.get("id") or ""), mode))
        self.hideout_requirements.ensure(mode, self._render_details)
        parts.extend(self._hideout_html(str(item.get("id") or ""), mode))
        parts.append(
            "<hr><p><small>Personal Hideout station levels, stash inventory and "
            "item priorities will be tracked in My PMC. "
            "Flea Market data is intentionally excluded.</small></p>"
        )
        self.details.setHtml("".join(parts))

    def _where_to_find_html(self, item: dict) -> list[str]:
        """Separate reviewed container sources from map-level loose loot."""
        parts = ["<hr><h3>Where to find</h3>"]
        view_names = (
            ("all", "All sources"),
            ("containers", "Containers only"),
            ("loose", "Loose loot only"),
        )
        filters = []
        for view, label in view_names:
            if view == self._where_view:
                filters.append(f"<b>[{esc(label)}]</b>")
            else:
                filters.append(f'<a href="where://view-{view}">{esc(label)}</a>')
        parts.append("<p><b>Show:</b> " + " &nbsp; | &nbsp; ".join(filters) + "</p>")
        if self._where_view in ("all", "containers"):
            parts.extend(self._container_sources_html(item))
        if self._where_view in ("all", "loose"):
            parts.extend(self._loose_loot_html(str(item.get("id") or "")))
        return parts

    def _container_sources_html(self, item: dict) -> list[str]:
        """Only show item-specific container types backed by a curated source."""
        parts = ["<h4>Container types (reviewed guides)</h4>"]
        guide = get_container_guide(item)
        if guide is None:
            parts.append(
                "<p>Container types have not yet been reviewed for this item. "
                "This does <b>not</b> mean the item cannot be found in bags, "
                "caches or other searchable containers.</p>"
            )
            wiki = item.get("wikiLink")
            if isinstance(wiki, str) and urlparse(wiki).scheme == "https" \
                    and urlparse(wiki).hostname in {
                        "escapefromtarkov.fandom.com",
                    }:
                parts.append(
                    f'<p><a href="{esc(wiki)}">Check item locations on the wiki</a></p>'
                )
        else:
            containers = guide["containers"]
            parts.append(
                f"<p><b>{len(containers)} listed container type(s).</b> "
                "These are potential sources, not guaranteed drops or exact "
                "in-raid probabilities.</p>"
            )
            parts.append("<ul>")
            for row in containers:
                alias = row.get("also_known_as")
                extra = f" <small>({esc(alias)})</small>" if alias else ""
                parts.append(f"<li>{esc(row['name'])}{extra}</li>")
            parts.append("</ul>")
            notes = guide.get("map_notes") or []
            if notes:
                parts.append("<p><b>Example areas mentioned by the wiki:</b></p><ul>")
                parts.extend(f"<li>{esc(note)}</li>" for note in notes)
                parts.append("</ul>")
            parts.append(
                f'<p><small>Curated reference: <a href="{esc(guide["source"])}">'
                "Official Escape from Tarkov Wiki</a>. Lists can change after "
                "game updates and are not automatically synchronized.</small></p>"
            )
        item_id = str(item.get("id") or "").lower()
        if len(item_id) == 24 and all(c in "0123456789abcdef" for c in item_id):
            parts.append(
                f'<p><small><a href="https://www.xiaomeow.com/items/{item_id}">'
                "View community container loot tables for this item</a> "
                "(external; SPT-derived sample estimates, not verified live "
                "PvP/PvE drop rates).</small></p>"
            )
        return parts

    def _loose_loot_html(self, item_id: str) -> list[str]:
        """Describe known loose-loot map markers, not speculative container drops."""
        parts = ["<h4>Recorded loose loot (map markers)</h4>"]
        source = self.spawn_locations
        if not self._where_requested:
            parts.append(
                '<p><a href="where://load">Look up recorded map spawns</a></p>'
                '<p><small>Optional search across maps. Downloads compact map '
                'markers only when requested and reuses a local cache.</small></p>'
            )
            return parts

        checked = source.checked_maps
        total = len(source.maps)
        if source.state == "loading":
            if total:
                parts.append(f"<p>Checking map markers: {checked} / {total} maps...</p>")
            else:
                parts.append("<p>Loading the map list...</p>")
        elif source.state == "error":
            error = "; ".join(list(source.errors.values())[:2])
            parts.append(f"<p>Map markers unavailable: {esc(error or 'Unknown error')}</p>")
            parts.append('<p><a href="where://refresh">Retry map search</a></p>')
            return parts
        elif source.state == "partial":
            parts.append(
                f"<p><b>Partial coverage:</b> {len(source.index)} of {total} maps "
                "have data. Some results may be missing.</p>"
            )
        elif source.state == "idle":
            parts.append('<p><a href="where://load">Load map markers</a></p>')
            return parts

        maps_with_markers, indexed_pairs, position_entries = source.indexed_coverage
        if source.state != "loading":
            parts.append(
                f"<p><small>Source coverage: {len(source.index)} / {total} "
                f"maps loaded, {maps_with_markers} with item positions; "
                f"{indexed_pairs} map-item entries, {position_entries} item-position "
                "records indexed.</small></p>"
            )

        found = source.for_item(item_id)
        if found:
            total_points = sum(len(row["positions"]) for row in found)
            parts.append(
                f"<p><b>{total_points} recorded position(s) on "
                f"{len(found)} map(s).</b> These are potential spawns, not guarantees.</p>"
            )
            parts.append("<ul>")
            positions_to_show = 100 if self._where_show_more else 5
            has_hidden = False
            for row in found:
                name, slug, coords = row["name"], row["slug"], row["positions"]
                url = f"https://tarkov.dev/map/{slug}"
                parts.append(
                    f'<li><b>{esc(name)}</b> ({len(coords)} positions) — '
                    f'<a href="{esc(url)}">View map</a>'
                )
                if coords:
                    formatted = [
                        f"({x:g}, {y:g}, {z:g})" for x, y, z in coords[:positions_to_show]
                    ]
                    parts.append(f"<br><small>Game XYZ: {esc('; '.join(formatted))}</small>")
                    if len(coords) > positions_to_show:
                        has_hidden = True
                        parts.append(
                            f"<br><small>+ {len(coords) - positions_to_show} "
                            "additional coordinates not shown</small>"
                        )
                parts.append("</li>")
            parts.append("</ul>")
            if has_hidden and not self._where_show_more:
                parts.append(
                    '<p><a href="where://more">Show up to 100 positions per map</a></p>'
                )
            if self._where_show_more:
                parts.append('<p><a href="where://less">Show fewer positions</a></p>')
        elif source.state not in ("loading", "error"):
            if position_entries == 0:
                parts.append(
                    "<p><b>No usable item-position records in the downloaded "
                    "map data.</b> Source coverage may be missing or incomplete; "
                    "this is not evidence that items have no raid spawns.</p>"
                )
            else:
                parts.append(
                    "<p>No specific loose-loot positions recorded for this "
                    "item in the available dataset. Other acquisition methods "
                    "and unrecorded spawns are not covered.</p>"
                )

        if source.errors:
            parts.append(
                f"<p><small>{len(source.errors)} map request(s) failed or used "
                "older cached data. Results are incomplete.</small></p>"
            )
        if source.warning:
            parts.append(f"<p><small>{esc(source.warning)}</small></p>")
        if source.state != "loading":
            parts.append('<p><a href="where://refresh">Refresh map markers</a></p>')
        parts.append(
            '<p><small>Source: '
            '<a href="https://api.tarkov-stammtisch.de/">Tarkov Stammtisch API</a>. '
            'Map coordinates are raw game coordinates, not pins on the linked map. '
            'Loose-loot data excludes containers, scav/boss inventories, quest '
            'rewards, and unlisted/randomized spawns. No spawn chance is provided. '
            'PvP/PvE may differ.</small></p>'
        )
        return parts

    def _on_spawns_updated(self) -> None:
        """Keep the reading position while map results arrive asynchronously."""
        scrollbar = self.details.verticalScrollBar()
        previous_position = scrollbar.value()
        self._render_details()
        scrollbar.setValue(previous_position)

    def _on_recipes_updated(self) -> None:
        """Refresh only the visible item when async recipe data changes."""
        self._render_details()

    def _item_names(self) -> dict[str, str]:
        """Reuse the existing compact search index; never download names twice."""
        idx = self.browser.index
        if idx is None or not idx.ready:
            return self._recipe_names
        entries = idx.items
        if len(entries) != self._recipe_names_length:
            self._recipe_names = {
                str(entry["id"]).lower(): str(entry["name"])
                for entry in entries
                if isinstance(entry, dict)
                and isinstance(entry.get("id"), str)
                and isinstance(entry.get("name"), str)
            }
            self._recipe_names_length = len(entries)
        return self._recipe_names

    def _ingredient_html(self, entry: dict) -> str:
        item_id = str(entry.get("id") or "")
        selected = self.browser.selected_item
        selected_name = (
            str(selected.get("name") or "")
            if isinstance(selected, dict) and selected.get("id") == item_id
            else ""
        )
        name = (
            self._item_names().get(item_id)
            or str(entry.get("name") or "")
            or selected_name
            or item_id
        )
        amount = entry.get("count", 1)
        amount_text = f"{amount:g}" if isinstance(amount, (int, float)) else "?"
        label = f"{esc(name)} ×{esc(amount_text)}"
        if len(item_id) == 24 and all(c in "0123456789abcdef" for c in item_id):
            label = f'<a href="item://{esc(item_id)}">{label}</a>'
        if entry.get("reusable"):
            label += " <small>(reusable tool)</small>"
        return label

    def _single_recipe_html(self, recipe: dict, kind: str) -> str:
        mode = self.mode_combo.currentData() or "regular"
        source = esc(resolve_recipe_source_name(
            mode, recipe, self.recipes, self.hideout_requirements
        ))
        level = recipe.get("level")
        if type(level) is int and level > 0:
            source += f" — {'Level' if kind == 'crafts' else 'LL'} {level}"
        extras = []
        duration = recipe.get("duration")
        if kind == "crafts" and type(duration) is int and duration > 0:
            hours, remainder = divmod(duration, 3600)
            minutes = (remainder + 59) // 60
            extras.append(f"{hours}h {minutes}m" if hours else f"{minutes}m")
        if recipe.get("unlock"):
            extras.append("Quest unlock required")
        head = f"<b>{source}</b>"
        if extras:
            head += f" <small>({esc(' • '.join(extras))})</small>"
        required = ", ".join(self._ingredient_html(x) for x in recipe["required"])
        rewards = ", ".join(self._ingredient_html(x) for x in recipe["rewards"])
        return (
            f'<p style="margin: 0 0 7px 10px;">{head}<br>'
            f"<b>Requires:</b> {required}<br>"
            f'<b style="color: {theme.OLIVE};">Gives:</b> {rewards}</p>'
        )

    def _recipe_html(self, item_id: str, mode: str) -> list[str]:
        parts = ["<hr><h3>Crafts &amp; barters</h3>"]
        if is_seasonal(mode):
            return parts + ["<p>Seasonal craft and barter integration is unavailable.</p>"]
        sections = (
            ("crafts", "for", "Craft this item"),
            ("crafts", "using", "Used in crafts"),
            ("barters", "for", "Get this item via barter"),
            ("barters", "using", "Used as barter payment"),
        )
        pending_shown: set[str] = set()
        for kind, side, title in sections:
            state = self.recipes.status(mode, kind)
            if state == "loading":
                if kind not in pending_shown:
                    parts.append(f"<p>Loading {esc(kind)} in the background...</p>")
                    pending_shown.add(kind)
                continue
            if state == "error":
                if kind not in pending_shown:
                    parts.append(
                        f"<p>Could not load {esc(kind)}: "
                        f"{esc(self.recipes.error(mode, kind))}. "
                        '<a href="recipes://refresh">Retry recipes</a></p>'
                    )
                    pending_shown.add(kind)
                continue
            if state == "empty":
                continue
            recipes = self.recipes.recipes_for(mode, kind, item_id, side)
            parts.append(f'<h4 style="margin-top: 10px;">{esc(title)} ({len(recipes)})</h4>')
            if not recipes:
                parts.append("<p><small>None found in this mode.</small></p>")
                continue
            limit = len(recipes) if self._recipe_show_all else 12
            for recipe in recipes[:limit]:
                parts.append(self._single_recipe_html(recipe, kind))
            if len(recipes) > limit:
                parts.append(
                    f'<p><a href="recipes://show-all">Show all {len(recipes)} recipes</a></p>'
                )
        if self._recipe_show_all:
            parts.append('<p><a href="recipes://collapse">Show fewer recipes</a></p>')
        parts.append(
            '<p><small><a href="recipes://refresh">Refresh crafts &amp; barters</a>. '
            "Data is cached by PvP/PvE. Recipe costs and profitability "
            "are not calculated.</small></p>"
        )
        return parts


    def _hideout_html(self, item_id: str, mode: str) -> list[str]:
        """Public item-to-Hideout relationships, not personal upgrade tracking."""
        parts = ["<hr><h3>Used in Hideout</h3>"]
        source = self.hideout_requirements
        state = source.status(mode)
        if state == "loading":
            parts.append("<p>Loading Hideout construction requirements...</p>")
            return parts
        if state == "error":
            parts.append(
                f"<p>Hideout requirements unavailable: {esc(source.error(mode))}</p>"
                '<p><a href="hideout://refresh">Retry Hideout data</a></p>'
            )
            return parts
        if state == "empty":
            parts.append("<p>Hideout data not loaded yet.</p>")
            return parts
        rows = source.for_item(mode, item_id)
        if not rows:
            parts.append("<p>This item is not listed as a Hideout construction material.</p>")
        else:
            total = sum(row["count"] for row in rows)
            parts.append(
                f"<p><b>Total across Hideout construction levels: "
                f"{esc(self._purchase_number(total))}×</b></p>"
            )
            parts.append("<ul>")
            for row in rows:
                label = row.get("station_name") or self.recipes.source_name(mode, {
                    "source": row["station_id"], "kind": "crafts"
                })
                parts.append(
                    f"<li>{esc(label)} — Level {row['level']}: "
                    f"{esc(self._purchase_number(row['count']))}×</li>"
                )
            parts.append("</ul>")
            parts.append(
                "<p><small>Full upgrade path, independent of your personal "
                "Hideout progress. My PMC will calculate what remains based "
                "on your completed station levels.</small></p>"
            )
        if state == "stale":
            error = source.error(mode)
            note = f"Showing cached data; refresh failed: {esc(error)}" if error else "Showing an older Hideout snapshot."
            parts.append(f"<p><small>{note}</small></p>")
        elif state == "refreshing":
            parts.append("<p><small>Updating Hideout requirements...</small></p>")
        parts.append('<p><small><a href="hideout://refresh">Refresh Hideout requirements</a></small></p>')
        return parts

    def _on_trader_prices_updated(self, mode: str) -> None:
        if mode == self.mode_combo.currentData():
            self._render_details()

    @staticmethod
    def _rubles(value: int | float) -> str:
        return f"{value:,.0f} ₽"

    def _trader_prices_html(self, item: dict, mode: str) -> list[str]:
        """Only player-to-trader sales are included; Flea Market is excluded."""
        source = self.trader_prices
        item_id = str(item.get("id") or "")
        parts = ["<hr><h3>Trader sell prices</h3>"]
        loading = source.is_loading(mode)
        if not source.has_prices(mode):
            if loading:
                parts.append(
                    "<p>Loading trader prices in the background (first sync)...</p>"
                    "<p><small>Only a compact price index is saved locally. "
                    "No Flea Market data is used.</small></p>"
                )
            else:
                error = source.error(mode)
                if error:
                    parts.append(
                        f"<p>Trader prices unavailable: {esc(error)}</p>"
                        '<p><a href="price://refresh">Retry price download</a></p>'
                    )
                else:
                    parts.append("<p>No trader price data loaded.</p>")
            return parts

        offers = source.offers_for(mode, item_id)
        if not offers:
            parts.append("<p>No trader resale price is available for this item.</p>")
        else:
            best = offers[0]
            best_value = best["price_rub"]
            best_trader = best["trader"]
            parts.append(
                f"<p><b>Best trader sell price:</b> {self._rubles(best_value)} "
                f"— {esc(best_trader)}</p>"
            )
            width, height = item.get("width"), item.get("height")
            if (
                type(width) is int and type(height) is int
                and width > 0 and height > 0
            ):
                slots = width * height
                parts.append(
                    f"<p><b>Trader value per slot:</b> "
                    f"{self._rubles(best_value / slots)} "
                    f"({slots} stash slot{'s' if slots != 1 else ''})</p>"
                )
            else:
                parts.append(
                    "<p><b>Trader value per slot:</b> Unknown "
                    "(missing item dimensions)</p>"
                )
            parts.append("<p><b>Trader comparison:</b></p><ul>")
            for offer in offers:
                parts.append(
                    f"<li>{esc(offer['trader'])}: "
                    f"{self._rubles(offer['price_rub'])}</li>"
                )
            parts.append("</ul>")

        fetched = source.fetched_at(mode)
        if fetched:
            when = datetime.fromtimestamp(fetched).strftime("%d %b %Y %H:%M")
            parts.append(
                f"<p><small>Trader-price snapshot: {esc(when)} (local time)"
                f"{' — refreshing' if loading else ''}. "
                'Prices may vary with trader conditions and item durability. '
                '<a href="price://refresh">Refresh prices</a>. '
                "Flea Market excluded.</small></p>"
            )
        if source.error(mode):
            parts.append(
                "<p><small>Last refresh failed; showing the cached "
                f"snapshot. {esc(source.error(mode))}</small></p>"
            )
        return parts


    @staticmethod
    def _purchase_number(value: object) -> str:
        if type(value) in (int, float):
            return f"{value:,.0f}" if float(value).is_integer() else f"{value:g}"
        return "?"

    def _purchase_requirement_html(self, part: dict) -> str:
        """Show actual required currency/items; never infer a price from summaryCost."""
        currency = str(part.get("currency") or "")
        count = self._purchase_number(part.get("count"))
        if currency:
            return f"{esc(count)} {esc(currency)}"
        req_type = str(part.get("type") or "")
        if req_type == "DogtagRequirement":
            side = str(part.get("side") or "Any faction")
            level = part.get("level")
            label = f"Dogtags ({side}"
            if type(level) is int:
                label += f", level {level}+"
            return f"{esc(label + ')')} ×{esc(count)}"
        item_id = str(part.get("item_id") or "").lower()
        if len(item_id) == 24 and all(c in "0123456789abcdef" for c in item_id):
            name = self._item_names().get(item_id) or f"Item …{item_id[-6:]}"
            return f'<a href="item://{esc(item_id)}">{esc(name)}</a> ×{esc(count)}'
        label = req_type.replace("Requirement", "") or "Unknown requirement"
        return f"{esc(label)} ×{esc(count)}"

    def _purchase_offers_html(self, item_id: str, mode: str) -> list[str]:
        """Traders selling TO the player, separate from player selling TO traders."""
        parts = ["<hr><h3>Buy from traders</h3>"]
        if is_seasonal(mode):
            return parts + ["<p>Seasonal trader purchase offers are unavailable.</p>"]
        state = self.purchase_offers.status(mode, item_id)
        if state == "loading":
            parts.append("<p>Checking current trader purchase offers...</p>")
            return parts
        if state == "error":
            parts.append(
                f"<p>Trader purchase offers unavailable: "
                f"{esc(self.purchase_offers.error(mode, item_id))}</p>"
                '<p><a href="purchase://refresh">Retry offers</a></p>'
            )
            return parts
        offers = self.purchase_offers.offers_for(mode, item_id)
        if not offers:
            parts.append("<p>No trader purchase offers found for this item.</p>")
        else:
            cash = [row for row in offers if row.get("cash_only")]
            barter = [row for row in offers if not row.get("cash_only")]
            for title, rows in (("Currency purchases", cash), ("Item / special trades", barter)):
                if not rows:
                    continue
                parts.append(f"<h4>{esc(title)} ({len(rows)})</h4><ul>")
                for offer in rows[:16]:
                    trader = esc(offer.get("trader") or "Unknown trader")
                    conditions = []
                    if type(offer.get("loyalty")) is int:
                        conditions.append(f"LL {offer['loyalty']}")
                    if type(offer.get("pmc_level")) is int:
                        conditions.append(f"PMC level {offer['pmc_level']}+")
                    if type(offer.get("buy_limit")) is int:
                        conditions.append(f"Purchase limit {offer['buy_limit']}")
                    stack = offer.get("stack_count")
                    stack_text = f" ×{stack}" if type(stack) is int and stack > 1 else ""
                    price = " + ".join(
                        self._purchase_requirement_html(req)
                        for req in offer.get("requirements", [])
                    )
                    extras = f" <small>({esc(' • '.join(conditions))})</small>" if conditions else ""
                    parts.append(f"<li><b>{trader}</b>{esc(stack_text)}{extras}<br>"
                                 f"<small>Cost:</small> {price}</li>")
                parts.append("</ul>")
                if len(rows) > 16:
                    parts.append(f"<p><small>Showing first 16 of {len(rows)} offers.</small></p>")
        stamp = self.purchase_offers.fetched_at(mode, item_id)
        detail = (
            f"Snapshot: {datetime.fromtimestamp(stamp).strftime('%d %b %Y %H:%M')} (local)"
            if stamp else "Trader offer availability can change"
        )
        parts.append(
            f"<p><small>{esc(detail)}. "
            "Loyalty and level requirements are informational, not checks "
            "against your character. "
            '<a href="purchase://refresh">Refresh offers</a>. '
            "No Flea Market prices used.</small></p>"
        )
        if state == "stale":
            parts.append(
                "<p><small>Refresh failed; showing previously cached offers. "
                f"{esc(self.purchase_offers.error(mode, item_id))}</small></p>"
            )
        elif state == "refreshing":
            parts.append("<p><small>Updating trader offers...</small></p>")
        return parts

    def _summaries_for_mode(self, mode: str) -> list[dict] | None:
        if mode in self._quest_summaries:
            return self._quest_summaries[mode]
        tasks = self.cache.load_tasks(mode)
        if not isinstance(tasks, list):
            # Do not cache a miss; the user may load Quests later.
            return None
        summaries = summarize_quest_requirements(
            extract_item_requirements(tasks)
        )
        self._quest_summaries[mode] = summaries
        return summaries

    def _quest_requirements_html(self, item_id: str) -> list[str]:
        mode = str(self.mode_combo.currentData() or "regular")
        summaries = self._summaries_for_mode(mode)
        if summaries is None:
            return [
                "<p>Quest cache unavailable for this mode. "
                "Open Quests and load its data, then return to Items.</p>"
            ]
        matches = get_item_requirements(item_id, summaries)
        direct = matches["direct_requirements"]
        alternatives = matches["alternative_requirements"]
        if not direct and not alternatives:
            return ["<p>No quest requirements found in this mode.</p>"]

        direct_total = matches["required_total"]
        parts = [
            f"<p><b>Direct mandatory total (preliminary): "
            f"{direct_total}</b></p>",
            "<p><small>This is a sum across quest requirements, not a "
            "recommendation to keep these items now. Alternative choices "
            "and special quest conditions are excluded from the total. "
            "Final totals require a full quest-by-quest audit.</small></p>",
        ]
        if direct:
            parts.append("<h4>Direct requirements</h4><ul>")
            for entry in direct:
                parts.append(self._requirement_row(entry, mode, alternative=False))
            parts.append("</ul>")
        if alternatives:
            parts.append("<h4>Accepted as an alternative</h4><ul>")
            for entry in alternatives:
                parts.append(self._requirement_row(entry, mode, alternative=True))
            parts.append("</ul>")
        return parts

    @staticmethod
    def _requirement_row(entry: dict, mode: str, alternative: bool) -> str:
        quest_id = str(entry.get("quest_id") or "")
        quest_name = esc(entry.get("quest_name") or quest_id)
        name = (
            f'<a href="quest://{esc(quest_id)}">{quest_name}</a>'
            if len(quest_id) == 24 and all(c in "0123456789abcdefABCDEF" for c in quest_id)
            else quest_name
        )
        required = int(entry.get("required_count") or 0)
        optional = int(entry.get("optional_count") or 0)
        amount = f"{required} required" if required else "No mandatory quantity"
        if optional:
            amount += f", {optional} optional"
        info = [amount]
        if alternative:
            info.append(f"one of {len(entry.get('item_ids') or [])} item choices")
        if entry.get("found_in_raid"):
            info.append("Found in Raid")
        return f"<li>{name} — {esc('; '.join(info))}</li>"

    def _key_details_action(self, action: str) -> None:
        item = self.browser.selected_item
        if self.key_catalog is None or not isinstance(item, dict):
            return
        guide = self.key_catalog.lookup(item)
        if guide is None:
            return
        if action == "gallery" and self.guide_images is not None and guide.get("images"):
            dialog = GuideDialog(guide["item_name"], guide["images"], self.guide_images, self)
            dialog.setWindowTitle(f'Key Details — {guide["item_name"]}')
            dialog.exec()
        elif action == "edit":
            self._edit_key_details(item, guide)
        elif action == "restore" and guide.get("personal_fields"):
            self._restore_key_details(item, guide)

    def _restore_key_details(self, item: dict, guide: dict) -> None:
        source = "Wiki baseline" if guide.get("review_status") == "wiki_baseline" else "original key guide"
        answer = QMessageBox.question(
            self, "Restore Wiki Details",
            f'Restore {guide["item_name"]} from the {source} and discard its personal edits?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.key_catalog.restore(item, guide)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Key Details", str(error))
            return
        self._render_details()

    def _edit_key_details(self, item: dict, guide: dict) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(f'Edit Key Details — {guide["item_name"]}')
        dialog.resize(650, 580)
        form = QFormLayout(dialog)
        fields = {}
        originals = {}
        for field, label in KEY_FIELDS.items():
            if field == "wiki_lock_location" and field not in guide:
                value = list(dict.fromkeys(filter(None, (
                    guide.get("where_to_use"), guide.get("lock_location"), guide.get("unlocks"),
                ))))
            else:
                value = guide.get(field, [])
            originals[field] = value
            editor = QPlainTextEdit("\n".join(value), dialog)
            editor.setPlaceholderText("One entry per line")
            form.addRow(label, editor)
            fields[field] = editor
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        apply = buttons.addButton("Apply Changes", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        def save():
            changes = {}
            for field, editor in fields.items():
                rows = [line.strip() for line in editor.toPlainText().splitlines() if line.strip()]
                if rows != originals[field]:
                    changes[field] = rows
            if changes:
                try:
                    self.key_catalog.apply(item, guide, changes)
                except (OSError, ValueError) as error:
                    QMessageBox.warning(dialog, "Key Details", str(error))
                    return
            dialog.accept()
            self._render_details()

        apply.clicked.connect(save)
        dialog.exec()

    def _open_link(self, url: QUrl) -> None:
        if url.scheme() == "key-details":
            self._key_details_action(url.host())
            return
        if url.scheme() == "where":
            action = url.host()
            if action in ("view-all", "view-containers", "view-loose"):
                self._where_view = action.removeprefix("view-")
            elif action in ("load", "refresh"):
                self._where_requested = True
                self._where_show_more = False
                self.spawn_locations.ensure(
                    self._on_spawns_updated, force=action == "refresh"
                )
            elif action == "more":
                self._where_show_more = True
            elif action == "less":
                self._where_show_more = False
            else:
                return
            self._render_details()
            return
        if url.scheme() == "hideout" and url.host() == "refresh":
            mode = str(self.mode_combo.currentData() or "regular")
            self.hideout_requirements.ensure(mode, self._render_details, force=True)
            self._render_details()
            return
        if url.scheme() == "purchase" and url.host() == "refresh":
            mode = str(self.mode_combo.currentData() or "regular")
            item = self.browser.selected_item
            if isinstance(item, dict):
                self.purchase_offers.ensure(
                    mode, str(item.get("id") or ""), self._render_details, force=True
                )
                self._render_details()
            return
        if url.scheme() == "recipes":
            action = url.host()
            if action == "refresh":
                mode = str(self.mode_combo.currentData() or "regular")
                self.recipes.ensure(mode, self._on_recipes_updated, force=True)
            elif action == "show-all":
                self._recipe_show_all = True
            elif action == "collapse":
                self._recipe_show_all = False
            self._render_details()
            return
        if url.scheme() == "item":
            item_id = url.host().lower()
            if len(item_id) != 24 or any(c not in "0123456789abcdef" for c in item_id):
                return
            for idx in range(self.items_list.count()):
                row = self.items_list.item(idx)
                if row.data(Qt.ItemDataRole.UserRole) == item_id:
                    self.items_list.setCurrentRow(idx)
                    return
            # Ingredient navigation works without a second search/index scan.
            row = QListWidgetItem(self._item_names().get(item_id, item_id))
            row.setData(Qt.ItemDataRole.UserRole, item_id)
            self.items_list.addItem(row)
            self.items_list.setCurrentItem(row)
            return
        if url.scheme() == "price" and url.host() == "refresh":
            mode = str(self.mode_combo.currentData() or "regular")
            self.trader_prices.ensure(mode, force=True)
            self._render_details()
            return
        if url.scheme() == "quest":
            quest_id = url.host()
            if (
                self.open_quest is not None
                and len(quest_id) == 24
                and all(c in "0123456789abcdefABCDEF" for c in quest_id)
            ):
                self.open_quest(quest_id, str(self.mode_combo.currentData()))
            return
        if url.scheme() == "https" and url.host():
            QDesktopServices.openUrl(url)

    def _clear_image(self) -> None:
        """Cancel pending image work when the selected item changes."""
        self._image_generation += 1
        reply = self._image_reply
        self._image_reply = None
        self._image_item_id = None
        self._image_candidates = []
        self._image_errors = []
        if reply is not None and reply.isRunning():
            reply.abort()
        self.image_label.clear()
        self.image_label.setText("No image")

    def _load_image(self, item: dict) -> None:
        """Fetch the base image, falling back to the smaller item icon."""
        item_id = str(item.get("id") or "")
        if self._image_item_id == item_id:
            # An ongoing request, cached result or completed failure should
            # not restart when the player switches PvP/PvE requirements.
            return

        urls = []
        for key in ("imageLink", "iconLink"):
            url = item.get(key)
            if not isinstance(url, str):
                continue
            parsed = urlparse(url)
            if parsed.scheme == "https" and parsed.netloc and url not in urls:
                urls.append(url)

        self._image_item_id = item_id
        self._image_candidates = urls
        self._image_errors = []
        if not urls:
            self.image_label.setText("No image")
            return
        self._request_next_image()

    def _show_image(self, pixmap: QPixmap) -> None:
        bounds = self.image_label.size()
        if pixmap.width() >= bounds.width() or pixmap.height() >= bounds.height():
            pixmap = pixmap.scaled(bounds.width() - 4, bounds.height() - 4, Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(pixmap)

    def _request_next_image(self) -> None:
        """Try the next available image URL, retaining request generation."""
        if not self._image_candidates:
            self.image_label.setText("Image unavailable")
            if self._image_errors:
                error = "; ".join(self._image_errors)
                print(f"Item image warning ({self._image_item_id}): {error}")
                self.status.setText(
                    "Item image unavailable. See terminal for details. "
                    "If Qt lacks WebP support: python -m pip install Pillow"
                )
            return

        url = self._image_candidates.pop(0)
        if url in self._image_cache:
            self._image_cache.move_to_end(url)
            self._show_image(self._image_cache[url])
            return

        image_generation = self._image_generation
        item_id = self._image_item_id
        self.image_label.setText("Loading image...")
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(15000)
        request.setRawHeader(b"User-Agent", b"TarkovWikiLite/0.2")
        reply = self.api.network.get(request)
        self._image_reply = reply

        def limit_download(received: int, _total: int) -> None:
            if received > IMAGE_LIMIT_BYTES and reply.isRunning():
                reply.abort()

        reply.downloadProgress.connect(limit_download)

        def finished() -> None:
            if self._image_reply is reply:
                self._image_reply = None
            try:
                selected = self.items_list.currentItem()
                if (
                    image_generation != self._image_generation
                    or selected is None
                    or selected.data(Qt.ItemDataRole.UserRole) != item_id
                ):
                    return

                if reply.error() != QNetworkReply.NetworkError.NoError:
                    self._image_errors.append(
                        f"{url.rsplit('/', 1)[-1]}: {reply.errorString()}"
                    )
                    self._request_next_image()
                    return

                data = bytes(reply.readAll())
                if not data or len(data) > IMAGE_LIMIT_BYTES:
                    self._image_errors.append("Image empty or exceeds 3 MB")
                    self._request_next_image()
                    return

                pixmap, error = decode_item_pixmap(
                    data, target_size=IMAGE_TARGET_SIZE
                )
                if pixmap is None:
                    self._image_errors.append(
                        f"{url.rsplit('/', 1)[-1]}: {error}"
                    )
                    self._request_next_image()
                    return

                self._image_cache[url] = pixmap
                self._image_cache.move_to_end(url)
                while len(self._image_cache) > IMAGE_CACHE_SIZE:
                    self._image_cache.popitem(last=False)
                if self.thumbnails is not None:
                    self.thumbnails.remember_item(item_id, pixmap)
                self._show_image(pixmap)
            finally:
                reply.deleteLater()

        reply.finished.connect(finished)
