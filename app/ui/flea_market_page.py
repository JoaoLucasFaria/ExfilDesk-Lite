"""Search market snapshots and compare gross Flea quotes with trader resale."""

from datetime import datetime, timezone

from PySide6.QtCore import Qt, QSignalBlocker, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFormLayout, QFrame, QGridLayout, QHeaderView, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QSizePolicy, QStyle, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from app.models.game_modes import is_seasonal, valid_profile_mode
from app.services.companion_items import best_trader_resale
from app.services.flea_market_prices import TTL, gross_per_slot
from app.services.item_search_index import search_index
from app.ui import desktop_theme as theme
from app.ui.quests_presentation import QuestBrowserSplitter
from app.ui.market_labels import DASH, _quote_age, _rub, _utc
from app.ui.pmc_item_usage_panel import PmcItemUsagePanel
from app.ui.table_header_sorting import bind_sort_header


PAGE_SIZE = 40
ASCENDING = Qt.SortOrder.AscendingOrder
DESCENDING = Qt.SortOrder.DescendingOrder
MARKET_SORTS = (
    ("Best match", None),
    ("Name", "name_asc"),
    ("Flea price", "flea_desc"),
    ("Trader price", "trader_desc"),
    ("Name Z–A", "name_desc"),
    ("Flea price (low to high)", "flea_asc"),
    ("Trader price (low to high)", "trader_asc"),
)
MARKET_HEADER_SORTS = (
    (("name_asc", ASCENDING), ("name_desc", DESCENDING)),
    (("flea_desc", DESCENDING), ("flea_asc", ASCENDING)),
    (("trader_desc", DESCENDING), ("trader_asc", ASCENDING)),
)


def _plain_label(text=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class FleaMarketPage(QWidget):
    item_requested = Signal(str, str, str)
    season_requested = Signal()

    def __init__(self, prices, items, item_catalog, thumbnails, global_mode):
        super().__init__()
        self.prices = prices
        self.items = items
        self.item_catalog = item_catalog
        self.thumbnails = thumbnails
        self.mode = global_mode.currentData()
        self.offset = 0
        self._visible_rows = []
        self._selected_id = None
        self._selection_explicit = False
        self._mode_selection = None
        self._placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(8)
        banner = QFrame()
        banner.setProperty("role", "card")
        header = QVBoxLayout(banner)
        header.setContentsMargins(12, 8, 12, 8)
        header.setSpacing(5)
        heading = QHBoxLayout()
        title = QLabel("Flea Market")
        title.setProperty("role", "sectionTitle")
        heading.addWidget(title, 1)
        self.mode_combo = QComboBox()
        self.mode_combo.setAccessibleName("Flea Market game mode")
        self.mode_combo.setModel(global_mode.model())
        self.mode_combo.setCurrentIndex(global_mode.currentIndex())
        self.mode_combo.activated.connect(global_mode.setCurrentIndex)
        global_mode.currentIndexChanged.connect(lambda: self.set_mode(global_mode.currentData()))
        heading.addWidget(self.mode_combo)
        self.season_button = QPushButton("Identify Season")
        self.season_button.clicked.connect(self.season_requested)
        heading.addWidget(self.season_button)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(lambda: prices.ensure(self.mode, force=True))
        heading.addWidget(self.refresh_button)
        header.addLayout(heading)
        self.source = _plain_label()
        self.source.setProperty("role", "muted")
        header.addWidget(self.source)
        self.season_message = _plain_label()
        self.season_message.setProperty("role", "muted")
        header.addWidget(self.season_message)
        self.set_season_lookup(
            "Seasonal PvP needs an identified season." if self.mode_combo.findData("season-unidentified") >= 0 else None
        )
        root.addWidget(banner)
        split = QuestBrowserSplitter(Qt.Orientation.Horizontal)
        browser = QWidget()
        left = QVBoxLayout(browser)
        left.setContentsMargins(0, 0, 3, 0)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name or short name")
        self.search.setAccessibleName("Search market items")
        filters.addWidget(self.search, 1)
        self.sort = QComboBox()
        self.sort.setAccessibleName("Sort market items")
        for label, order in MARKET_SORTS:
            self.sort.addItem(label, order)
        filters.addWidget(self.sort)
        left.addLayout(filters)
        self.table = QTableWidget(0, 3)
        self.table.setObjectName("CatalogResults")
        self.table.setAlternatingRowColors(True)
        self.table.setMouseTracking(True)
        self.table.setMinimumHeight(65)
        self.table.setHorizontalHeaderLabels(["Item", "Flea", "Trader"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        bind_sort_header(self.table, self.sort, MARKET_HEADER_SORTS)
        left.addWidget(self.table, 1)
        paging = QHBoxLayout()
        self.previous = QPushButton("Previous")
        self.previous.clicked.connect(lambda: self._step(-1))
        self.next = QPushButton("Next")
        self.next.clicked.connect(lambda: self._step(1))
        self.results = _plain_label()
        paging.addWidget(self.previous)
        paging.addWidget(self.results, 1)
        paging.addWidget(self.next)
        left.addLayout(paging)
        split.addWidget(browser)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(104)
        detail = QFrame()
        detail.setProperty("role", "card")
        detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        panel = QVBoxLayout(detail)
        panel.setContentsMargins(10, 8, 10, 8)
        panel.setSpacing(7)
        summary = QHBoxLayout()
        self.image = QLabel()
        self.image.setFixedSize(60, 60)
        self.image.setProperty("role", "catalogImage")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        summary.addWidget(self.image)
        identity = QVBoxLayout()
        self.name = _plain_label("Select an item")
        self.name.setProperty("role", "identity")
        identity.addWidget(self.name)
        self.short_name = _plain_label()
        self.short_name.setProperty("role", "muted")
        identity.addWidget(self.short_name)
        summary.addLayout(identity, 1)
        panel.addLayout(summary)
        metrics = QGridLayout()
        metrics.setColumnStretch(0, 1)
        metrics.setColumnStretch(1, 1)
        self.values = {}
        for index, (key, caption) in enumerate((
            ("price", "Flea \u00b7 last observed low"), ("trader", "Best trader resale"),
            ("difference", "Gross Difference"), ("slots", "Gross per slot"),
        )):
            card = QFrame()
            card.setProperty("role", "metricCard")
            block = QVBoxLayout(card)
            block.setContentsMargins(8, 5, 8, 5)
            block.setSpacing(3)
            label = _plain_label(caption)
            label.setProperty("role", "muted")
            block.addWidget(label)
            self.values[key] = _plain_label(DASH)
            self.values[key].setProperty("role", "marketValue")
            block.addWidget(self.values[key])
            metrics.addWidget(card, index // 2, index % 2)
        panel.addLayout(metrics)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for key, caption in (("average", "24-hour average"), ("scan", "Quote timestamp")):
            self.values[key] = _plain_label(DASH)
            self.values[key].setProperty("role", "muted")
            form.addRow(caption, self.values[key])
        panel.addLayout(form)
        self.eligibility = _plain_label()
        panel.addWidget(self.eligibility)
        panel.addWidget(_plain_label("Gross prices per unit, before fees. Stack value is not estimated."))
        self.open_button = QPushButton("Open in Items")
        self.open_button.clicked.connect(self._open_selected)
        panel.addWidget(self.open_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.usage_panel = PmcItemUsagePanel()
        panel.addWidget(self.usage_panel)
        panel.addStretch()
        scroll.setWidget(detail)
        split.addWidget(scroll)
        split.setChildrenCollapsible(False)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([470, 310])
        root.addWidget(split, 1)

        self._quote_timer = QTimer(self, interval=60_000)
        self._quote_timer.timeout.connect(self._update_quote_age)
        self._search_timer = QTimer(self, singleShot=True, interval=160)
        self._search_timer.timeout.connect(self._filters_changed)
        self.search.textChanged.connect(lambda: self._search_timer.start())
        self.sort.currentIndexChanged.connect(self._sort_changed)
        self.table.currentCellChanged.connect(self._select_row)
        self.table.cellClicked.connect(self._mark_selection)
        self._icon_timer = QTimer(self, singleShot=True)
        self._icon_timer.timeout.connect(self._load_icons)
        self.table.verticalScrollBar().valueChanged.connect(self._schedule_icons)
        thumbnails.settled.connect(self._schedule_icons)
        thumbnails.updated.connect(self._schedule_icons)
        self._previews = thumbnails.previews()
        self._previews.updated.connect(self._schedule_icons)
        self._previews.settled.connect(self._schedule_icons)
        self.prices.updated.connect(self._prices_changed)
        self.items.trader_prices.updated.connect(self._prices_changed)
        self._render()

    def showEvent(self, event):
        super().showEvent(event)
        self.prices.ensure(self.mode)
        self._render()
        self._quote_timer.start()

    def hideEvent(self, event):
        self._quote_timer.stop()
        super().hideEvent(event)

    def set_season_lookup(self, message, *, pending=False):
        self.season_button.setVisible(message is not None)
        self.season_button.setEnabled(not pending)
        self.season_message.setVisible(message is not None)
        self.season_message.setText(message or "")

    def set_mode(self, mode):
        if not valid_profile_mode(mode):
            return
        with QSignalBlocker(self.mode_combo):
            self.mode_combo.setCurrentIndex(self.mode_combo.findData(mode))
        if mode == self.mode:
            return
        self._mode_selection = (self._selected_id, self._selection_explicit)
        self.offset = 0
        self.table.verticalScrollBar().setValue(0)
        self.mode = mode
        if self.isVisible():
            self.prices.ensure(mode)
        self._render()

    def _prices_changed(self, mode):
        if mode == self.mode and self.isVisible():
            self._render()

    def _market_rows(self):
        snapshot = self.prices.snapshot(self.mode)
        if snapshot:
            return list(snapshot["items"].values())
        if is_seasonal(self.mode):
            return []
        # A previously downloaded Items index remains searchable on a cold market cache.
        index = self.items.browser.index
        return list(index.items) if index is not None else []

    def _best_trader(self, item):
        return best_trader_resale(item, self.items.trader_prices, self.mode)

    def _name(self, item):
        return self.item_catalog.names.get(item["id"]) or item["name"]

    def _filters_changed(self, *_):
        self._mode_selection = None
        self.offset = 0
        self._render()

    def _sort_changed(self):
        self._search_timer.stop()
        if not self._selection_explicit:
            self._selected_id = None
        self.table.verticalScrollBar().setValue(0)
        self._filters_changed()

    def _select_row(self, *_):
        self._selection_changed()
        self._mark_selection()

    def _mark_selection(self, *_):
        self._mode_selection = None
        self._selection_explicit = self._selected_id is not None

    def _step(self, direction):
        self._mode_selection = None
        self.offset += direction * PAGE_SIZE
        self._selected_id = None
        self._selection_explicit = False
        self._render()

    def _render(self):
        mode = self.mode
        snapshot = self.prices.snapshot(mode)
        loading = self.prices.loading(mode)
        error = self.prices.error(mode)
        self.refresh_button.setEnabled(not loading)
        stamp = _utc(datetime.fromtimestamp(snapshot["downloaded"], timezone.utc)) if snapshot else ""
        stale = bool(snapshot and datetime.now(timezone.utc).timestamp() - snapshot["downloaded"] >= TTL)
        if loading:
            status = "Refreshing · showing cached prices" if snapshot else "Loading market prices…"
        elif error:
            status = "Offline · cached prices may be stale" if snapshot else "Error · market prices unavailable"
        elif stale:
            status = "Cached prices may be stale"
        elif snapshot and snapshot.get("from_disk"):
            status = "Cached prices"
        else:
            status = "Prices available" if snapshot else "Market prices unavailable"
        self.source.setText(f"Tarkov.dev · {status}" + (f" · Downloaded {stamp}" if stamp else ""))
        self.source.setStyleSheet(f"color: {theme.AMBER};" if error or stale else "")
        self.source.setToolTip(error or "Download time and quote timestamps are reported separately.")

        query = self.search.text().strip()
        rows = self._market_rows()
        index = self.items.browser.index
        identity = {row["id"]: row for row in index.items} if not is_seasonal(mode) and index is not None and index.ready else {}
        if query:
            search_rows = [
                {**row, "name": self._name(row),
                 "shortName": identity.get(row["id"], {}).get("shortName") or row.get("shortName", "")}
                for row in rows
            ]
            rows = search_index(search_rows, query)
        order = self.sort.currentData()
        if order is not None or not query:
            rows.sort(key=lambda row: (self._name(row).casefold(), row["id"]))
        if order == "name_desc":
            rows.sort(key=lambda row: self._name(row).casefold(), reverse=True)
        elif order and order.startswith(("flea_", "trader_")):
            descending = order.endswith("_desc")
            trader = order.startswith("trader_")

            def price_key(row):
                value = (self._best_trader(row) or {}).get("price_rub") if trader else row.get("price")
                if type(value) is not int or value <= 0:
                    return (True, 0)
                return (False, -value if descending else value)

            rows.sort(key=price_key)
        if self._mode_selection is not None and (snapshot or error):
            self._selected_id, self._selection_explicit = self._mode_selection
            self._mode_selection = None
        if self._selected_id and rows:
            position = next((i for i, row in enumerate(rows) if row["id"] == self._selected_id), None)
            if position is not None:
                self.offset = position // PAGE_SIZE * PAGE_SIZE
        self.offset = max(0, min(self.offset, (len(rows) - 1) // PAGE_SIZE * PAGE_SIZE))
        self._visible_rows = rows[self.offset:self.offset + PAGE_SIZE]
        scroll_position = self.table.verticalScrollBar().value()
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(len(self._visible_rows))
        selected = 0
        for index, item in enumerate(self._visible_rows):
            if item["id"] == self._selected_id:
                selected = index
            name = self._name(item)
            label = QTableWidgetItem(name)
            label.setToolTip(name)
            label.setIcon(self._placeholder)
            self.table.setItem(index, 0, label)
            for column, price in ((1, item.get("price")), (2, (self._best_trader(item) or {}).get("price_rub"))):
                cell = QTableWidgetItem(_rub(price))
                cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(index, column, cell)
        if self._visible_rows:
            self.table.setCurrentCell(selected, 0)
        self.table.verticalScrollBar().setValue(scroll_position)
        self.table.blockSignals(False)
        self.previous.setEnabled(self.offset > 0)
        self.next.setEnabled(self.offset + PAGE_SIZE < len(rows))
        self.results.setText(
            f"{self.offset + 1}–{self.offset + len(self._visible_rows)} of {len(rows)}"
            if rows else ("Loading…" if loading else "No items found" if snapshot else "No cached items")
        )
        self._selection_changed()

    def _selected(self):
        index = self.table.currentRow()
        return self._visible_rows[index] if 0 <= index < len(self._visible_rows) else None

    def _selection_changed(self, *_):
        item = self._selected()
        previous = self._selected_id
        self._selected_id = item["id"] if item else None
        if self._selected_id != previous:
            self._selection_explicit = False
        self.open_button.setEnabled(item is not None)
        self.name.setText(self._name(item) if item else "Select an item")
        self.short_name.setText(item.get("shortName", "") if item else "")
        if previous != self._selected_id or self.image.pixmap().isNull():
            self.image.setPixmap(self._placeholder.pixmap(44, 44))
        item = item or {}
        trader = self._best_trader(item) if item else None
        price = item.get("price")
        slot = gross_per_slot(item)
        values = {
            "price": _rub(price), "average": _rub(item.get("average")),
            "trader": f"{trader['trader']} · {_rub(trader['price_rub'])}" if trader else DASH,
            "slots": f"{slot:,.0f} ₽/slot" if slot is not None else DASH,
            "difference": _rub(price - trader["price_rub"]) if price is not None and trader else DASH,
        }
        for key, value in values.items():
            self.values[key].setText(value)
        restriction = "Flea listing restricted" if item.get("restricted") else ""
        if not restriction and item.get("min_level"):
            restriction = f"Published item listing level: {item['min_level']}"
        self.eligibility.setText(restriction)
        self.eligibility.setVisible(bool(restriction))
        self._update_quote_age()
        self.usage_panel.set_item(self.mode, self._selected_id)
        self._schedule_icons()

    def _update_quote_age(self):
        item = self._selected()
        text, style = _quote_age(item.get("scan"), datetime.now(timezone.utc)) if item else (DASH, "")
        label = self.values["scan"]
        label.setText(text)
        if label.styleSheet() != style:
            label.setStyleSheet(style)

    def _schedule_icons(self, *_):
        if self.isVisible() and self._visible_rows:
            self._icon_timer.start()

    def _load_icons(self):
        if not self.isVisible():
            return
        first = max(self.table.rowAt(0), 0)
        last = self.table.rowAt(self.table.viewport().height() - 1)
        if last < 0:
            last = len(self._visible_rows) - 1
        for row in range(first, last + 1):
            item_id = self._visible_rows[row]["id"]
            icon = self.thumbnails.request(item_id)
            self.table.item(row, 0).setIcon(self._placeholder if icon.isNull() else icon)
        if self._selected_id:
            image = self._previews.request(self._selected_id)
            if image.isNull():
                image = self.thumbnails.cached(self._selected_id)
            self.image.setPixmap((self._placeholder if image.isNull() else image).pixmap(56, 56))

    def _open_selected(self):
        item = self._selected()
        if item:
            self.item_requested.emit(item["id"], self._name(item), self.mode)
