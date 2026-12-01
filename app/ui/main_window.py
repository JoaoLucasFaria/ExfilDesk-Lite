"""ExfilDesk · LITE — primeira versão.

Interface em PySide6, sem navegador embutido.
Consulta dados de missões pela API JSON do tarkov.dev e usa cache no HD.
"""

from __future__ import annotations

from asyncio import tasks
from collections import Counter
import html
import json
import sqlite3
import sys
from pathlib import Path
from app.models.game_modes import LEGACY_MODES, SEASON_URL, api_mode, is_seasonal, mode_name, parse_season, stored_season, valid_profile_mode
from app.branding import APP_NAME, COMPANION_TITLE, OVERLAY_TITLE
from app.services.traders import get_trader_name
from urllib.parse import urlparse
from app.services.tarkov_api import TarkovApi
from app.services.cache_manager import CacheManager
from app.services.pmc_catalog_bundle import BUNDLE_DIR, MIN_QUESTS, QUEST_BASE, PmcCatalogStore, load_bundle
from app.services.pmc_enriched import SOURCE_MIRROR_URL, SOURCE_URL, save_requirements
from app.services.cache_maintenance import clear_downloaded_image_cache
from app.services.progress_manager import ProgressManager
from app.services.profile_storage import ProfilePaths, ProfileSession, seed_catalogs, user_data_root
from app.services.pmc_onboarding import onboarding_state, preferences_are_blank
from app.services.progress_transfer import ProgressTransfer
from app.services.companion_preferences import CompanionPreferences
from app.ui.companion_window import CompanionWindow
from app.ui.companion_overlay import CompanionOverlay
from app.services.item_catalog import ItemCatalog
from app.models.quest_status import ACTIVE, COMPLETED, NOT_STARTED, STATUS_LABELS
from app.models.guide_catalog import GuideCatalog
from app.models.pmc_main_goals import GoalState, configure_main_goals_catalog
from app.services.guide_images import GuideImageCache
from app.services.item_key_guides import KeyDetailsCatalog
from app.ui.guide_viewer import GuideDialog
from app.ui.quests_presentation import QUEST_ROW_DETAILS, QuestBrowserSplitter, QuestRowDelegate
from app.services.item_hideout_requirements import ItemHideoutRequirements
from app.services.companion_items import CompanionItems
from app.services.flea_market_prices import FleaMarketPrices
from app.services.item_thumbnails import ItemThumbnails
from app.ui.flea_market_page import FleaMarketPage
from app.ui import desktop_theme as theme
from app.ui.maps_page import MapsPage
from app.ui.maps_tab import MapsTab
from app.ui.items_page import ItemsPage
from app.ui.my_pmc_page import MyPMCPage
from app.ui.settings_page import SettingsPage
from app.ui.onboarding_page import OnboardingPage
from app.ui.windows_caption import apply_dark_caption

from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QSettings, QSignalBlocker, QSize, QTimer, Qt
from PySide6.QtWidgets import (
    QFrame,
    QLayout,
    QSizePolicy,
    QApplication,
    QStackedWidget,
    QHBoxLayout,
    QLabel,
    QAbstractSpinBox,
    QCheckBox,
    QScrollArea,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.models.seasonal_questline import with_seasonal_questline
from app.models.quest import (
    extract_tasks,
    extract_translations,
    localize,
    name_of,
)

from app.models.rewards import (
    get_reward_item_ids,
    render_reward_html,
)

from app.models.quest_dependencies import (
    build_reverse_requirements,
    get_quest_id,
    get_task_requirements,
)
from app.ui.scroll_safe_controls import ScrollSafeComboBox, ScrollSafeSpinBox



# Project root directory
APP_DIR = Path(__file__).resolve().parents[2]

# Local cache directory
CACHE_DIR = APP_DIR / "cache"

# Base URL for the Tarkov API for quests and translations
BASE_URL = QUEST_BASE
SEASONAL_QUEST_BASE = "https://json.tarkov.dev"

def esc(value: object) -> str:
    return html.escape(str(value), quote=True)

class TarkovWikiLite(QMainWindow):

    """Main window for ExfilDesk · LITE."""
    
    def __init__(self, *, sandbox_root: Path | None = None, onboarding_preview=False,
                 legacy_root=None, accept_legacy_conflict=False) -> None:
        super().__init__()

        self.is_sandbox = sandbox_root is not None
        self.profile_session = None
        if self.is_sandbox:
            root = Path(sandbox_root)
            if legacy_root is None:
                paths = ProfilePaths(root, root / "cache", root / "backups")
            else:
                self.profile_session = ProfileSession(root, legacy_root)
                paths = self.profile_session.paths
        else:
            self.profile_session = ProfileSession(
                user_data_root(), legacy_root or APP_DIR, accept_conflict=accept_legacy_conflict,
            )
            paths = self.profile_session.paths
        seed_catalogs(Path(legacy_root) / "cache" if legacy_root else CACHE_DIR, paths.cache)
        title = APP_NAME
        self.setWindowTitle(f"{title} [SANDBOX]" if self.is_sandbox else title)
        self.resize(1120, 720)
        self.setMinimumSize(850, 550)

        # Services
        self.api = TarkovApi(self)
        self.pmc_catalog_store = PmcCatalogStore(paths.profile / "pmc_catalogs")
        configure_main_goals_catalog(paths.profile / "pmc_catalogs")
        installed = self.pmc_catalog_store.load()
        bundle, bundle_error = installed.bundle, ""
        if bundle is None and BUNDLE_DIR.exists():
            try:
                bundle = load_bundle(BUNDLE_DIR)
            except (OSError, ValueError, RecursionError) as error:
                bundle_error = str(error)
        self.cache = CacheManager(
            paths.cache, bundle=bundle, bundle_error=bundle_error,
            prefer_bundle=installed.bundle is not None,
        )
        self._catalog_download_pending = False
        self.guide_images = GuideImageCache(
            paths.cache / "guide_images",
            self,
        )
        self.item_catalog = ItemCatalog(
            self.api,
            paths.cache / "item_names_en.json",
        )
        paths.preferences.parent.mkdir(parents=True, exist_ok=True)
        self.settings = QSettings(
            str(paths.preferences), QSettings.Format.IniFormat, self,
        )
        self.settings.setFallbacksEnabled(False)
        previous_season = stored_season(self.settings)
        self._season = previous_season if previous_season and previous_season.active else None
        self.guide_catalog = GuideCatalog(
            paths.profile / "guide_catalogs",
            external=self.settings.value("guides/external_folder", "", str),
        )
        setup_allowed = not self.is_sandbox or onboarding_preview
        self.progress = ProgressManager(
            paths.database,
            start_onboarding=setup_allowed and preferences_are_blank(self.settings),
        )
        pending, self._initial_mode = onboarding_state(self.progress, self.settings)
        self._onboarding_pending = setup_allowed and pending
        self.companion_preferences = CompanionPreferences(self.settings)
        # Application state
        self.tasks = []
        self.filtered_tasks = []
        self.quests_loaded = False
        self.nav_buttons = {}
        # Quest waiting to be selected after loading
        self.pending_quest_id: str | None = None
        self._quest_request_generation = 0
        self._quest_selection_by_mode: dict[str, str] = {}

        # Main layout
        central = QWidget()
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Sidebar
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(205)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 17, 12, 13)
        sidebar_layout.setSpacing(4)

        brand = QWidget()
        brand.setObjectName("BrandBlock")
        brand_layout = QHBoxLayout(brand)
        brand_layout.setContentsMargins(5, 0, 0, 3)
        brand_layout.setSpacing(theme.SMALL)
        mark = QLabel()
        mark.setPixmap(theme.icon("brand", 34).pixmap(34, 34))
        brand_layout.addWidget(mark)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(1)
        name, edition = APP_NAME.split(" · ", 1)
        brand_text.addWidget(self._theme_label(name, "brand"))
        brand_text.addWidget(self._theme_label(edition, "brandEdition"))
        brand_layout.addLayout(brand_text, 1)
        sidebar_layout.addWidget(brand)
        if self.is_sandbox:
            indicator = self._theme_label("PMC SANDBOX · Temporary", "sandboxBadge")
            indicator.setToolTip("Temporary profile")
            sidebar_layout.addWidget(indicator, alignment=Qt.AlignmentFlag.AlignLeft)
        sidebar_layout.addSpacing(8)
        sidebar_layout.addWidget(self._theme_divider())
        sidebar_layout.addSpacing(5)

        for page_id, text in theme.NAVIGATION:
            if page_id == "settings":
                continue
            sidebar_layout.addWidget(self._nav_button(page_id, text))

        sidebar_layout.addSpacing(6)
        companion = QPushButton("Open Companion")
        companion.setObjectName("CompanionAction")
        companion.setIcon(theme.icon("companion"))
        companion.setMinimumHeight(38)
        companion.clicked.connect(self.open_companion_mode)
        sidebar_layout.addWidget(companion)
        sidebar_layout.addStretch()
        sidebar_layout.addWidget(self._theme_divider())
        sidebar_layout.addWidget(self._create_game_mode_control())
        sidebar_layout.addWidget(self._nav_button("settings", "Settings"))

        root_layout.addWidget(sidebar)

        # Page container
        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack, 1)

        self.page_ids = {
            "home": 0,
            "quests": 1,
            "items": 2,
            "flea": 3,
            "my_pmc": 4,
        }

        self.home_page = self._create_home_page()
        self.stack.addWidget(self.home_page)
        self.stack.addWidget(self._create_quests_page())

        item_thumbnails = ItemThumbnails(paths.cache / "item_thumbnails", self.api.network, self)
        self.items_page = ItemsPage(
            api=self.api,
            cache=self.cache,
            initial_mode=self.mode.currentData(),
            open_quest=self.open_quest_from_items,
            hideout_catalog=ItemHideoutRequirements(
                self.api, paths.cache, bundle=bundle, prefer_bundle=self.cache.prefer_bundle,
            ),
            item_thumbnails=item_thumbnails,
            key_catalog=KeyDetailsCatalog(profile=paths.profile),
            guide_images=self.guide_images,
        )
        self.stack.addWidget(self.items_page)

        self.flea_page = FleaMarketPage(
            FleaMarketPrices(paths.cache, self), self.items_page, self.item_catalog,
            item_thumbnails, self.mode,
        )
        self.companion_items = CompanionItems(
            self.settings, self.flea_page.prices, self.items_page.trader_prices,
            self.items_page.browser.index, self.item_catalog, item_thumbnails, self,
        )
        self.flea_page.item_requested.connect(self.open_item_in_items)
        self.mode.currentIndexChanged.connect(lambda: self.items_page.set_mode(self.mode.currentData()))
        self.stack.addWidget(self.flea_page)

        transfer = ProgressTransfer(self.progress, self.settings, paths.backups)
        self.pmc_page = MyPMCPage(
              progress=self.progress,
              cache=self.cache,
              global_mode_combo=self.mode,
              settings=self.settings,
              on_progress_changed=self._refresh_progress_views,
              on_pin_changed=self._refresh_pin_views,
              hideout_catalog=self.items_page.hideout_requirements,
              progress_transfer=transfer,
              hideout_item_names=self._hideout_item_names,
              needed_item_names=self._needed_item_names,
              needed_short_names=self._needed_item_short_names,
              item_thumbnails=item_thumbnails,
              initialize_profile=not self._onboarding_pending,
              download_catalogs=self._download_pmc_catalogs,
              open_data_settings=lambda: self.open_page("settings"),
          )
        self.items_page.offer_profile = self.pmc_page.item_offer_profile
        self.pmc_page.hideout.item_requested.connect(self.open_item_from_hideout)
        self.flea_page.usage_panel.bind(self.pmc_page)
        self.flea_page.usage_panel.source_requested.connect(self.open_pmc_requirement)
        self.stack.addWidget(self.pmc_page)
        self.mode.currentIndexChanged.connect(self._refresh_home_pmc)
        self.maps_page = MapsPage(
            self.settings, paths.cache / "maps", local_dir=paths.profile / "map_images",
        )
        self.maps_tab = MapsTab(self.maps_page, (self.maps_page.location.itemText(i)
                                                  for i in range(self.maps_page.location.count())))
        self.page_ids["maps"] = self.stack.addWidget(self.maps_tab)

        self.settings_page = SettingsPage(
            self.companion_preferences, self.mode, transfer, self._reload_transferred_progress,
            lambda: self._clear_item_cache(item_thumbnails),
            guide_catalog=self.guide_catalog, guide_settings=self.settings,
            on_guides_changed=self._refresh_guide_references,
            pmc_catalog_store=self.pmc_catalog_store, installed_pmc_catalog=installed,
            download_catalogs=self._download_pmc_catalogs,
            main_goals_path=paths.profile / "pmc_catalogs" / "pmc_main_goals_catalog.json",
        )
        self.page_ids["settings"] = self.stack.addWidget(self.settings_page)
        self.mode.currentIndexChanged.connect(self._load_active_quests)
        self._season_expiry_timer = QTimer(self)
        self._season_expiry_timer.setInterval(60_000)
        self._season_expiry_timer.timeout.connect(self._expire_season_if_needed)
        self._season_expiry_timer.start()
        if self._onboarding_pending:
            self.onboarding_page = OnboardingPage(
                self.progress, self.settings, transfer, self._onboarding_finished,
            )
            self.page_ids["onboarding"] = self.stack.addWidget(self.onboarding_page)
            for button in self.nav_buttons.values():
                button.setEnabled(False)

        self.setStyleSheet(theme.DESKTOP_QSS)

        if self._onboarding_pending:
            self.open_page("onboarding")
        else:
            self.open_page("my_pmc" if self.is_sandbox else "home")



    def _onboarding_finished(self, mode):
        with QSignalBlocker(self.mode):
            self.mode.setCurrentIndex(self.mode.findData(mode))
        self.mode.setEnabled(True)
        self.season_lookup.setEnabled(True)
        self.items_page.set_mode(mode)
        self.settings_page._show_profile(self.mode)
        self.flea_page.set_mode(mode)
        self._initial_mode = mode
        self._onboarding_pending = False
        self._persist_active_mode()
        self._reload_transferred_progress()
        for button in self.nav_buttons.values():
            button.setEnabled(True)
        self.home_setup_hint.setText("Profile ready. Open My PMC to record your actual progress.")
        self.home_setup_hint.show()
        self.open_page("home")

    def _create_game_mode_control(self):
        block = QWidget()
        block.setObjectName("SidebarProfile")
        layout = QVBoxLayout(block)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(2)
        title = self._theme_label("CURRENT PROFILE", "sidebarCaption")
        title.setFixedHeight(14)
        layout.addWidget(title)
        self.mode = ScrollSafeComboBox()
        self.mode.setObjectName("SidebarMode")
        self.mode.setFixedHeight(32)
        self.mode.setAccessibleName("Active game mode")
        for mode in LEGACY_MODES:
            self.mode.addItem(mode_name(mode), mode)
        if self._season is not None:
            self.mode.addItem("Seasonal PvP", self._season.profile_key)
        saved = self.settings.value("game/active_mode", "", str)
        if not self._onboarding_pending:
            restored = self.mode.findData(saved or self.settings.value("seasonal/selected", "", str))
            fallback = self.mode.findData(self.settings.value("game/last_standard_mode", self._initial_mode))
            self.mode.setCurrentIndex(restored if restored >= 0 else max(0, fallback))
        self.mode.setEnabled(not self._onboarding_pending)
        layout.addWidget(self.mode)
        season_row = QHBoxLayout()
        season_row.setSpacing(4)
        self.season_indicator = self._theme_label("Season identified", "sidebarSeason")
        season_row.addWidget(self.season_indicator, 1)
        self.season_message = self._theme_label("", "sidebarFeedback")
        self.season_message.setTextFormat(Qt.TextFormat.PlainText)
        self.season_message.setWordWrap(True)
        self.season_message.setMinimumHeight(30)
        season_row.addWidget(self.season_message, 1)
        self.season_lookup = QToolButton()
        self.season_lookup.setObjectName("SidebarSeasonAction")
        self.season_lookup.setIcon(theme.icon("refresh", 14))
        self.season_lookup.setIconSize(QSize(14, 14))
        self.season_lookup.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.season_lookup.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.season_lookup.clicked.connect(self.identify_season)
        self.season_lookup.setEnabled(not self._onboarding_pending)
        season_row.addWidget(self.season_lookup, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(season_row)
        self._show_season_status()
        self.mode.currentIndexChanged.connect(self._persist_active_mode)
        return block

    def _expire_season_if_needed(self):
        season = self._season
        if season is None or season.active:
            return
        active = self.mode.currentData()
        with QSignalBlocker(self.mode):
            index = self.mode.findData(season.profile_key)
            if index >= 0:
                self.mode.removeItem(index)
            if active == season.profile_key:
                self.mode.setCurrentIndex(-1)
        self._season = None
        if active == season.profile_key:
            fallback = self.mode.findData(self.settings.value("game/last_standard_mode", "", str))
            self.mode.setCurrentIndex(max(fallback, 0))
        self.settings_page.refresh_reset_target()
        self._show_season_status("Season expired.")

    def _show_season_status(self, message=None):
        season = self._season
        action = "Check Current Season" if season else "Identify Season"
        self.season_lookup.setText("Check" if season else ("Identify" if message else action))
        self.season_lookup.setAccessibleName(action)
        self.season_lookup.setToolTip(action)
        self.season_indicator.setVisible(season is not None and not message)
        self.season_indicator.setToolTip(f"Season ID: {season.id}" if season else "")
        self.season_message.setText(message or "")
        self.season_message.setToolTip(message or "")
        self.season_message.setVisible(bool(message))

    def identify_season(self):
        if not self.season_lookup.isEnabled():
            return
        self.season_lookup.setEnabled(False)
        self._show_season_status("Checking current season...")

        def received(payload, error):
            try:
                season = parse_season(payload)
                if error or not season or not season.active:
                    message = "Could not check season." if error else "No valid season found."
                    self._show_season_status(message)
                    return
                previous = stored_season(self.settings)
                if previous and previous.id != season.id:
                    self._show_season_status("New season found.")
                    answer = QMessageBox.question(
                        self, "New Seasonal PvP profile",
                        f"{season.short_label} replaces {previous.short_label} as the current season. "
                        "Enable the new Seasonal profile? Progress in the previous season will be kept.",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                        QMessageBox.StandardButton.Cancel,
                    )
                    if answer != QMessageBox.StandardButton.Yes:
                        self._show_season_status("New season pending.")
                        return
                active = self.mode.currentData()
                self._season = season
                self.settings.setValue("seasonal/identity", json.dumps({
                    "data": {"id": season.id, "start": season.start, "end": season.end},
                }))
                self.settings.sync()
                with QSignalBlocker(self.mode):
                    if previous and previous.id != season.id:
                        old = self.mode.findData(previous.profile_key)
                        if old >= 0:
                            self.mode.removeItem(old)
                    if self.mode.findData(season.profile_key) < 0:
                        self.mode.addItem("Seasonal PvP", season.profile_key)
                    if not is_seasonal(active):
                        self.mode.setCurrentIndex(self.mode.findData(active))
                    elif active != season.profile_key:
                        self.mode.setCurrentIndex(-1)
                if is_seasonal(active) and active != season.profile_key:
                    self.mode.setCurrentIndex(self.mode.findData(season.profile_key))
                self.settings_page.refresh_reset_target()
                self._show_season_status()
            finally:
                self.season_lookup.setEnabled(True)

        self.api.get_json(SEASON_URL, received)

    def _persist_active_mode(self, *_):
        mode = self.mode.currentData()
        if not valid_profile_mode(mode):
            return
        self.settings.setValue("game/active_mode", mode)
        if is_seasonal(mode):
            self.settings.setValue("seasonal/selected", mode)
        else:
            self.settings.setValue("game/last_standard_mode", mode)
            self.settings.remove("seasonal/selected")
        self.settings.sync()

    def open_companion_mode(self) -> None:
        """Open the independent companion window."""

        mode = self.mode.currentData()

        if self.companion_preferences.load()["display_mode"] == "overlay":
            if hasattr(self, "companion_window") and self.companion_window.isVisible():
                self.companion_window.close()
            if not hasattr(self, "overlay_window"):
                self.overlay_window = CompanionOverlay(
                    self.progress, self.cache, self.guide_images, self.companion_preferences,
                    guide_lookup=self.guide_catalog.lookup,
                    on_quest_completed=self._refresh_progress_views,
                    items_catalog=self.companion_items,
                    map_pins=self.maps_page.pins,
                )
                if self.is_sandbox:
                    self.overlay_window.setWindowTitle(f"{OVERLAY_TITLE} [SANDBOX]")
                self.overlay_window.preferences_changed.connect(self.settings_page.reflect_overlay_changes)
                self.settings_page.auto_hide_delay_changed.connect(self.overlay_window.set_auto_hide_delay)
            message = self.overlay_window.open_overlay(mode, self.companion_preferences.overlay_options(), self.screen())
            if message:
                self.settings_page.message.setText(message)
                self.status.setText(message)
            return

        if hasattr(self, "overlay_window"):
            self.overlay_window.close()
        first_open = not hasattr(self, "companion_window")
        if first_open:
            self.companion_window = CompanionWindow(
                self.progress,
                self.cache,
                mode,
                settings=self.settings, image_cache=self.guide_images,
                guide_lookup=self.guide_catalog.lookup,
                on_quest_completed=self._refresh_progress_views,
                items_catalog=self.companion_items,
                map_pins=self.maps_page.pins,
            )
            self.companion_window.objective_progress_changed.connect(self._companion_objectives_changed)
            if self.is_sandbox:
                self.companion_window.setWindowTitle(f"{COMPANION_TITLE} [SANDBOX]")
        else:
            self.companion_window.set_mode(mode)

        companion = self.companion_window
        companion.show()
        options = self.companion_preferences.window_options()
        if first_open or options != self._applied_companion_options:
            self._place_companion(companion, options, first_open)
            self._applied_companion_options = options

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_caption(self, theme.BACKGROUND, theme.TEXT)

    def closeEvent(self, event):
        overlay = getattr(self, "overlay_window", None)
        if overlay is not None:
            overlay.close()
        companion = getattr(self, "companion_window", None)
        self.settings.sync()
        super().closeEvent(event)
        if (event.isAccepted() and self.profile_session is not None
                and (companion is None or not companion.isVisible())):
            self.profile_session.close()

    def _place_companion(self, companion, options, first_open):
        screens = QApplication.screens()
        configured_placement = any(key in options for key in ("monitor", "position", "vertical_position"))
        place = configured_placement or (
            first_open and len(screens) > 1 and not companion.geometry_restored
        )
        target = companion.screen()
        if place:
            target = next((screen for screen in screens if screen.name() == options.get("monitor")), None)
            if target is None:
                target = next((screen for screen in screens if screen != self.screen()), self.screen())
        if target is None:
            return
        area = target.availableGeometry()
        if "panel_width" in options:
            companion.resize(min(options["panel_width"], area.width()), companion.height())
        if place:
            space_x = max(0, area.width() - companion.frameGeometry().width())
            inset = min(12, space_x // 2)
            x = inset if options.get("position") == "left" else space_x - inset
            space_y = max(0, area.height() - companion.frameGeometry().height())
            y = space_y * options.get("vertical_position", 0) // 100 if configured_placement else min(30, space_y)
            companion.move(area.left() + x, area.top() + y)

    def get_quest_progress_summary(
        self,
        task: dict,
        mode: str,
        *, recorded=None,
    ) -> str:
        """Summarize saved progress for a quest."""

        quest_id = str(task.get("id") or "")

        if not quest_id:
            return "Progress unavailable"

        progress = recorded if recorded is not None else self.progress.get_quest_objective_progress(mode, quest_id)

        objectives = task.get("objectives") or []

        if isinstance(objectives, dict):
            objectives = list(objectives.values())

        if not isinstance(objectives, list):
            return "Progress unavailable"

        total = 0
        completed = 0
        partial = 0

        for objective in objectives:
            if not isinstance(objective, dict):
                continue

            if not objective.get("description"):
                continue

            objective_id = str(objective.get("id") or "")

            if not objective_id:
                continue

            count = objective.get("count")

            if (
                isinstance(count, (int, float))
                and not isinstance(count, bool)
                and count > 1
            ):
                required = int(count)
            else:
                required = 1

            saved = progress.get(objective_id, 0)

            total += 1

            if saved >= required:
                completed += 1
            elif saved > 0:
                partial += 1

        if total == 0:
            return "No trackable objectives"

        summary = f"{completed}/{total} objectives completed"

        if partial:
            summary += f" | {partial} in progress"

        return summary



    def refresh_home_pins(self) -> None:
        """Show all pinned quests with expandable details."""
        mode = self.mode.currentData()
        for name in ("overlay_window", "companion_window"):
            window = getattr(self, name, None)
            if window is not None:
                if window.mode != mode:
                    window.set_mode(mode)
                elif window.isVisible():
                    window.refresh()

        mode_label = mode_name(mode)
        pinned_ids = self.progress.get_pinned_quests(mode, include_completed=False)

        self.home_pins_info.setText(
            f"{len(pinned_ids)} pinned quests - {mode_label}"
        )

        while self.home_pins_layout.count():
            item = self.home_pins_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        self.home_card_panels = {}
        self.home_card_buttons = {}

        if not pinned_ids:
            self.home_expanded_quest_id = None
            empty = QLabel(
                "No pinned quests yet. Pin one in Quests or My PMC Tasks."
            )
            empty.setWordWrap(True)
            empty.setProperty("role", "empty")
            self.home_pins_layout.addWidget(empty)
            return

        tasks = self.tasks or with_seasonal_questline(mode, self.cache.load_tasks(mode) or [])
        tasks_by_id = {
            str(task["id"]): task
            for task in tasks
            if task.get("id")
        }

        if self.home_expanded_quest_id not in pinned_ids:
            self.home_expanded_quest_id = None

        for quest_id in pinned_ids:
            task = tasks_by_id.get(quest_id)
            quest_name = (
                name_of(task.get("name"))
                if task else f"Quest {quest_id[:8]}"
            )

            summary = (
                self.get_quest_progress_summary(task, mode)
                if task else "Quest data unavailable"
            )

            card = QFrame()
            card.setObjectName("HomeQuestCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(3, 3, 3, 3)
            card_layout.setSpacing(4)

            button = QPushButton()
            button.setObjectName("PinnedQuest")
            button.setMinimumHeight(49)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding,
                QSizePolicy.Policy.Fixed
            )

            self.home_card_buttons[quest_id] = (
                button, quest_name, summary
            )

            button.clicked.connect(
                lambda checked=False, qid=quest_id:
                    self.toggle_home_pinned_details(qid)
            )

            card_layout.addWidget(button)

            details = self.build_home_quest_details(
                task, quest_id, mode
            )

            card_layout.addWidget(details)
            self.home_card_panels[quest_id] = details
            self.home_pins_layout.addWidget(card)

        self.update_home_expanded_state()

    def toggle_home_pinned_details(self, quest_id: str) -> None:
        """Expand one quest without leaving Home."""

        if self.home_expanded_quest_id == quest_id:
            self.home_expanded_quest_id = None
        else:
            self.home_expanded_quest_id = quest_id

        self.update_home_expanded_state()

    def update_home_expanded_state(self) -> None:
        """Keep at most one pinned quest expanded."""

        for quest_id, panel in self.home_card_panels.items():
            expanded = quest_id == self.home_expanded_quest_id
            panel.setVisible(expanded)

            button, name, summary = (
                self.home_card_buttons[quest_id]
            )

            arrow = "▼" if expanded else "▶"
            button.setText(
                f"{arrow}  {name}\n     {summary}"
            )

    def build_home_quest_details(
        self, task: dict | None, quest_id: str, mode: str
    ) -> QWidget:
        """Create readable quest details inside Home."""

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(10)

        actions = QHBoxLayout()
        unpin = QPushButton("Unpin")
        unpin.clicked.connect(lambda: self._set_quest_pin(mode, quest_id, False))
        actions.addWidget(unpin)
        complete = QPushButton("Mark Completed")
        complete.clicked.connect(lambda: self._set_quest_completion(mode, quest_id, True))
        actions.addWidget(complete)
        actions.addStretch()
        layout.addLayout(actions)

        if task is None:
            label = QLabel("Quest data unavailable in local cache.")
            label.setWordWrap(True)
            layout.addWidget(label)
            return panel

        trader = QLabel(
            f"TRADER: {get_trader_name(task.get('trader'))}"
        )
        trader.setProperty("role", "sectionTitle")
        layout.addWidget(trader)

        description = (
            task.get("description")
            or task.get("startText")
            or ""
        )

        if isinstance(description, dict):
            description = (
                description.get("text")
                or description.get("description")
                or ""
            )

        if isinstance(description, str) and description.strip():
            description_label = QLabel(description.strip())
            description_label.setWordWrap(True)
            description_label.setTextFormat(
                Qt.TextFormat.PlainText
            )
            description_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(description_label)

        objective_title = QLabel("OBJECTIVES")
        objective_title.setProperty("role", "sectionTitle")
        layout.addWidget(objective_title)

        objectives = task.get("objectives") or []
        if isinstance(objectives, dict):
            objectives = list(objectives.values())

        visible = 0
        if isinstance(objectives, list):
            for objective in objectives:
                if not isinstance(objective, dict):
                    continue

                text = objective.get("description")
                if not text:
                    continue

                visible += 1
                objective_id = str(objective.get("id") or "")
                count = objective.get("count")

                required = (
                    int(count)
                    if isinstance(count, (int, float))
                    and not isinstance(count, bool)
                    and count > 1
                    else 1
                )

                saved = (
                    self.progress.get_objective_progress(
                        mode, quest_id, objective_id
                    )
                    if objective_id else 0
                )

                marker = "✓" if saved >= required else "○"
                quantity = (
                    f" ({saved}/{required})"
                    if required > 1 else ""
                )

                label = QLabel(
                    f"{marker}  {text}{quantity}"
                )
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)
                layout.addWidget(label)

        if visible == 0:
            layout.addWidget(
                QLabel("No trackable objectives available.")
            )

        guide = self.guide_catalog.lookup(task)
        if guide.images:
            guide_button = QPushButton(
                f"VIEW LOCATION GUIDE ({len(guide.images)} images)"
            )
            guide_button.clicked.connect(
                lambda checked=False, current=task:
                    self.open_home_quest_guide(current)
            )
            layout.addWidget(guide_button)

        else:
            message = QLabel(guide.message)
            message.setWordWrap(True)
            layout.addWidget(message)

        full_button = QPushButton("OPEN IN QUESTS")
        full_button.clicked.connect(
            lambda checked=False, qid=quest_id:
                self.open_pinned_quest(qid)
        )
        layout.addWidget(full_button)

        return panel

    def open_home_quest_guide(self, task: dict) -> None:
        """Open a quest's image gallery directly from Home."""

        guide = self.guide_catalog.lookup(task)
        if not guide.images:
            self.refresh_home_pins()
            return

        dialog = GuideDialog(
            name_of(task.get("name")),
            guide.images,
            self.guide_images,
            self,
        )
        dialog.exec()



    def open_pinned_quest(self, quest_id: str) -> None:
        """Open the Quests page and select a pinned quest."""

        self.pending_quest_id = str(quest_id)

        # Remove any previous search filter
        self.search.clear()

        # Navigate to the quest browser
        self.open_page("quests")

        # Select immediately if data is already available
        self._select_pending_quest()


    def _select_pending_quest(self) -> None:
        """Select a quest when its data is available."""

        if not self.pending_quest_id or not self.tasks:
            return

        for index, task in enumerate(self.filtered_tasks):
            if str(task.get("id")) == self.pending_quest_id:
                self.quest_list.setCurrentRow(index)
                self.pending_quest_id = None
                return

        self.status.setText(
            "Pinned quest not found in the loaded quest list."
        )
        self.pending_quest_id = None



    def _refresh_home_pmc(self) -> None:
        if self.stack.currentWidget() is not self.home_page:
            return
        mode = self.mode.currentData()
        name, faction, level = self.pmc_page.profile_identity()
        identity = f"{name}  ·  " if name else ""
        self.home_pmc_identity.setText(
            f"{identity}{self.mode.currentText()}  ·  {faction}  ·  Level {level}"
        )
        counts = Counter(self.progress.get_quest_statuses(mode).values())
        self.home_pmc_progress.setText(
            f"Recorded quests  ·  {counts[ACTIVE]} active  ·  {counts[COMPLETED]} completed"
        )

    @staticmethod
    def _theme_label(text, role):
        label = QLabel(text)
        label.setProperty("role", role)
        return label

    @staticmethod
    def _theme_divider():
        line = QFrame()
        line.setProperty("role", "divider")
        line.setFixedHeight(1)
        return line

    def _nav_button(self, page_id, text):
        button = QPushButton(text)
        button.setObjectName("NavButton")
        button.setIcon(theme.icon(page_id))
        button.setCheckable(True)
        button.setMinimumHeight(38)
        button.clicked.connect(lambda _checked=False: self.open_page(page_id))
        self.nav_buttons[page_id] = button
        return button

    def _create_home_page(self) -> QWidget:
        """Show the active PMC profile and keep pinned quests within reach."""
        self.home_expanded_quest_id = None
        self.home_card_panels = {}
        self.home_card_buttons = {}

        page = QScrollArea()
        page.setWidgetResizable(True)
        page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        shell = QHBoxLayout(content)
        shell.setContentsMargins(theme.PAGE_PADDING, theme.PAGE_PADDING, theme.PAGE_PADDING, theme.PAGE_PADDING)
        dashboard = QWidget()
        dashboard.setMaximumWidth(theme.DASHBOARD_MAX_WIDTH)
        shell.addStretch()
        shell.addWidget(dashboard, 1)
        shell.addStretch()
        layout = QVBoxLayout(dashboard)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.SPACING)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        hero = QFrame()
        hero.setObjectName("HomeHero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(23, 17, 22, 18)
        introduction = QVBoxLayout()
        introduction.setSpacing(4)
        title = self._theme_label(APP_NAME, "pageTitle")
        title.setWordWrap(True)
        introduction.addWidget(title)
        slogan = self._theme_label("Your lightweight companion, from raid to exfil.", "dashboardDetail")
        slogan.setWordWrap(True)
        introduction.addWidget(slogan)
        hero_layout.addLayout(introduction, 1)
        mark = QLabel()
        mark.setPixmap(theme.icon("brand", 53).pixmap(53, 53))
        hero_layout.addWidget(mark, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(hero)

        self.home_setup_hint = self._theme_label("", "status")
        self.home_setup_hint.setWordWrap(True)
        self.home_setup_hint.hide()
        layout.addWidget(self.home_setup_hint)

        overview = QFrame()
        overview.setProperty("role", "card")
        overview_layout = QVBoxLayout(overview)
        padding = theme.CARD_PADDING
        overview_layout.setContentsMargins(padding, theme.SPACING, padding, theme.SPACING)
        overview_layout.setSpacing(theme.SMALL)
        header = QHBoxLayout()
        header.addWidget(self._theme_label("My PMC", "sectionTitle"))
        header.addStretch()
        open_pmc = QPushButton("Open My PMC")
        open_pmc.setProperty("role", "primary")
        open_pmc.clicked.connect(lambda: self.open_page("my_pmc"))
        header.addWidget(open_pmc)
        overview_layout.addLayout(header)

        self.home_pmc_identity = self._theme_label("", "identity")
        self.home_pmc_identity.setTextFormat(Qt.TextFormat.PlainText)
        self.home_pmc_identity.setWordWrap(True)
        overview_layout.addWidget(self.home_pmc_identity)
        self.home_pmc_progress = self._theme_label("", "dashboardDetail")
        self.home_pmc_progress.setWordWrap(True)
        overview_layout.addWidget(self.home_pmc_progress)
        layout.addWidget(overview)

        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(theme.SMALL)
        self.home_shortcuts = {}
        for key, text in (*theme.NAVIGATION[2:6], ("companion", "Companion")):
            button = QPushButton(text)
            button.setIcon(theme.icon(key))
            if key == "companion":
                button.clicked.connect(self.open_companion_mode)
            else:
                button.clicked.connect(lambda _checked=False, target=key: self.open_page(target))
            shortcuts.addWidget(button, 1)
            self.home_shortcuts[key] = button
        layout.addLayout(shortcuts)

        layout.addSpacing(5)
        layout.addWidget(self._theme_divider())
        pinned_header = QHBoxLayout()
        pinned_header.addWidget(self._theme_label("Pinned quests", "sectionTitle"))
        pinned_header.addStretch()
        self.home_pins_info = self._theme_label("Loading pinned quests...", "dashboardDetail")
        pinned_header.addWidget(self.home_pins_info)
        layout.addLayout(pinned_header)

        self.home_pins_container = QWidget()
        self.home_pins_layout = QVBoxLayout(self.home_pins_container)
        self.home_pins_layout.setContentsMargins(0, 0, 0, 0)
        self.home_pins_layout.setSpacing(theme.SMALL)
        self.home_pins_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.addWidget(self.home_pins_container)
        layout.addStretch()
        page.setWidget(content)
        return page

    def _create_quests_page(self) -> QWidget:
        """Create the quest browser page."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)

        header = QFrame()
        header.setProperty("role", "card")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(12, 8, 12, 8)
        header_layout.setSpacing(5)
        heading = QHBoxLayout()
        heading.addWidget(self._theme_label("Quests", "sectionTitle"), 1)
        self.quest_result_count = self._theme_label("", "muted")
        heading.addWidget(self.quest_result_count)
        header_layout.addLayout(heading)

        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search quests...")
        self.search.setAccessibleName("Search quests")
        self.search.textChanged.connect(self.filter_tasks)
        toolbar.addWidget(self.search, 1)

        refresh = QPushButton("Refresh")
        refresh.clicked.connect(lambda: self.load_tasks(force=True))
        toolbar.addWidget(refresh)
        header_layout.addLayout(toolbar)
        self.status = self._theme_label("Quest data not loaded", "muted")
        self.status.setWordWrap(True)
        header_layout.addWidget(self.status)
        layout.addWidget(header)

        splitter = QuestBrowserSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.quest_list = QListWidget()
        self.quest_list.setAccessibleName("Quest results")
        self.quest_list.setItemDelegate(QuestRowDelegate(self.quest_list))
        self.quest_list.setUniformItemSizes(True)
        self.quest_list.setMouseTracking(True)
        self.quest_list.setMinimumHeight(65)
        self.quest_list.setMinimumWidth(210)
        self.quest_list.currentRowChanged.connect(self.show_task)
        splitter.addWidget(self.quest_list)

        details_panel = QFrame()
        details_panel.setObjectName("QuestDetailsPanel")
        details_panel.setProperty("role", "card")
        details_layout = QVBoxLayout(details_panel)
        details_layout.setContentsMargins(9, 8, 9, 8)
        details_layout.setSpacing(5)

        identity = QHBoxLayout()
        self.quest_heading = self._theme_label("Quest details", "sectionTitle")
        self.quest_heading.setTextFormat(Qt.TextFormat.PlainText)
        self.quest_heading.setMinimumWidth(0)
        self.quest_heading.setWordWrap(True)
        identity.addWidget(self.quest_heading, 1)
        self.quest_recorded_status = self._theme_label("", "muted")
        identity.addWidget(self.quest_recorded_status)
        details_layout.addLayout(identity)

        self.quest_trader = self._theme_label("", "muted")
        self.quest_trader.setTextFormat(Qt.TextFormat.PlainText)
        self.quest_trader.hide()
        details_layout.addWidget(self.quest_trader)

        actions = QHBoxLayout()
        self.pin_button = QPushButton("Pin Quest")
        self.pin_button.setCheckable(True)
        self.pin_button.setEnabled(False)
        self.pin_button.toggled.connect(self.on_pin_toggled)
        actions.addWidget(self.pin_button)

        self.completed_button = QPushButton("Mark Completed")
        self.completed_button.setCheckable(True)
        self.completed_button.setEnabled(False)
        self.completed_button.toggled.connect(self.on_completed_toggled)
        actions.addWidget(self.completed_button)

        self.guide_button = QPushButton("View Location Guide")
        self.guide_button.setEnabled(False)
        self.guide_button.clicked.connect(self.open_location_guide)
        actions.addWidget(self.guide_button)
        actions.addStretch(1)
        details_layout.addLayout(actions)

        self.guide_status = self._theme_label("", "muted")
        self.guide_status.setWordWrap(True)
        self.guide_status.hide()
        details_layout.addWidget(self.guide_status)

        self.details_splitter = QSplitter(Qt.Orientation.Vertical)
        self.details_splitter.setChildrenCollapsible(False)
        self.objectives_scroll = QScrollArea()
        self.objectives_scroll.setObjectName("QuestObjectives")
        self.objectives_scroll.setWidgetResizable(True)
        self.objectives_scroll.setMinimumHeight(57)
        self.objectives_scroll.hide()
        self.details_splitter.addWidget(self.objectives_scroll)

        self.details = QTextBrowser()
        self.details.setMinimumHeight(57)
        self.details.setOpenLinks(False)
        self.details.setOpenExternalLinks(False)
        self.details.document().setDefaultStyleSheet(theme.PMC_DETAIL_CSS)
        self.details.anchorClicked.connect(self.on_details_link_clicked)
        self.details.setHtml("<h3>Select a quest from the list.</h3>")
        self.details_splitter.addWidget(self.details)
        self.details_splitter.setStretchFactor(0, 1)
        self.details_splitter.setStretchFactor(1, 1)
        details_layout.addWidget(self.details_splitter, 1)

        splitter.addWidget(details_panel)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([325, 650])
        layout.addWidget(splitter, 1)
        return page


    def _create_placeholder_page(
        self,
        title: str,
        description: str
    ) -> QWidget:
        """Create a placeholder for future features."""

        page = QWidget()
        layout = QVBoxLayout(page)

        layout.setContentsMargins(40, 40, 40, 40)

        heading = QLabel(title.upper())
        heading.setStyleSheet("""
            font-size: 28px;
            font-weight: bold;
            color: #bdd393;
        """)
        layout.addWidget(heading)

        text = QLabel(description)
        text.setStyleSheet(
            "font-size: 14px; color: #aab9bd;"
        )
        layout.addWidget(text)

        label = QLabel("COMING SOON")
        label.setStyleSheet(
            "color: #82988a; font-weight: bold;"
        )
        layout.addWidget(label)

        layout.addStretch()

        return page
    

    def open_page(self, page_id: str) -> None:
        """Switch to the selected application page."""

        if self._onboarding_pending and page_id != "onboarding":
            return
        if page_id == "onboarding" and not self._onboarding_pending:
            return
        index = self.page_ids.get(page_id)

        if index is None:
            return

        if page_id == "maps":
            self.maps_tab.show_catalog()
        self.stack.setCurrentIndex(index)

        for key, button in self.nav_buttons.items():
            button.setChecked(key == page_id)

        # Load quests only when the user first opens Quests
        if page_id == "quests" and not self.quests_loaded:
            self.quests_loaded = True
            self.load_tasks()
        elif page_id == "quests":
            self._refresh_quest_rows()

        if page_id == "home":
            self._refresh_home_pmc()
            self.refresh_home_pins()

        # Start item browsing only when Items is opened.
        if page_id == "items":
            self.items_page.ensure_loaded()
            self.items_page._render_details()

        if page_id == "my_pmc":
            self.pmc_page.refresh()
        if page_id == "settings" and self.settings_page.reset_mode.currentData() == "pvp-season":
            self.settings_page.refresh_reset_target()

    def open_pmc_requirement(self, mode, kind, source_id):
        if mode != self.mode.currentData():
            return
        self.open_page("my_pmc")
        if kind == "quest":
            self.pmc_page._open_main_goal_quest(mode, source_id)
        elif kind == "hideout":
            hideout = self.pmc_page.hideout
            self.pmc_page.sections.setCurrentWidget(hideout)
            if source_id in hideout.grid.cards:
                hideout._select_station(source_id)

    def open_item_from_hideout(self, item_id: str, name: str) -> None:
        self.open_item_in_items(item_id, name, self.pmc_page.hideout.mode)

    def open_item_in_items(self, item_id: str, name: str, mode: str) -> None:
        if mode != self.mode.currentData():
            return
        if self.items_page.open_item(item_id, name):
            self.open_page("items")

    def open_quest_from_items(self, quest_id: str, mode: str) -> None:
        """Navigate from an item requirement to its quest."""

        if mode != self.mode.currentData() or not quest_id:
            return

        self.pending_quest_id = str(quest_id)
        self.search.clear()

        self.open_page("quests")
        self._select_pending_quest()

    # ---------- CACHE AND API ----------

    def _show_catalog_download(self, message, *, pending=False):
        for page in (self.pmc_page, self.settings_page):
            page.catalog_download.setEnabled(not pending)
            page.catalog_message.setText(message)

    def _download_pmc_catalogs(self):
        mode = self.mode.currentData()
        if is_seasonal(mode):
            answer = QMessageBox.question(self, "Download PMC Catalogs", "Refresh Seasonal quests and Hideout?",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                          QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                return
            self.load_tasks(force=True)
            self.items_page.hideout_requirements.ensure(mode, self.pmc_page.refresh, force=True)
            self._show_catalog_download("Refreshing Seasonal quests and Hideout. Main Goals use the Seasonal quest catalog.")
            return
        if self.cache.prefer_bundle:
            self._show_catalog_download(
                "An installed offline snapshot is in use. Import updates in Settings."
            )
            return
        if self._catalog_download_pending:
            return
        mode = self.mode.currentData()
        label = self.mode.currentText()
        answer = QMessageBox.question(
            self, "Download PMC Catalogs",
            f"Download quest information, shared supplemental rules and Hideout requirements for {label}? "
            "This uses the internet and does not change recorded progress.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._catalog_download_pending = True
        self._show_catalog_download(f"Downloading catalogs for {label}...", pending=True)
        tasks = self.cache.load_tasks(mode) or []
        self.load_tasks(force=len(tasks) < MIN_QUESTS, require_full_catalog=True)
        self.items_page.hideout_requirements.ensure(mode, self.pmc_page.refresh, force=True)

        def received(data, error, *, allow_mirror=False):
            try:
                if error:
                    raise ValueError(str(error))
                save_requirements(data, self.cache.cache_dir / "pmc_requirements.json")
                message = "Supplemental rules saved. See current quest and Hideout coverage below."
            except (ValueError, TypeError) as failure:
                if allow_mirror:
                    self.api.get_json(SOURCE_MIRROR_URL, received)
                    return
                message = f"Could not update supplemental rules. Existing data was kept. {failure}"
            except OSError as failure:
                message = f"Could not save supplemental rules. Existing data was kept. {failure}"
            self._catalog_download_pending = False
            self._show_catalog_download(message)
            self.pmc_page.refresh()

        self.api.get_json(SOURCE_URL, lambda data, error: received(data, error, allow_mirror=True))

    def _load_active_quests(self, *_):
        self.pending_quest_id = None
        self.quests_loaded = True
        self.load_tasks()

    def load_tasks(self, force: bool = False, *, require_full_catalog=False) -> None:
        """Load quests from cache or download fresh data."""

        mode = self.mode.currentData()
        self._quest_request_generation += 1
        generation = self._quest_request_generation

        self.tasks = []
        self.filtered_tasks = []

        self.quest_list.clear()
        self.quest_result_count.clear()
        self._show_guide_state(None)
        self.objectives_scroll.setVisible(False)
        self.update_quest_actions()
        self.details.setHtml("<h2>Loading quests...</h2>")

        # Try the local cache first
        if not force or (self.cache.prefer_bundle and not is_seasonal(mode)):
            cached_tasks = self.cache.load_tasks(mode)

            if cached_tasks is not None:
                self.set_tasks(cached_tasks)

                source = "installed snapshot" if self.cache.prefer_bundle and not is_seasonal(mode) else "local cache"
                self.status.setText(f"Loaded from {source}: {len(cached_tasks)} quests")
                return

        # Local quests remain browsable while the API request is pending.
        if is_seasonal(mode):
            self.set_tasks([])
            self.pmc_page.set_seasonal_quest_state(mode, GoalState.LOADING)
        self.status.setText("Downloading quest data...")
        self.refresh_home_pins()

        source = SEASONAL_QUEST_BASE if is_seasonal(mode) else BASE_URL
        self.api.get_profile_json(
            mode, f"{source}/{api_mode(mode)}/tasks",
            lambda data, error: self.on_tasks_loaded(
                mode, generation, data, error, require_full_catalog=require_full_catalog,
            ),
        )


    def on_tasks_loaded(
        self, mode: str, generation: int, data, error, *, require_full_catalog=False,
    ) -> None:
        if generation != self._quest_request_generation or mode != self.mode.currentData():
            return

        if error:
            self.show_error(error)
            return

        try:
            base_tasks = extract_tasks(data)
        except ValueError as problem:
            self.show_error(str(problem))
            return

        self.status.setText(
            "Loading English quest names and objectives..."
        )

        source = SEASONAL_QUEST_BASE if is_seasonal(mode) else BASE_URL
        self.api.get_profile_json(
            mode, f"{source}/{api_mode(mode)}/tasks_en",
            lambda translation, failure: self.on_english_loaded(
                mode, generation, base_tasks, translation, failure, require_full_catalog=require_full_catalog,
            ),
        )

    def on_english_loaded(
        self, mode: str, generation: int, base_tasks: list, data, error, *, require_full_catalog=False,
    ) -> None:
        if generation != self._quest_request_generation or mode != self.mode.currentData():
            return

        if error:
            self.show_error(error)
            return

        translations = extract_translations(data)

        if not translations:
            self.show_error(
                "English translations are unavailable."
            )
            return

        tasks = localize(base_tasks, translations)
        if is_seasonal(mode) and not tasks:
            self.show_error("The Seasonal quest catalog is empty.")
            return
        if require_full_catalog:
            ids = [get_quest_id(task.get("id")) for task in tasks]
            if len(set(ids) - {""}) < MIN_QUESTS or len(set(ids) - {""}) != len(tasks):
                self.show_error("The downloaded quest catalog is incomplete or contains duplicate IDs.")
                return
        tasks.sort(
            key=lambda task: name_of(task.get("name")).casefold()
        )


        tasks_cached = False
        try:
            self.cache.save_tasks(mode, tasks)

        except OSError as problem:
            self.status.setText(
                f"Loaded, but cache failed: {problem}"
            )

        else:
            tasks_cached = True
            self.status.setText(
                f"Downloaded {len(tasks)} quests"
            )

        self.set_tasks(tasks)
        if is_seasonal(mode):
            self.pmc_page.set_seasonal_quest_state(mode, None, None if tasks_cached else tasks)
        else:
            self.pmc_page.refresh()


    def show_error(self, message: str) -> None:
        cached = self.cache.load_tasks(self.mode.currentData())
        if cached:
            self.set_tasks(cached)
            self.status.setText(f"Quest update failed. Showing the existing catalog. {message}")
            return
        mode = self.mode.currentData()
        if is_seasonal(mode):
            self.pmc_page.set_seasonal_quest_state(mode, GoalState.LOAD_ERROR)
        self.status.setText("Could not download quests")
        if is_seasonal(mode):
            self.set_tasks([])
            if self.tasks:
                self.status.setText(f"API catalog unavailable. Showing local Seasonal quests. {message}")
                return
        self.details.setHtml(
            f"<h2>Connection error</h2><p>{esc(message)}</p>"
            "<p>Check your connection and click Refresh.</p>"
        )

    # ---------- QUEST SEARCH ----------

    def set_tasks(self, tasks: list[dict]) -> None:

        self.tasks = tasks = with_seasonal_questline(self.mode.currentData(), tasks)

        self.quest_by_id = {
            get_quest_id(task.get("id")): task
            for task in tasks
            if get_quest_id(task.get("id"))
        }

        self.dependents_by_id = build_reverse_requirements(tasks)


        self.filter_tasks()
        self._select_pending_quest()
        self.refresh_home_pins()

    def filter_tasks(self) -> None:
        query = self.search.text().strip().casefold()

        self.filtered_tasks = [
            task for task in self.tasks
            if query in name_of(task.get("name")).casefold()
        ]

        self.quest_list.blockSignals(True)
        self.quest_list.clear()

        for task in self.filtered_tasks:
            self.quest_list.addItem(QListWidgetItem(name_of(task.get("name"))))
        self._refresh_quest_rows()

        self.quest_list.blockSignals(False)
        local_count = sum(bool(task.get("seasonalQuestline")) for task in self.tasks)
        if local_count:
            self.quest_result_count.setText(
                f"{len(self.filtered_tasks)} matches · {len(self.tasks) - local_count} API + {local_count} local"
            )
        else:
            self.quest_result_count.setText(f"{len(self.filtered_tasks)} of {len(self.tasks)} quests")

        if self.filtered_tasks:
            selected = self._quest_selection_by_mode.get(self.mode.currentData())
            row = next((index for index, task in enumerate(self.filtered_tasks)
                        if str(task.get("id")) == selected), 0)
            self.quest_list.setCurrentRow(row)
        else:
            self._show_guide_state(None)
            self.details.setHtml("<p>No quests found.</p>")
            self.update_quest_actions()
            self.objectives_scroll.setVisible(False)
    
    # ---------- QUEST DETAILS ----------
    
    
    def _set_quest_row(self, item, task, status, pinned, recorded):
        trader = get_trader_name(task.get("trader"))
        summary = self.get_quest_progress_summary(task, self.mode.currentData(), recorded=recorded)
        status_label = STATUS_LABELS[status]
        item.setData(QUEST_ROW_DETAILS, (trader, status_label, summary, pinned))
        text = f"{item.text()}\n{trader} | {status_label}\n{summary}"
        if pinned:
            text += "\nPinned"
        item.setToolTip(text)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, text)

    def _refresh_quest_rows(self):
        if not self.filtered_tasks:
            return
        mode = self.mode.currentData()
        statuses = self.progress.get_quest_statuses(mode)
        pins = set(self.progress.get_pinned_quests(mode))
        recorded = self.progress.get_all_quest_objective_progress(mode)
        for row, task in enumerate(self.filtered_tasks):
            quest_id = str(task.get("id") or "")
            self._set_quest_row(self.quest_list.item(row), task, statuses.get(quest_id, NOT_STARTED),
                                quest_id in pins, recorded.get(quest_id, {}))

    def _refresh_selected_quest_row(self):
        item = self.quest_list.currentItem()
        task = self.get_selected_quest()
        if item is None or not task or not task.get("id"):
            return
        mode = self.mode.currentData()
        quest_id = str(task["id"])
        state = self.progress.get_state(mode, quest_id)
        recorded = self.progress.get_quest_objective_progress(mode, quest_id)
        self._set_quest_row(item, task, state["status"], state["pinned"], recorded)

    def get_selected_quest(self) -> dict | None:
        """Return the currently selected quest."""
    
        row = self.quest_list.currentRow()
    
        if 0 <= row < len(self.filtered_tasks):
            return self.filtered_tasks[row]
    
        return None
    
    
    def update_quest_actions(self) -> None:
        """Load saved progress for the selected quest."""
    
        quest = self.get_selected_quest()
        quest_id = str(quest.get("id") or "") if quest else ""
    
        valid = bool(quest_id)
    
        self.pin_button.setEnabled(valid)
        self.completed_button.setEnabled(valid)
    
        if valid:
            mode = self.mode.currentData()
            state = self.progress.get_state(mode, quest_id)
        else:
            state = {"pinned": False, "completed": False}
    
        self.quest_heading.setText(name_of(quest.get("name")) if quest else "Quest details")
        self.quest_trader.setText(get_trader_name(quest.get("trader")) if quest else "")
        self.quest_trader.setVisible(quest is not None)
        self.quest_recorded_status.setText(
            f"Recorded Status | {STATUS_LABELS[state['status']]}" if valid else ""
        )

        # Block signals while updating the interface
        for button, checked in (
            (self.pin_button, state["pinned"]),
            (self.completed_button, state["completed"]),
        ):
            previous = button.blockSignals(True)
            button.setChecked(checked)
            button.blockSignals(previous)
    
        self.pin_button.setText(
            "Unpin Quest" if state["pinned"] else "Pin Quest"
        )
    
        self.completed_button.setText(
            "Mark Incomplete"
            if state["completed"]
            else "Mark Completed"
        )
    
    
    def on_pin_toggled(self, checked: bool) -> None:
        """Save the pinned state of a quest."""
    
        quest = self.get_selected_quest()
    
        if not quest or not quest.get("id"):
            return
    
        mode = self.mode.currentData()
        quest_id = str(quest["id"])
    
        self._set_quest_pin(mode, quest_id, checked)

    def _set_quest_pin(self, mode: str, quest_id: str, pinned: bool) -> None:
        self.progress.set_pinned(mode, quest_id, pinned)
        self._refresh_pin_views()
        self.status.setText("Quest pinned" if pinned else "Quest unpinned")

    def _refresh_pin_views(self) -> None:
        self.pmc_page.refresh_task_pin()
        self._refresh_quest_rows()
        self.update_quest_actions()
        self.refresh_home_pins()

    def _hideout_item_names(self, item_ids: set[str]) -> dict[str, str]:
        """Reuse item identities already loaded by Quests and Items."""
        names = {item_id: self.item_catalog.names[item_id] for item_id in item_ids
                 if item_id in self.item_catalog.names}
        missing = item_ids - names.keys()
        index = self.items_page.browser.index
        if missing and index is not None:
            names.update({row["id"]: row["name"] for row in index.items if row["id"] in missing})
        return names

    def _needed_item_names(self) -> dict[str, str]:
        """Take names from the existing item lookup and compact Items index."""
        index = self.items_page.browser.index
        names = {row["id"]: row["name"] for row in index.items} if index is not None else {}
        names.update(self.item_catalog.names)
        return names

    def _needed_item_short_names(self) -> dict[str, str]:
        index = self.items_page.browser.index
        return {row["id"]: row["shortName"] for row in index.items} if index is not None else {}

    def _save_objective_progress(self, mode, quest_id, objective_id, value):
        self.progress.set_objective_progress(mode, quest_id, objective_id, value)
        self.pmc_page.invalidate_needed_items(mode)
        self._refresh_selected_quest_row()
        task = self.quest_by_id.get(quest_id, {})
        if task.get("seasonalQuestline"):
            self.pmc_page.refresh()
            self.refresh_home_pins()

    def _companion_objectives_changed(self, mode):
        self.pmc_page.invalidate_needed_items(mode)
        if is_seasonal(mode):
            self._refresh_progress_views()

    def _clear_item_cache(self, thumbnails):
        result = clear_downloaded_image_cache(self.cache.cache_dir)
        thumbnails.invalidate()
        return result

    def _reload_transferred_progress(self):
        self.pmc_page.reload_progress_profile()
        task = self.get_selected_quest()
        if task is not None:
            self.render_objectives(task)
        self._refresh_progress_views()

    def _refresh_progress_views(self) -> None:
        self._refresh_quest_rows()
        self.pmc_page.refresh()
        self._refresh_home_pmc()
        self.refresh_home_pins()
        self.update_quest_actions()
        task = self.get_selected_quest()
        if task and task.get("seasonalQuestline"):
            self.refresh_selected_reward_details()
            self.render_objectives(task)

    def on_completed_toggled(self, checked: bool) -> None:
        """Save the completion state of a quest."""
    
        quest = self.get_selected_quest()
    
        if not quest or not quest.get("id"):
            return
    
        mode = self.mode.currentData()
        quest_id = str(quest["id"])
    
        self._set_quest_completion(mode, quest_id, checked)

    def _set_quest_completion(self, mode: str, quest_id: str, completed: bool) -> None:
        self.progress.set_completed(mode, quest_id, completed)
        self._refresh_progress_views()
        self.status.setText("Quest completed" if completed else "Quest marked incomplete")

    def render_dependencies_html(self, task: dict) -> str:
        """Render quest prerequisites and related future quests."""

        parts = ["<hr><h3>Quest Dependencies</h3>"]

        # Minimum player level
        level = task.get("minPlayerLevel")

        if isinstance(level, (int, float)) and level > 1:
            parts.append(
                f"<p><b>Minimum PMC Level:</b> {int(level)}</p>"
            )

        # Prerequisite quests
        requirements = get_task_requirements(task)

        parts.append("<h4>Required Quests</h4>")

        if requirements:
            parts.append("<ul>")

            alternatives = set(task.get("seasonalAlternatives", ()))
            for quest_id, statuses in requirements:
                required_task = self.quest_by_id.get(quest_id)

                if required_task:
                    name = esc(name_of(required_task.get("name")))
                    label = (
                        f'<a href="quest://{esc(quest_id)}">'
                        f"{name}</a>"
                    )
                else:
                    label = "Quest unavailable in this mode"

                condition = (
                    " or ".join(statuses)
                    if statuses else "unspecified"
                )

                parts.append(
                    f"<li>{'One of the alternatives: ' if quest_id in alternatives else ''}{label} — Required state: "
                    f"{esc(condition)}</li>"
                )

            parts.append("</ul>")
        else:
            parts.append("<p>No direct quest prerequisites listed.</p>")

        # Other requirements may include trader loyalty,
        # faction, special conditions or delays.
        if task.get("traderRequirements") or task.get("otherRequirements"):
            parts.append(
                "<p><i>Additional unlock conditions exist. "
                "Detailed conditions will be added in a "
                "future update.</i></p>"
            )

        # Quests that depend on this one
        current_id = get_quest_id(task.get("id"))
        dependents = self.dependents_by_id.get(current_id, [])

        parts.append("<h4>Dependent Quests</h4>")

        if dependents:
            parts.append("<ul>")

            dependents = sorted(
                dependents,
                key=lambda entry: name_of(
                    entry[0].get("name")
                ).casefold()
            )

            for next_task, statuses in dependents:
                next_id = get_quest_id(next_task.get("id"))
                name = esc(name_of(next_task.get("name")))

                condition = (
                    " or ".join(statuses)
                    if statuses else "unspecified"
                )

                parts.append(
                    f'<li><a href="quest://{esc(next_id)}">'
                    f"{name}</a> — Requires: "
                    f"{esc(condition)}</li>"
                )

            parts.append("</ul>")
        else:
            parts.append("<p>No dependent quests listed.</p>")

        parts.append(
            ("<p><i>Relationships from the curated Seasonal questline.</i></p>"
             if task.get("seasonalQuestline") else
             "<p><i>These are direct relationships from the API, "
            "not a guarantee that a quest is currently unlocked."
            "</i></p>")
        )

        return "".join(parts)


    
    def render_objectives(self, task: dict) -> None:
        """Render interactive controls for quest objectives."""
    
        mode = self.mode.currentData()
        quest_id = str(task.get("id") or "")
    
        objectives = task.get("objectives") or []
    
        if isinstance(objectives, dict):
            objectives = list(objectives.values())
    
        if not isinstance(objectives, list):
            objectives = []
    
        # Create a new container for the selected quest
        container = QWidget()
        layout = QVBoxLayout(container)
    
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)
    
        title = self._theme_label("Objectives", "sectionTitle")
        layout.addWidget(title)
    
        visible_count = 0
    
        for objective in objectives:
            if not isinstance(objective, dict):
                continue
            
            description = objective.get("description")
    
            if not description:
                continue
            
            visible_count += 1
    
            objective_id = str(objective.get("id") or "")
            can_track = bool(quest_id and objective_id)
    
            # Determine the required quantity
            raw_count = objective.get("count")
    
            if (
                isinstance(raw_count, (int, float))
                and not isinstance(raw_count, bool)
                and raw_count > 1
            ):
                required = int(raw_count)
            else:
                required = 1
    
            # Read previously saved progress
            saved = 0
    
            if can_track:
                saved = self.progress.get_objective_progress(
                    mode, quest_id, objective_id
                )
    
            if required > 1:
                # Numeric objectives
                label = QLabel(str(description))
                label.setWordWrap(True)
    
                label.setTextFormat(Qt.TextFormat.PlainText)
                row = QHBoxLayout()
                row.addWidget(label, 1)
                counter = ScrollSafeSpinBox()
                counter.setAccessibleName(str(description))
                counter.setRange(0, required)
                counter.setValue(min(saved, required))
                counter.setSuffix(f" / {required}")
    
                counter.setButtonSymbols(
                    QAbstractSpinBox.ButtonSymbols.PlusMinus
                )
    
                counter.setFixedWidth(125)
                counter.setEnabled(can_track)
    
                if can_track:
                    counter.valueChanged.connect(
                        lambda value, m=mode, q=quest_id,
                        o=objective_id:
                        self._save_objective_progress(
                            m, q, o, value
                        )
                    )
    
                row.addWidget(counter)
                layout.addLayout(row)
    
            else:
                # Objectives without a numeric quantity
                row = QHBoxLayout()
    
                checkbox = QCheckBox()
                checkbox.setAccessibleName(str(description))
                checkbox.setChecked(saved >= 1)
                checkbox.setEnabled(can_track)
    
                label = QLabel(str(description))
                label.setTextFormat(Qt.TextFormat.PlainText)
                label.setWordWrap(True)

                if can_track:
                    checkbox.toggled.connect(
                        lambda checked, m=mode, q=quest_id,
                        o=objective_id:
                        self._save_objective_progress(
                            m, q, o, int(checked)
                        )
                    )
    
                row.addWidget(checkbox)
                row.addWidget(label, 1)
    
                layout.addLayout(row)
    
            if not can_track:
                warning = QLabel(
                    "Tracking unavailable: missing objective ID."
                )
                warning.setProperty("role", "warning")
                warning.setWordWrap(True)
                layout.addWidget(warning)
    
        if visible_count == 0:
            layout.addWidget(
                QLabel("No objectives available.")
            )
    
        layout.addStretch()
    
        # Replaces the previous quest's tracker widget
        self.objectives_scroll.setWidget(container)
        self.objectives_scroll.setVisible(True)
        # Set the initial panel proportions only once
        if not getattr(self, "_tracker_size_initialized", False):
            self.details_splitter.setSizes([250, 300])
            self._tracker_size_initialized = True
    

    def on_details_link_clicked(self, url) -> None:
        """Handle internal quest links and external wiki links."""

        if url.scheme() == "quest":
            quest_id = url.host()

            if quest_id in self.quest_by_id:
                self.open_pinned_quest(quest_id)

        elif url.scheme() in ("https", "http"):
            QDesktopServices.openUrl(url)

    
    def show_task(self, row: int) -> None:
        """Display a quest and its interactive objectives."""

        if not 0 <= row < len(self.filtered_tasks):
            self._show_guide_state(None)
            return

        task = self.filtered_tasks[row]
        self._quest_selection_by_mode[self.mode.currentData()] = str(task.get("id"))
        self._show_guide_state(self.guide_catalog.lookup(task))

        # Update text, objectives and saved quest state
        self.refresh_selected_reward_details()
        self.render_objectives(task)
        self.update_quest_actions()

        # Resolve only the reward item names needed by this quest
        item_ids = get_reward_item_ids(task)

        self.item_catalog.ensure_names(
            item_ids,
            self.refresh_selected_reward_details,
        )

    def refresh_selected_reward_details(self) -> None:
        """Refresh text without recreating objective controls."""

        task = self.get_selected_quest()

        if task is None:
            return

        name = esc(name_of(task.get("name")))
        trader = esc(get_trader_name(task.get("trader")))

        parts = [
            f"<h3>{name} <span style='font-weight:normal'>\u00b7 {trader}</span></h3>",
        ]
        description = task.get("description")
        if isinstance(description, str) and description.strip():
            parts.append(f"<p>{esc(description)}</p>")
        if task.get("seasonalQuestline"):
            route = self.pmc_page.seasonal_route_summary(task)
            if route:
                parts.append(f"<p>{esc(route)}</p>")

        if not task.get("seasonalQuestline"):
            parts.append(render_reward_html(task, self.item_catalog.names))

        parts.append(
            self.render_dependencies_html(task)
        )

        link = task.get("wikiLink")

        if (
            isinstance(link, str)
            and urlparse(link).scheme in ("https", "http")
        ):
            parts.append(
                f'<p><a href="{esc(link)}">'
                "Open original wiki guide</a></p>"
            )

        self.details.setHtml("".join(parts))

    def _refresh_guide_references(self):
        task = self.get_selected_quest()
        self._show_guide_state(self.guide_catalog.lookup(task) if task else None)
        self.refresh_home_pins()

    def _show_guide_state(self, guide):
        self.guide_button.setEnabled(bool(guide and guide.images))
        message = guide.message if guide else ""
        if guide and guide.images:
            count = len(guide.images)
            message = message or f"{count} guide {'image' if count == 1 else 'images'}"
        self.guide_status.setText(message)
        self.guide_status.setVisible(bool(message))

    def open_location_guide(self) -> None:
        """Open the visual guide for the selected quest."""

        task = self.get_selected_quest()

        if task is None:
            return

        guide = self.guide_catalog.lookup(task)
        self._show_guide_state(guide)
        if not guide.images:
            return

        dialog = GuideDialog(
            name_of(task.get("name")),
            guide.images,
            self.guide_images,
            self,
            desktop=True,
        )

        dialog.exec()
        dialog.deleteLater()
