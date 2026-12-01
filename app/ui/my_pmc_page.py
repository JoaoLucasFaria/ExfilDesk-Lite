"""My PMC v0.4.4: verified story gates + initial task dialogue fixes.

Side tasks are predicted automatically from known requirements. Player overrides
are display-only and stored per mode. Story's Tour milestone tracker is kept
separate from side tasks; existing completion data is never rewritten.
"""
from __future__ import annotations

from dataclasses import replace
import html
import json
import re
import sqlite3

from PySide6.QtGui import QColor
from PySide6.QtCore import Qt, QSettings, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QSplitter, QStyle, QTableWidget,
    QTableWidgetItem, QTabBar, QTabWidget, QTextBrowser, QToolButton, QVBoxLayout, QWidget,
)

from app.models.game_modes import is_seasonal, mode_name
from app.models.pmc_availability import evaluate_quests, evaluate_seasonal_questline, QuestEvaluation
from app.models.pmc_main_goals import (
    GoalState, MainGoalsEvaluator, main_goal_hand_in_quests,
    main_goals_catalog_available, seasonal_goal_notice,
)
from app.models.pmc_needed_items import NeededItemsProfile
from app.models.pmc_progression import (
    estimated_unlock_depth, immediate_prerequisites,
)
from app.models.pmc_trader_levels import LOYALTY_TRADERS
from app.models.pmc_impacts import build_quest_impacts
from app.models.pmc_map_progress import map_travel_hint
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.pmc_special_rules import read_prerequisite_groups, resolve_variant_requirements
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED, STATUS_LABELS, status_matches
from app.models.pmc_visibility import TOUR_STAGES, lane_for
from app.models.seasonal_questline import seasonal_questline, with_seasonal_questline
from app.models.story_catalog import (
    CHAPTERS, KORD_BREACH, read_story_progress, seasonal_tour_next, story_chapters,
)
from app.ui.seasonal_quest_tracker import SeasonalQuestTracker
from app.ui.story_checklist import StoryChecklist
from app.ui.table_header_sorting import bind_sort_header
from app.ui import desktop_theme as theme
from app.models.quest import name_of
from app.ui.my_pmc_hideout_page import MyPMCHideoutPage
from app.ui.my_pmc_main_goals_page import RULES_UNAVAILABLE, MainGoalsOverview, MyPMCMainGoalsPage
from app.ui.my_pmc_needed_items_page import MyPMCNeededItemsPage
from app.ui.pmc_needed_items_overview import NeededItemsOverview
from app.ui.pmc_quest_preview import quest_preview_html
from app.services.pmc_item_usage_index import NeededItemsInputs, PmcItemUsageIndex
from app.services.pmc_profile_settings import PMCProfileSettings
from app.services.pmc_enriched import load_requirements, parse_requirements
from app.services.traders import get_trader_name
from app.ui.scroll_safe_controls import ScrollSafeComboBox, ScrollSafeSpinBox

STATE_ORDER = (
    ("potentially_available", "Available"),
    ("upcoming", "Upcoming"),
    ("needs_review", "Verify"),
    ("completed", "Completed"),
    ("faction_locked", "Other faction"),
)
PREDICTION_LABELS = {
    "potentially_available": "Likely available", "upcoming": "Blocked",
    "needs_review": "Verify", "faction_locked": "Other faction",
}
TAB_NAMES = ("Available", "Upcoming", "Completed", "Failed")
ASCENDING = Qt.SortOrder.AscendingOrder
DESCENDING = Qt.SortOrder.DescendingOrder
TASK_HEADER_SORTS = (
    (("name_asc", ASCENDING), ("name_desc", DESCENDING)),
    (("status_asc", ASCENDING), ("status_desc", DESCENDING)),
    (("requirements_asc", ASCENDING), ("requirements_desc", DESCENDING)),
)
TASK_STATUS_ORDER = {
    label: rank for rank, label in enumerate(
        ("Likely", "Active", "Manual", "Verify", "Blocked", "Faction", "Completed", "Failed")
    )
}
TASK_PREDICTION_LABELS = {
    "potentially_available": "Likely", "needs_review": "Verify",
    "upcoming": "Blocked", "faction_locked": "Faction",
}


class MyPMCPage(QWidget):
    """PMC progress workspace sharing the global game mode."""

    usage_inputs_changed = Signal(str)

    def __init__(self, progress, cache, global_mode_combo, on_progress_changed=None, *,
                 settings: QSettings, hideout_catalog=None, hideout_item_names=None,
                 needed_item_names=None, item_thumbnails=None, needed_short_names=None,
                 initialize_profile=True, download_catalogs=None, on_pin_changed=None, progress_transfer=None,
                 open_data_settings=None):
        super().__init__()
        self.progress = progress
        self.cache = cache
        self.global_mode_combo = global_mode_combo
        self.on_progress_changed = on_progress_changed
        self.on_pin_changed = on_pin_changed
        self.download_catalogs = download_catalogs
        self.settings = settings
        self._profile_settings = PMCProfileSettings(progress, settings)
        self.progress.story_profile = self._profile_settings
        self.hideout = MyPMCHideoutPage(
            progress, hideout_catalog, hideout_item_names or (lambda ids: {}),
            quest_name=self._display_name, progress_transfer=progress_transfer, item_thumbnails=item_thumbnails,
        )
        self._needed_tasks = []
        self._needed_enriched = {}
        self.item_usage = PmcItemUsageIndex(self)
        if hasattr(hideout_catalog, "stations_changed"):
            hideout_catalog.stations_changed.connect(self.usage_inputs_changed)
        self._needed_item_names = needed_item_names or dict
        self._preview_item_names = hideout_item_names or (lambda ids: {})
        self.needed_items = MyPMCNeededItemsPage(
            progress, self._build_needed_report, hideout_catalog, item_thumbnails, needed_short_names,
        )
        self.hideout.levels_changed.connect(self.invalidate_needed_items)
        self.needed_items.counts_changed.connect(self._goal_inventory_changed)
        self._main_goals_catalog = None
        self._main_goals_evaluator = None
        self._main_goals_inputs = None
        self._main_goal_results = {}
        self._main_goal_items = frozenset()
        self._seasonal_quests = (None, None, None)
        self._has_goal_rules = main_goals_catalog_available()
        self.main_goals = MyPMCMainGoalsPage(
            self._track_main_goal, self._observe_main_goal, self._open_main_goal_quest,
            thumbnails=item_thumbnails, item_names=self._preview_item_names,
        )
        self.main_goals_tab = self.main_goals
        if not self._has_goal_rules:
            self.main_goals_tab = QStackedWidget()
            self.main_goals_tab.addWidget(self.main_goals)
            legacy = QWidget()
            column = QVBoxLayout(legacy)
            message = QLabel(RULES_UNAVAILABLE)
            message.setWordWrap(True)
            message.setProperty("role", "warning")
            column.addWidget(message)
            if open_data_settings is not None:
                settings_button = QPushButton("Open My PMC Data Settings")
                settings_button.clicked.connect(open_data_settings)
                column.addWidget(settings_button)
            column.addStretch()
            self.main_goals_tab.addWidget(legacy)
        self.tasks_by_id = {}
        self._quest_statuses = {}
        self._completed_ids = set()
        self._visible_ids = set()  # explicit manual Available overrides (legacy-compatible)
        self._hidden_ids = set()   # explicit manual Unavailable overrides
        self.impacts = {}
        self.enriched_by_id = {}
        self.evaluations = {}
        self._selected_quest_id = None
        self._rows_by_state = {state: [] for state, _ in STATE_ORDER}
        self._tables = {}
        self.trader_combos = {}
        self.count_labels = {}
        self._build_ui()
        self.global_mode_combo.currentIndexChanged.connect(self._global_mode_changed)
        if initialize_profile:
            self._global_mode_changed()

    @staticmethod
    def _muted(text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setProperty("role", "muted")
        return label

    @staticmethod
    def _panel(title):
        panel = QFrame()
        panel.setProperty("role", "card")
        column = QVBoxLayout(panel)
        column.setContentsMargins(12, 9, 12, 9)
        column.setSpacing(9)
        label = QLabel(title)
        label.setProperty("role", "sectionTitle")
        column.addWidget(label)
        return panel, column

    @staticmethod
    def _scroll_widget(widget):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(widget)
        return scroll

    def _build_ui(self):
        self.setObjectName("MyPMCPage")
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(9)
        heading, heading_body = self._panel("My PMC")
        self.profile_badge = self._muted("")
        self.profile_badge.setTextFormat(Qt.TextFormat.PlainText)
        self.profile_badge.setProperty("role", "dashboardDetail")
        identity_row = QHBoxLayout()
        identity_row.addWidget(self.profile_badge, 1)
        heading_body.addLayout(identity_row)
        root.addWidget(heading)

        if self.download_catalogs is not None:
            self.catalog_download = QPushButton("Download PMC Catalogs")
            self.catalog_download.clicked.connect(self.download_catalogs)
            identity_row.addWidget(self.catalog_download)
            self.catalog_message = self._muted("")
            self.catalog_message.setTextFormat(Qt.TextFormat.PlainText)
            identity_row.insertWidget(1, self.catalog_message, 1)

        self.sections = QTabWidget()
        self.sections.setProperty("role", "pmcTabs")
        self.overview = self._build_overview()
        self.sections.addTab(self.overview, "Overview")
        self.sections.addTab(self._build_tasks(), "Tasks")
        self.sections.addTab(self._build_story(), "Story Quests")
        self.sections.addTab(self.hideout, "Hideout")
        self.sections.addTab(self.needed_items, "Needed Items")
        self.sections.addTab(self.main_goals_tab, "Main Goals")
        root.addWidget(self.sections, 1)
        self.sections.currentChanged.connect(self._refresh_hideout)
        self.sections.currentChanged.connect(self._refresh_main_goals)

        self.faction_combo.currentIndexChanged.connect(self._profile_changed)
        self.level_spin.valueChanged.connect(self._profile_changed)
        self.name_edit.textChanged.connect(self._name_changed)
        self.tour_combo.currentIndexChanged.connect(self._tour_changed)
        self.story_chapter_combo.currentIndexChanged.connect(self._story_chapter_changed)
        self.boreas_c1_checkbox.toggled.connect(self._boreas_checkpoint_changed)
        for combo in self.trader_combos.values():
            combo.currentIndexChanged.connect(self._profile_changed)

    def _refresh_profile_badge(self, *_):
        name, faction, level = self.profile_identity()
        identity = [mode_name(self._mode()), faction, f"Level {level}"]
        self.profile_badge.setText(" \u00b7 ".join([name, *identity] if name else identity))

    def _build_overview(self):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(7, 12, 7, 16)
        layout.setSpacing(14)

        profile, body = self._panel("PMC PROFILE")
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.active_mode_label = QLabel(mode_name(self._mode()))
        self.name_edit = QLineEdit()
        self.name_edit.setMaxLength(48)
        self.name_edit.setPlaceholderText("Optional PMC name")
        self.faction_combo = ScrollSafeComboBox()
        self.faction_combo.addItems(["USEC", "BEAR"])
        self.level_spin = ScrollSafeSpinBox()
        self.level_spin.setRange(1, 79)
        self.faction_combo.currentTextChanged.connect(self._refresh_profile_badge)
        self.level_spin.valueChanged.connect(self._refresh_profile_badge)
        self.name_edit.textChanged.connect(self._refresh_profile_badge)
        self._refresh_profile_badge()

        for row, label1, control1, label2, control2 in (
            (0, "GAME MODE", self.active_mode_label, "PMC NAME", self.name_edit),
            (1, "FACTION", self.faction_combo, "PMC LEVEL", self.level_spin),
        ):
            grid.addWidget(QLabel(label1), row, 0)
            grid.addWidget(control1, row, 1)
            grid.addWidget(QLabel(label2), row, 2)
            grid.addWidget(control2, row, 3)
        body.addLayout(grid)
        self.profile_setup_hint = self._muted("Set your faction and level for this profile.")
        body.addWidget(self.profile_setup_hint)
        layout.addWidget(profile)

        traders, trader_body = self._panel("TRADER LOYALTY LEVELS")
        trader_body.addWidget(self._muted(
            "Unknown trader = access not configured. LL0 = trader locked. "
            "LL1-LL4 = unlocked at the selected loyalty level. "
            "Only traders you have actually unlocked should be LL1+."
        ))
        trader_grid = QGridLayout()
        trader_grid.setHorizontalSpacing(10)
        trader_grid.setVerticalSpacing(9)
        for index, trader in enumerate(LOYALTY_TRADERS):
            wrapper = QWidget()
            box = QHBoxLayout(wrapper)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(5)
            label = QLabel(trader)
            control = ScrollSafeComboBox()
            control.addItem("Unknown trader", -1)
            control.addItem("LL0 - Locked", 0)
            for level in range(1, 5):
                control.addItem(f"LL{level}", level)
            self.trader_combos[trader] = control
            box.addWidget(label)
            box.addWidget(control, 1)
            trader_grid.addWidget(wrapper, index // 2, index % 2)
        trader_body.addLayout(trader_grid)
        trader_body.addWidget(self._muted(
            "Only standard LL traders appear here. Untracked trader conditions remain flagged in Tasks."
        ))


        progress_panel, progress_body = self._panel("PROGRESSION OVERVIEW")
        counts = QHBoxLayout()
        for state, caption in STATE_ORDER:
            frame = QFrame()
            frame.setProperty("role", "metricCard")
            cell = QVBoxLayout(frame)
            cell.setContentsMargins(5, 8, 5, 8)
            number = QLabel("0")
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setProperty("role", "metricValue")
            heading = QLabel(caption)
            heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            heading.setWordWrap(True)
            heading.setProperty("role", "muted")
            cell.addWidget(number)
            cell.addWidget(heading)
            counts.addWidget(frame, 1)
            self.count_labels[state] = number
        progress_body.addLayout(counts)
        self.status = self._muted("Checking locally cached quest requirements...")
        self.status.setProperty("role", "pmcContext")
        progress_body.addWidget(self.status)
        layout.insertWidget(0, progress_panel)

        next_panel, next_body = self._panel("WHAT TO DO NEXT")
        self.next_steps_label = self._muted("Quest candidates will appear after the profile loads.")
        self.next_steps_label.setProperty("role", "pmcLead")
        next_body.addWidget(self.next_steps_label)
        self.next_seasonal_quest = self._muted("")
        self.next_seasonal_quest.setProperty("role", "pmcLead")
        self.next_seasonal_quest.hide()
        next_body.addWidget(self.next_seasonal_quest)
        self.next_context = self._muted("")
        self.next_context.setProperty("role", "pmcContext")
        self.next_context.hide()
        next_body.addWidget(self.next_context)
        verification = self._muted(
            "Known eligibility is calculated automatically. Manual availability corrections "
            "are optional; uncertain requirements stay in Upcoming."
        )
        verification.setProperty("role", "warning")
        next_body.addWidget(verification)
        go_tasks = QPushButton("Open Tasks")
        go_tasks.clicked.connect(lambda: self.sections.setCurrentIndex(1))
        next_body.addWidget(go_tasks, 0, Qt.AlignmentFlag.AlignLeft)
        layout.insertWidget(1, next_panel)

        goals_panel, goals_body = self._panel("MAIN GOALS")
        self.goals_overview = MainGoalsOverview(self._open_main_goal, self._open_main_goal_quest)
        goals_body.addWidget(self.goals_overview)
        layout.addWidget(goals_panel)

        priority_panel, priority_body = self._panel("NEEDED ITEMS")
        self.needed_overview = NeededItemsOverview(
            self.needed_items, self._open_needed_item, self._open_needed_priorities,
        )
        self.needed_items.overview = self.needed_overview
        priority_body.addWidget(self.needed_overview, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(priority_panel)
        layout.addWidget(traders)
        layout.addStretch()
        return self._scroll_widget(container)

    def _build_tasks(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(6, 12, 6, 8)
        layout.setSpacing(9)
        layout.addWidget(self._muted(
            "Available includes active quests and predictions based on known requirements. "
            "Upcoming includes blocked or uncertain quests."
        ))
        self.task_status = self._muted("")
        layout.addWidget(self.task_status)
        search_row = QGridLayout()
        search_row.setColumnStretch(0, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a quest...")
        self.search.textChanged.connect(self._render_rows)
        search_row.addWidget(self.search, 0, 0, 1, 2)
        self.sort_combo = ScrollSafeComboBox()
        self.sort_combo.setAccessibleName("Sort tasks")
        self.sort_combo.addItem("Default (A–Z)", "alphabetical")
        self.sort_combo.addItem("Closest unlock", "unlock")
        self.sort_combo.addItem("Minimum level", "level")
        self.sort_combo.addItem("Trader", "trader")
        for label, mode in (
            ("Quest A–Z", "name_asc"), ("Quest Z–A", "name_desc"),
            ("Status ↑", "status_asc"), ("Status ↓", "status_desc"),
            ("Trader / notes ↑", "requirements_asc"), ("Trader / notes ↓", "requirements_desc"),
        ):
            self.sort_combo.addItem(label, mode)
        self.sort_combo.currentIndexChanged.connect(self._render_rows)
        search_row.addWidget(self.sort_combo, 0, 2)
        self.trader_filter = ScrollSafeComboBox()
        self.trader_filter.addItem("All traders", "")
        for trader in LOYALTY_TRADERS:
            self.trader_filter.addItem(trader, trader)
        self.trader_filter.addItem("Special / other", "__other__")
        self.trader_filter.currentIndexChanged.connect(self._render_rows)
        search_row.addWidget(self.trader_filter, 1, 0)
        self.show_other_faction = QCheckBox("Show other faction")
        self.show_other_faction.toggled.connect(self._render_rows)
        search_row.addWidget(self.show_other_faction, 1, 1, 1, 2)
        layout.addLayout(search_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.task_splitter = splitter
        self.tabs = QTabWidget()
        self.tabs.setProperty("role", "pmcTabs")
        for title in TAB_NAMES:
            table = QTableWidget(0, 3)
            table.setHorizontalHeaderLabels(["Quest", "Status", "Known requirements / notes"])
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.verticalHeader().hide()
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
            table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
            bind_sort_header(table, self.sort_combo, TASK_HEADER_SORTS)
            table.setColumnWidth(1, 86)
            table.verticalHeader().setDefaultSectionSize(42)
            table.setProperty("role", "pmcList")
            table.setAlternatingRowColors(True)
            table.itemSelectionChanged.connect(
                lambda table=table: self._selection_changed(table)
            )
            self._tables[title] = table
            self.tabs.addTab(table, title)
        self.tabs.currentChanged.connect(self._category_changed)
        task_list = QWidget()
        list_layout = QVBoxLayout(task_list)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.addWidget(self.tabs, 1)
        self.task_tracking_toggle = QToolButton()
        self.task_tracking_toggle.setText("Task Tracking")
        self.task_tracking_toggle.setCheckable(True)
        self.task_tracking_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.task_tracking_toggle.setArrowType(Qt.ArrowType.RightArrow)
        list_layout.addWidget(self.task_tracking_toggle, 0, Qt.AlignmentFlag.AlignLeft)
        self.task_tracking_controls = QWidget()
        tracking_layout = QVBoxLayout(self.task_tracking_controls)
        tracking_layout.setContentsMargins(0, 0, 0, 0)
        tracking_layout.setSpacing(5)
        self.task_tracking_controls.hide()
        self.task_tracking_toggle.toggled.connect(self.task_tracking_controls.setVisible)
        self.task_tracking_toggle.toggled.connect(lambda expanded: self.task_tracking_toggle.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow,
        ))
        list_layout.addWidget(self.task_tracking_controls)
        splitter.addWidget(task_list)

        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(7, 0, 0, 0)
        panel_layout.setSpacing(8)
        self.details = QTextBrowser()
        self.details.setMinimumHeight(72)
        self.details.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.details.setAccessibleName("Read-only quest preview")
        self.details.setOpenLinks(False)
        self.details.document().setDefaultStyleSheet(theme.PMC_DETAIL_CSS)
        self.details.setHtml(theme.PMC_TASK_EMPTY)
        panel_layout.addWidget(self.details, 1)
        corrections = QHBoxLayout()
        self.force_available_button = QPushButton("Mark Available")
        self.force_available_button.setEnabled(False)
        self.force_available_button.clicked.connect(
            lambda: self._set_visibility_override("available")
        )
        self.force_unavailable_button = QPushButton("Mark Unavailable")
        self.force_unavailable_button.setEnabled(False)
        self.force_unavailable_button.clicked.connect(
            lambda: self._set_visibility_override("unavailable")
        )
        corrections.addWidget(self.force_available_button)
        corrections.addWidget(self.force_unavailable_button)
        tracking_layout.addLayout(corrections)
        self.clear_override_button = QPushButton("Use Automatic Prediction")
        self.clear_override_button.setEnabled(False)
        self.clear_override_button.clicked.connect(self._clear_visibility_override)
        tracking_layout.addWidget(self.clear_override_button)
        self.quest_status_panel = QWidget()
        status_layout = QVBoxLayout(self.quest_status_panel)
        status_layout.setContentsMargins(0, 0, 0, 0)
        self.quest_status_summary = self._muted("")
        status_layout.addWidget(self.quest_status_summary)
        status_controls = QGridLayout()
        status_controls.setSpacing(8)
        for column in range(2):
            status_controls.setColumnMinimumWidth(column, 120)
            status_controls.setColumnStretch(column, 1)
        self.status_buttons = {}
        for index, (status, label) in enumerate((
            (ACTIVE, "Mark Active"), (COMPLETED, "Mark Completed"),
            (FAILED, "Mark Failed"), (NOT_STARTED, "Reset Status"),
        )):
            button = QPushButton(label)
            button.setEnabled(False)
            button.clicked.connect(lambda checked=False, target=status: self._set_quest_status(target))
            self.status_buttons[status] = button
            if status != NOT_STARTED:
                policy = button.sizePolicy()
                policy.setRetainSizeWhenHidden(True)
                button.setSizePolicy(policy)
                status_controls.addWidget(button, index // 2, index % 2)

        self.task_pin_button = QPushButton("Pin Quest")
        self.task_pin_button.clicked.connect(self._toggle_task_pin)
        status_controls.addWidget(self.task_pin_button, 1, 1)
        status_layout.addLayout(status_controls)
        status_layout.addWidget(self.status_buttons[NOT_STARTED])
        self.quest_status_panel.hide()
        panel_layout.addWidget(self.quest_status_panel)
        self.open_quests_button = QPushButton("Open in Quests")
        self.open_quests_button.setEnabled(False)
        self.open_quests_button.clicked.connect(self._open_in_quests)
        panel_layout.addWidget(self.open_quests_button)
        details_scroll = QScrollArea()
        details_scroll.setFrameShape(QFrame.Shape.NoFrame)
        details_scroll.setWidgetResizable(True)
        details_scroll.setWidget(panel)
        scrollbar_width = details_scroll.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent)
        margins = panel_layout.contentsMargins()
        details_scroll.setMinimumWidth(
            status_controls.minimumSize().width() + margins.left() + margins.right() + scrollbar_width
        )
        splitter.addWidget(details_scroll)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([570, 360])
        layout.addWidget(splitter, 1)
        layout.addWidget(self._muted(
            "Availability overrides are saved separately from recorded status."
        ))
        return page

    def resizeEvent(self, event):
        super().resizeEvent(event)
        splitter = getattr(self, "task_splitter", None)
        if splitter is None:
            return
        direction = Qt.Orientation.Vertical if self.width() < 730 else Qt.Orientation.Horizontal
        if splitter.orientation() != direction:
            splitter.setOrientation(direction)
            splitter.setSizes([160, 155] if direction == Qt.Orientation.Vertical else [560, 335])

    def _build_story(self):
        """Story progress is separate from trader side quests."""
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(8, 12, 8, 10)
        root.setSpacing(10)
        self.story_sections = QTabBar()
        self.story_sections.setExpanding(False)
        self.story_sections.addTab("Main Story")
        self.story_sections.addTab("Seasonal Questline")
        root.addWidget(self.story_sections)
        self.main_story = QWidget()
        root.addWidget(self.main_story)
        layout = QVBoxLayout(self.main_story)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        chapter_row = QHBoxLayout()
        chapter_row.addWidget(QLabel("Chapter"))
        self.story_chapter_combo = ScrollSafeComboBox()
        for chapter in CHAPTERS.values():
            self.story_chapter_combo.addItem(chapter.title, chapter.id)
            self.story_chapter_combo.setItemData(
                self.story_chapter_combo.count() - 1,
                f"{chapter.coverage} · {len(chapter.objectives)} catalogued objectives",
                Qt.ItemDataRole.ToolTipRole,
            )
        chapter_row.addWidget(self.story_chapter_combo, 1)
        layout.addLayout(chapter_row)
        self.boreas_c1_checkbox = QCheckBox()
        self.story_checklist = StoryChecklist(
            self._profile_settings, self._mode, self.boreas_c1_checkbox, self._tour_stage,
        )
        self.story_checklist.progress_changed.connect(self._update_next_steps)
        self.story_checklist.progress_changed.connect(self._refresh_main_goals)
        self.legacy_tour = QCheckBox("Show legacy Tour milestones")
        layout.addWidget(self.legacy_tour)
        self.story_tour_panel, body = self._panel("TOUR — MILESTONE TRACKER")
        body.addWidget(self._muted(
            "Choose the current milestone or mark the next one complete. "
            "Existing Tour progress is preserved per PvP/PvE profile; "
            "trader LL is configured separately in Overview."
        ))
        self.tour_combo = ScrollSafeComboBox()
        for index, (label, _) in enumerate(TOUR_STAGES):
            self.tour_combo.addItem(f"{index}. {label}", index)
        body.addWidget(self.tour_combo)
        self.tour_summary = self._muted(TOUR_STAGES[0][1])
        body.addWidget(self.tour_summary)
        self.story_steps_table = QTableWidget(0, 2)
        self.story_steps_table.setHorizontalHeaderLabels(["Tour milestone", "Progress"])
        self.story_steps_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.story_steps_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.story_steps_table.verticalHeader().hide()
        self.story_steps_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.story_steps_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.story_steps_table.setMinimumHeight(230)
        body.addWidget(self.story_steps_table)
        steps_row = QHBoxLayout()
        self.story_undo_button = QPushButton("Undo Previous Milestone")
        self.story_undo_button.clicked.connect(self._undo_tour_step)
        steps_row.addWidget(self.story_undo_button)
        self.story_next_button = QPushButton("Complete Current Milestone")
        self.story_next_button.clicked.connect(self._advance_tour_step)
        steps_row.addWidget(self.story_next_button)
        body.addLayout(steps_row)
        self.legacy_tour.toggled.connect(self._story_chapter_changed)
        self.story_tour_panel.hide()
        layout.addWidget(self.story_tour_panel)
        layout.addWidget(self.story_checklist)
        self.seasonal_tracker = SeasonalQuestTracker(self._profile_settings, self._mode, self.level_spin.value)
        self.seasonal_tracker.progress_changed.connect(self.on_progress_changed or self.refresh)
        root.addWidget(self.seasonal_tracker)
        root.addStretch()
        self.story_sections.currentChanged.connect(self._story_section_changed)
        self._story_chapter_changed()
        return self._scroll_widget(page)

    def _story_chapter_changed(self, *_):
        mode = self._mode()
        chapter = self.story_chapter_combo.currentData()
        legacy_tour = chapter == "tour" and not is_seasonal(mode)
        self.legacy_tour.setVisible(legacy_tour)
        self.story_tour_panel.setVisible(legacy_tour and self.legacy_tour.isChecked())
        chapters = story_chapters(mode)
        for index in range(self.story_chapter_combo.count()):
            entry = chapters[self.story_chapter_combo.itemData(index)]
            tooltip = f"{entry.coverage} / {len(entry.objectives)} tracked objectives" if entry.objectives else entry.coverage
            self.story_chapter_combo.setItemData(index, tooltip, Qt.ItemDataRole.ToolTipRole)
        self.story_checklist.show_chapter(chapter)
        self._story_section_changed(refresh_main=False)

    def _story_section_changed(self, _index=None, *, refresh_main=True):
        catalog = seasonal_questline(self._mode())
        self.story_sections.setVisible(catalog is not None)
        if catalog:
            self.story_sections.setTabText(1, catalog.title)
        else:
            with QSignalBlocker(self.story_sections):
                self.story_sections.setCurrentIndex(0)
        seasonal = catalog is not None and self.story_sections.currentIndex() == 1
        self.main_story.setVisible(not seasonal)
        self.seasonal_tracker.setVisible(seasonal)
        if seasonal:
            self.seasonal_tracker.refresh()
        elif refresh_main:
            self.story_checklist.refresh()

    def _boreas_checkpoint_changed(self, checked):
        self._profile_settings.setValue(
            f"pmc/{self._mode()}/story/{BOREAS_C1_HANDOFF}", bool(checked)
        )
        self._profile_settings.sync()
        self.refresh()

    def _story_flags(self) -> set[str]:
        return {BOREAS_C1_HANDOFF} if self.boreas_c1_checkbox.isChecked() else set()

    def _advance_tour_step(self):
        stage = self._tour_stage()
        if stage < len(TOUR_STAGES) - 1:
            self.tour_combo.setCurrentIndex(stage + 1)

    def _undo_tour_step(self):
        stage = self._tour_stage()
        if stage > 0:
            self.tour_combo.setCurrentIndex(stage - 1)

    def _refresh_hideout(self, *_):
        if self.sections.currentWidget() is self.hideout:
            self.hideout.show_profile(self._mode(), self._configured_traders(), self.level_spin.value())

    def _open_needed_item(self, item_id):
        self.sections.setCurrentWidget(self.needed_items)
        self.needed_items.open_item(item_id)

    def _open_needed_priorities(self):
        self.sections.setCurrentWidget(self.needed_items)
        self.needed_items.open_priorities()

    def invalidate_needed_items(self, mode):
        self.usage_inputs_changed.emit(mode)
        if mode == self._mode():
            self.needed_items.invalidate()
            if self._selected_quest_id:
                self._show_quest_details(self._selected_quest_id)
            self._refresh_main_goals()

    def needed_item_inputs(self):
        mode = self._mode()
        catalog = self.hideout.catalog
        stations = catalog.stations(mode) if catalog is not None else []
        profile = NeededItemsProfile.from_progress(
            self.progress, mode, level=self.level_spin.value(), faction=self.faction_combo.currentText(),
            station_ids=tuple(row["station_id"] for row in stations),
            trader_levels=self._configured_traders(), story_flags=self._story_flags(),
            tour_stage=self._tour_stage() if self._profile_settings.contains(f"pmc/{mode}/tour_stage") else None,
            level_recorded=self._profile_settings.contains(f"pmc/{mode}/level"),
        )
        return NeededItemsInputs(
            profile, self._needed_tasks, stations, self._needed_item_names(), self._needed_enriched,
            catalog.metadata(mode).get("source") if stations else None,
        )

    def _build_needed_report(self):
        inputs = self.needed_item_inputs()
        report = self.item_usage.request(inputs).result()
        mode = inputs.profile.mode
        catalog = self.hideout.catalog
        notices = []
        if not self._needed_tasks:
            notices.append("Quest cache unavailable. Open Quests to download it.")
        elif not self._needed_enriched:
            notices.append("Supplemental quest requirements are unavailable.")
        if not inputs.stations:
            state = catalog.status(mode) if catalog is not None else "empty"
            notices.append("Loading Hideout catalog…" if state in {"loading", "refreshing"}
                           else "Hideout catalog unavailable for this mode.")
        return report, inputs.names, notices

    def _open_main_goal(self, goal_id):
        if goal_id is not None:
            self.main_goals.select_goal(goal_id)
        self.sections.setCurrentWidget(self.main_goals_tab)

    def _open_main_goal_quest(self, mode, quest_id):
        entry = self.evaluations.get(quest_id)
        if mode != self._mode() or entry is None:
            return
        self.sections.setCurrentIndex(1)
        lane = self._tables[self._lane(entry)]
        if not any(lane.item(row, 0).data(Qt.ItemDataRole.UserRole) == quest_id
                   for row in range(lane.rowCount())):
            with QSignalBlocker(self.search), QSignalBlocker(self.trader_filter), QSignalBlocker(self.show_other_faction):
                self.search.clear()
                self.trader_filter.setCurrentIndex(0)
                if entry.state == "faction_locked":
                    self.show_other_faction.setChecked(True)
            self._render_rows()
        self._focus_quest(quest_id)

    def _track_main_goal(self, mode, goal_id, tracked):
        if self._save_main_goal(mode, self.progress.set_main_goal_tracked, goal_id, tracked):
            self.needed_items.invalidate()

    def _observe_main_goal(self, mode, field, value):
        if self._save_main_goal(mode, self.progress.set_main_goal_observation, field, value):
            if field in ("expanded_pockets", "target_ending", "achieved_ending"):
                self.needed_items.invalidate()

    def _save_main_goal(self, mode, save, *args):
        if mode != self._mode():
            return False
        try:
            save(mode, *args)
        except (sqlite3.Error, OSError, ValueError, OverflowError):
            self._refresh_main_goals()
            self.main_goals.set_message("Could not save that value. Check the entry and try again.")
            return False
        self._refresh_main_goals()
        return True

    def _goal_inventory_changed(self, item_id):
        if item_id in self._main_goal_items:
            self._refresh_main_goals()

    def set_seasonal_quest_state(self, mode, state, tasks=None):
        if is_seasonal(mode) and mode == self._mode():
            previous_mode, _, previous_tasks = self._seasonal_quests
            self._seasonal_quests = (mode, state, tasks if state is None else
                                     (previous_tasks if previous_mode == mode else None))
            self.refresh()

    def _refresh_main_goals(self, *_):
        mode = self._mode()
        seasonal = is_seasonal(mode)
        if not self._has_goal_rules:
            self.main_goals_tab.setCurrentIndex(0 if seasonal else 1)
            self.goals_overview.set_catalog_available(seasonal)
            if not seasonal:
                self.goals_overview.set_snapshot(frozenset(), {})
                return
        current = self.sections.currentWidget()
        if current not in (self.overview, self.main_goals_tab):
            return
        try:
            selection = self.progress.get_main_goals_selection(mode)
            if current is self.overview and not selection.tracked:
                self.goals_overview.set_snapshot(selection.tracked, {})
                return
            results = self._evaluate_main_goals(mode, selection.observations)
            if seasonal and not self._needed_tasks:
                results = results.copy()
                source_mode, state, _ = self._seasonal_quests
                state = state if source_mode == mode else None
                message = {
                    GoalState.LOADING: "Downloading the Seasonal quest catalog?",
                    GoalState.LOAD_ERROR: "Could not load the Seasonal quest catalog. Use Download PMC Catalogs to retry.",
                }.get(state, "No Seasonal quest catalog is available for this season.")
                for goal_id in ("kappa_container", "bigger_pockets"):
                    if results[goal_id].state != GoalState.COMPLETED:
                        results[goal_id] = seasonal_goal_notice(goal_id, mode, state or GoalState.UNKNOWN, message)
        except (sqlite3.Error, OSError, ValueError, TypeError):
            self.main_goals.set_snapshot(mode, None, {}, frozenset())
            self.main_goals.set_message("Could not load Main Goals. Reopen the tab to retry.")
            self.goals_overview.set_snapshot(frozenset(), {})
            return
        navigable = frozenset(self.evaluations)
        self.main_goals.set_snapshot(mode, selection, results, navigable)
        self.main_goals.set_message("")
        self.goals_overview.set_snapshot(selection.tracked, results, navigable)

    def _evaluate_main_goals(self, mode, observations):
        if is_seasonal(mode):
            try:
                done, _ = read_story_progress(self._profile_settings, mode)
            except (TypeError, ValueError, RecursionError):
                done = ()
            observations = replace(observations, campaign=replace(
                observations.campaign, seasonal_story_done=frozenset(done),
            ))
        catalog = (mode, self._needed_tasks, self._needed_enriched)
        if catalog != self._main_goals_catalog:
            self._main_goals_evaluator = MainGoalsEvaluator(
                mode, self._needed_tasks, enriched_by_id=self._needed_enriched,
            )
            self._main_goals_catalog = catalog
            self._main_goals_inputs = None
        hand_in_quests = main_goal_hand_in_quests(mode)
        objective_progress = {quest_id: counts for quest_id, counts
                              in self.progress.get_all_quest_objective_progress(mode).items()
                              if quest_id in hand_in_quests}
        profile = NeededItemsProfile(
            mode, level=self.level_spin.value(), faction=self.faction_combo.currentText(),
            trader_levels=self._configured_traders(), story_flags=self._story_flags(),
            tour_stage=self._tour_stage() if self._profile_settings.contains(f"pmc/{mode}/tour_stage") else None,
            level_recorded=self._profile_settings.contains(f"pmc/{mode}/level"),
            quest_statuses=self.progress.get_quest_statuses(mode),
            objective_progress=objective_progress,
        )
        inventory = self.progress.get_item_inventory(mode)
        if self._main_goals_inputs is not None:
            inventory = {key: value for key, value in inventory.items() if key in self._main_goal_items}
        if (profile, observations, inventory) != self._main_goals_inputs:
            evaluated = self._main_goals_evaluator.evaluate(profile, observations=observations, inventory=inventory)
            self._main_goal_results = {goal.id: goal for goal in evaluated}
            self._main_goal_items = frozenset(item.item_id for goal in evaluated for item in goal.hand_ins)
            self._main_goals_inputs = (profile, observations, {
                key: value for key, value in inventory.items() if key in self._main_goal_items
            })
        return self._main_goal_results

    def _mode(self):
        return self.global_mode_combo.currentData() or "regular"

    def _global_mode_changed(self, *_):
        self._load_profile(self._mode())
        self.refresh()

    def item_offer_profile(self, mode):
        settings = self._profile_settings
        prefix = f"pmc/{mode}/"
        modern = str(settings.value(prefix + "ll_semantics_version", "")) == "2"
        traders = {}
        for trader in self.trader_combos:
            raw = settings.value(f"{prefix}traders/{trader}")
            if str(raw) in (("0", "1", "2", "3", "4") if modern else ("1", "2", "3", "4")):
                traders[trader] = int(raw)
        level = settings.value(prefix + "level")
        return {
            "level": int(level) if str(level).isdigit() else None,
            "stations": self.progress.get_hideout_levels(mode),
            "quests": self.progress.get_quest_statuses(mode),
            "traders": traders,
        }

    def profile_identity(self) -> tuple[str, str, int]:
        """Return the normalized identity displayed for the active mode."""
        return self.name_edit.text().strip(), self.faction_combo.currentText(), self.level_spin.value()

    def reload_progress_profile(self):
        self._profile_settings.reload()
        mode = self._mode()
        self._load_profile(mode)

    def _load_profile(self, mode):
        self.active_mode_label.setText(mode_name(mode))
        self.profile_setup_hint.setVisible(not self._profile_settings.contains(f"pmc/{mode}/level"))
        faction = str(self._profile_settings.value(f"pmc/{mode}/faction", "USEC"))
        raw_level = self._profile_settings.value(f"pmc/{mode}/level", 1)
        try:
            level = min(79, max(1, int(raw_level)))
        except (TypeError, ValueError):
            level = 1
        nickname = str(self._profile_settings.value(f"pmc/{mode}/name", ""))[:48]
        controls = [self.faction_combo, self.level_spin, self.name_edit]
        controls.extend(self.trader_combos.values())
        for widget in controls:
            widget.blockSignals(True)
        self.faction_combo.setCurrentText(faction if faction in ("USEC", "BEAR") else "USEC")
        self.level_spin.setValue(level)
        self.name_edit.setText(nickname)
        trader_levels = self._load_trader_levels(mode)
        writable = self._profile_settings.status() == QSettings.Status.NoError
        for name, combo in self.trader_combos.items():
            index = combo.findData(trader_levels[name])
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.setEnabled(writable)
            combo.setToolTip("" if writable else "Trader preferences could not be saved. Reopen the app to retry.")
        stage = self._profile_settings.value(f"pmc/{mode}/tour_stage", 0)
        try:
            stage = int(stage)
        except (ValueError, TypeError):
            stage = 0
        self.tour_combo.blockSignals(True)
        self.tour_combo.setCurrentIndex(stage if 0 <= stage < len(TOUR_STAGES) else 0)
        self.tour_combo.blockSignals(False)
        raw_boreas = self._profile_settings.value(
            f"pmc/{mode}/story/{BOREAS_C1_HANDOFF}", False
        )
        boreas_done = str(raw_boreas).strip().lower() in ('true', '1', 'yes')
        previous_blocked = self.boreas_c1_checkbox.blockSignals(True)
        self.boreas_c1_checkbox.setChecked(boreas_done)
        self.boreas_c1_checkbox.blockSignals(previous_blocked)
        self._visible_ids = self._load_visible(mode)
        self._hidden_ids = self._load_hidden(mode) - self._visible_ids
        for widget in controls:
            widget.blockSignals(False)
        self._refresh_profile_badge()
        self._update_tour_display()
        self._story_chapter_changed()

    def _load_trader_levels(self, mode):
        version_key = f"pmc/{mode}/ll_semantics_version"
        legacy = str(self._profile_settings.value(version_key, "")) in ("", "1")
        levels = {}
        for trader in self.trader_combos:
            key = f"pmc/{mode}/traders/{trader}"
            try:
                level = int(self._profile_settings.value(key, -1))
            except (TypeError, ValueError):
                level = -1
            if legacy and level == 0:
                level = -1
                self._profile_settings.setValue(key, level)
            levels[trader] = level

        if legacy:
            # Persist legacy zeros as Unknown before the version can make zero mean Locked.
            self._profile_settings.sync()
            if self._profile_settings.status() == QSettings.Status.NoError:
                self._profile_settings.setValue(version_key, 2)
                self._profile_settings.sync()
        return levels

    def _tour_changed(self, *_):
        stage = self.tour_combo.currentData()
        if type(stage) is not int or not 0 <= stage < len(TOUR_STAGES):
            return
        self._profile_settings.setValue(f"pmc/{self._mode()}/tour_stage", stage)
        self._profile_settings.sync()
        self._update_tour_display()
        self.refresh()

    def _update_tour_display(self):
        index = self.tour_combo.currentData()
        if type(index) is not int or not 0 <= index < len(TOUR_STAGES):
            index = 0
        title, guidance = TOUR_STAGES[index]
        self.tour_summary.setText(guidance)
        self.story_next_button.setEnabled(index < len(TOUR_STAGES) - 1)
        self.story_undo_button.setEnabled(index > 0)
        self.story_steps_table.setRowCount(len(TOUR_STAGES) - 1)
        for row, (step_title, description) in enumerate(TOUR_STAGES[:-1]):
            cell = QTableWidgetItem(step_title)
            cell.setToolTip(description)
            self.story_steps_table.setItem(row, 0, cell)
            progress = "Completed" if row < index else "Current" if row == index else "Upcoming"
            self.story_steps_table.setItem(row, 1, QTableWidgetItem(progress))

    def _tour_stage(self) -> int:
        stage = self.tour_combo.currentData()
        return stage if type(stage) is int and 0 <= stage < len(TOUR_STAGES) else 0

    def _load_visible(self, mode):
        value = self._profile_settings.value(f"pmc/{mode}/visible_quests", "[]")
        try:
            data = json.loads(str(value))
        except (ValueError, TypeError):
            data = []
        return {qid for qid in data if isinstance(qid, str)} if isinstance(data, list) else set()

    def _load_hidden(self, mode):
        value = self._profile_settings.value(f"pmc/{mode}/hidden_quests", "[]")
        try:
            data = json.loads(str(value))
        except (ValueError, TypeError):
            data = []
        return {qid for qid in data if isinstance(qid, str)} if isinstance(data, list) else set()

    def _save_visible(self):
        self._profile_settings.setValue(
            f"pmc/{self._mode()}/visible_quests",
            json.dumps(sorted(self._visible_ids)),
        )
        self._profile_settings.setValue(
            f"pmc/{self._mode()}/hidden_quests",
            json.dumps(sorted(self._hidden_ids)),
        )
        self._profile_settings.sync()

    def _name_changed(self, value):
        self._profile_settings.setValue(f"pmc/{self._mode()}/name", value)
        self._profile_settings.sync()

    def _profile_changed(self, *_):
        mode = self._mode()
        self._profile_settings.setValue(f"pmc/{mode}/faction", self.faction_combo.currentText())
        self._profile_settings.setValue(f"pmc/{mode}/level", self.level_spin.value())
        if self._profile_settings.status() == QSettings.Status.NoError:
            for name, combo in self.trader_combos.items():
                self._profile_settings.setValue(f"pmc/{mode}/traders/{name}", int(combo.currentData()))
        self._profile_settings.sync()
        self.profile_setup_hint.setVisible(not self._profile_settings.contains(f"pmc/{mode}/level"))
        self.refresh()

    def _configured_traders(self):
        return {name: int(combo.currentData())
                for name, combo in self.trader_combos.items()
                if type(combo.currentData()) is int and combo.currentData() >= 0}

    def _minimum_level(self, task):
        """Use the strongest known level gate when sorting and displaying."""
        value = task.get("minPlayerLevel")
        enhanced = self.enriched_by_id.get(str(task.get("id")), {}).get("minPlayerLevel")
        candidates = [v for v in (value, enhanced) if type(v) in (int, float) and v > 0]
        return max(candidates, default=1)

    def _lane(self, entry):
        if entry.recorded_status == ACTIVE:
            return "Available"
        return lane_for(entry, self._visible_ids,
                        forced_unavailable=self._hidden_ids)

    def refresh(self):
        """Recalculate the complete progress snapshot without modifying SQLite."""
        if self.story_sections.currentIndex() == 1:
            self.seasonal_tracker.refresh()
        self._refresh_hideout()
        mode = self._mode()
        goal_catalog = self._main_goals_catalog
        if goal_catalog is not None and goal_catalog[0] != mode:
            self._main_goals_catalog = self._main_goals_evaluator = self._main_goals_inputs = None
            goal_catalog = None
        tasks = self.cache.load_tasks(mode) or []
        if is_seasonal(mode) and self._seasonal_quests[0] == mode and self._seasonal_quests[2]:
            tasks = self._seasonal_quests[2]
        if goal_catalog is not None and tasks == goal_catalog[1]:
            tasks = goal_catalog[1]
        self._needed_tasks = tasks
        self._needed_enriched = {}
        self.usage_inputs_changed.emit(mode)
        self.needed_items.invalidate(mode)
        bundle = None if is_seasonal(mode) else getattr(self.cache, "bundle", None)
        bad_bundle = getattr(self.cache, "bundle_error", "")
        api_count = len(tasks)
        task_rows = with_seasonal_questline(mode, tasks)
        if not task_rows:
            message = "Quest catalog unavailable. Use Download PMC Catalogs to recover."
            if bad_bundle:
                message += f" Offline bundle could not be loaded ({bad_bundle})."
            self._show_empty(message)
            return
        enriched = {}
        if not is_seasonal(mode) and not getattr(self.cache, "prefer_bundle", False):
            try:
                enriched = load_requirements(self.cache.cache_dir / "pmc_requirements.json")
            except (OSError, ValueError, TypeError, RecursionError):
                pass
        if not enriched and bundle:
            enriched = parse_requirements(json.loads(bundle.files["pmc_requirements.json"].decode("utf-8")))
        if goal_catalog is not None and enriched == goal_catalog[2]:
            enriched = goal_catalog[2]
        self._needed_enriched = enriched
        try:
            statuses = self.progress.get_quest_statuses(mode)
            evaluations = evaluate_quests(
                tasks, None, self.level_spin.value(),
                self.faction_combo.currentText(), enriched,
                trader_levels=self._configured_traders(),
                story_flags=self._story_flags(),
                mode=mode, tour_stage=self._tour_stage(), quest_statuses=statuses,
            )
            if len(task_rows) > api_count:
                done, choices = read_story_progress(self._profile_settings, mode)
                evaluations.update(evaluate_seasonal_questline(
                    mode, done, choices, self.level_spin.value(), statuses,
                ))
        except (ValueError, OSError) as exc:
            self._show_empty(f"Could not evaluate PMC progress: {exc}")
            return
        self.tasks_by_id = {
            str(task["id"]): task
            for task in task_rows if isinstance(task, dict) and task.get("id")
        }
        self._quest_statuses = statuses
        completed = {qid for qid, status in statuses.items() if status == COMPLETED}
        self._completed_ids = completed
        self.enriched_by_id = resolve_variant_requirements(tasks, enriched)
        self.evaluations = evaluations
        self.enriched_by_id.update({
            task["id"]: {"requiresAnyOf": task["seasonalAlternatives"]}
            for task in task_rows if task.get("seasonalQuestline")
        })
        self.impacts = build_quest_impacts(task_rows, None if is_seasonal(mode) else enriched)
        self._rows_by_state = {state: [] for state, _ in STATE_ORDER}
        for quest_id, entry in evaluations.items():
            if entry.state in self._rows_by_state:
                self._rows_by_state[entry.state].append(entry)
        for state, _ in STATE_ORDER:
            self._rows_by_state[state].sort(key=self._sort_key)
        available = sum(self._lane(entry) == "Available" for entry in evaluations.values())
        self.count_labels["potentially_available"].setText(str(available))
        self.count_labels["upcoming"].setText(str(sum(
            1 for e in evaluations.values()
            if e.state == "upcoming" and self._lane(e) == "Upcoming"
        )))
        self.count_labels["needs_review"].setText(str(sum(
            1 for e in evaluations.values()
            if e.state == "needs_review" and self._lane(e) == "Upcoming"
        )))
        self.count_labels["completed"].setText(str(len(completed)))
        self.count_labels["faction_locked"].setText(
            str(len(self._rows_by_state["faction_locked"]))
        )
        message = (f"{len(evaluations)} side quests • {len(enriched)} supplemental records "
                   f"• {len(completed)} completed • {available} in Available "
                   f"• Tour tracked in Story Quests")
        coverage = len(self.tasks_by_id.keys() - self.enriched_by_id.keys())
        notices = []
        if is_seasonal(mode):
            api_summary = f"{api_count} API quests" if api_count else "API catalog unavailable"
            local_count = len(task_rows) - api_count
            local_summary = f" · {local_count} local Kord Breach quests" if local_count else ""
            message = f"{api_summary}{local_summary} · {len(completed)} completed · {available} in Available"
        if coverage and not is_seasonal(mode):
            notices.append(f"{coverage} quests lack supplemental rules. Verify incomplete availability in game.")
        if bad_bundle:
            notices.append(f"Offline bundle unavailable ({bad_bundle}).")
        if bundle:
            notices.append(f"Offline baseline: {bundle.snapshot}.")
        if self.hideout.catalog is not None and not self.hideout.catalog.stations(mode):
            notices.append("Hideout catalog unavailable for this mode.")
        message = " ".join([message, *notices])
        self.status.setText(message)
        self.task_status.setText(message)
        self._update_next_steps()
        self._render_rows()
        self._refresh_main_goals()

    def _show_empty(self, message):
        self.tasks_by_id = {}
        self._quest_statuses = self.progress.get_quest_statuses(self._mode())
        self._completed_ids = {quest_id for quest_id, status in self._quest_statuses.items() if status == COMPLETED}
        self.impacts = {}
        self.enriched_by_id = {}
        self.evaluations = {}
        self._rows_by_state = {state: [] for state, _ in STATE_ORDER}
        if self._quest_statuses:
            message += f" Recorded progress: {len(self._quest_statuses)} quests, {len(self._completed_ids)} completed."
        self.status.setText(message)
        self.task_status.setText(message)
        self._update_next_steps()
        for state, label in self.count_labels.items():
            label.setText(str(len(self._completed_ids)) if state == "completed" else "0")
        for table in self._tables.values():
            table.setRowCount(0)
        self.details.setHtml("<p>Quest data not ready.</p>")
        self.quest_status_panel.hide()
        for button in self.status_buttons.values():
            button.setEnabled(False)
        self.force_available_button.setEnabled(False)
        self.force_unavailable_button.setEnabled(False)
        self.clear_override_button.setEnabled(False)
        self.open_quests_button.setEnabled(False)
        self._selected_quest_id = None
        self._refresh_main_goals()

    def _update_next_steps(self):
        available = sorted(
            (entry for entry in self.evaluations.values()
             if entry.recorded_status != ACTIVE and self._lane(entry) == 'Available'
             and not self.tasks_by_id[entry.quest_id].get("seasonalQuestline")),
            key=lambda e: e.name.casefold(),
        )
        mode = self._mode()
        parts = []
        catalog = seasonal_questline(mode)
        candidate = None
        if mode == KORD_BREACH or catalog:
            try:
                done, choices = read_story_progress(self._profile_settings, mode)
            except (TypeError, ValueError, RecursionError):
                if mode == KORD_BREACH:
                    parts.append("Story / Tour: Story progress is unreadable.")
            else:
                if mode == KORD_BREACH:
                    objective, guidance = seasonal_tour_next(done, choices, self._tour_stage())
                    if objective or guidance:
                        parts.append(f"Story / Tour: {objective.description if objective else guidance}")
                if catalog:
                    candidate = catalog.next_quest(done, choices, self.level_spin.value())
        elif not is_seasonal(mode) and self.tasks_by_id:
            story_stage = self._tour_stage()
            if story_stage < len(TOUR_STAGES) - 1:
                title, guidance = TOUR_STAGES[story_stage]
                parts.append(f"Story / Tour \u2014 {title}: {guidance}")
        if not self._needed_tasks:
            parts.append("Quest data unavailable.")
        elif available:
            parts.append("Available side quests (predicted or corrected): "
                         + ", ".join(e.name for e in available[:3]))
        else:
            parts.append("No eligible side quests identified. "
                         "Review trader LL, level and prerequisites in Tasks.")
        self.next_seasonal_quest.setText(f"Seasonal Questline / {catalog.title} \u00b7 {candidate.title}" if candidate else "")
        self.next_seasonal_quest.setVisible(candidate is not None)
        self.next_steps_label.setText(parts[0] if parts else "")
        self.next_context.setText("\n".join(parts[1:]))
        self.next_context.setVisible(len(parts) > 1)

    def _sort_key(self, entry):
        task = self.tasks_by_id.get(entry.quest_id, {})
        mode = self.sort_combo.currentData() if hasattr(self, 'sort_combo') else 'alphabetical'
        alphabetical = entry.name.casefold()
        if mode == 'trader':
            trader = get_trader_name(task.get('trader')) or 'Other'
            return (trader.casefold(), alphabetical)
        if mode == 'level':
            return (self._minimum_level(task), alphabetical)
        if mode == 'unlock':
            depth = estimated_unlock_depth(
                entry.quest_id, self.tasks_by_id, self._completed_ids,
                self.enriched_by_id
            )
            level_gap = max(0, self._minimum_level(task) - self.level_spin.value())
            return (max(depth, 1 if level_gap else 0), level_gap,
                    len(entry.missing_quests), alphabetical)
        return (alphabetical,)  # Default matches the reference site's A–Z view.

    def _display_name(self, quest_id):
        task = self.tasks_by_id.get(str(quest_id))
        if task:
            return name_of(task.get("name")) or str(quest_id)
        return f"Unknown quest ({str(quest_id)[:8]}...)"

    def _readable_reason(self, reason):
        """Replace recognized quest IDs in descriptions with quest names."""
        return re.sub(
            r"\b[a-fA-F0-9]{24}\b",
            lambda match: self._display_name(match.group(0)),
            str(reason),
        )

    def _requirements_summary(self, entry):
        notes = [self._readable_reason(reason) for reason in entry.reasons]
        if entry.alternative_quests:
            labels = [self._display_name(qid) for qid in entry.alternative_quests]
            satisfied = [self._display_name(qid) for qid in entry.satisfied_alternatives]
            if satisfied:
                notes.insert(0, "Alternative requirement met: " + ", ".join(satisfied))
            else:
                notes.insert(0, "Alternative requirements: " + " / ".join(labels))
        if entry.missing_quests:
            labels = [self._display_name(qid) for qid in entry.missing_quests]
            notes.insert(0, "Needs: " + ", ".join(labels))
        if entry.predicted_state == "upcoming":
            depth = estimated_unlock_depth(
                entry.quest_id, self.tasks_by_id, self._completed_ids, self.enriched_by_id
            )
            if depth:
                notes.insert(0, f"Known dependency depth: {depth}")
        if entry.state == "potentially_available":
            notes.append("Known requirements satisfied (prediction)")
        if entry.quest_id in self._visible_ids and entry.recorded_status == NOT_STARTED:
            notes.append("Manual correction: available")
        if entry.quest_id in self._hidden_ids and entry.recorded_status == NOT_STARTED:
            notes.append("Manual correction: unavailable")
        return "; ".join(dict.fromkeys(notes)) or "No tracked blockers"

    def _prerequisite_tree(self, quest_id):
        """Render direct and nested requirements without guessing unlocks."""
        escape = lambda value: html.escape(str(value), quote=True)

        def render(current_id, visited, depth):
            task = self.tasks_by_id.get(current_id)
            if not task:
                return ""
            extra = self.enriched_by_id.get(current_id, {})
            rows = immediate_prerequisites(task, extra)
            _, alternatives, _ = read_prerequisite_groups(task, extra)
            if not rows and not alternatives:
                return ""
            if depth >= 5:
                return "<p><i>Additional prerequisite layers omitted.</i></p>"
            parts = ["<ul>"]
            if alternatives:
                labels = []
                for edge in alternatives:
                    status = ", ".join(sorted(edge.statuses)) or "unverified"
                    recorded = self._quest_statuses.get(edge.quest_id, NOT_STARTED)
                    met = edge.quest_id in self.tasks_by_id and status_matches(recorded, edge.statuses)
                    suffix = " [MET]" if met else ""
                    labels.append(escape(
                        f"{self._display_name(edge.quest_id)} ({status}, recorded {STATUS_LABELS[recorded]}){suffix}"
                    ))
                parts.append("<li><b>ONE OF (OR):</b> " + " <b>OR</b> ".join(labels) + "</li>")
            for required_id, statuses in rows:
                name = escape(self._display_name(required_id))
                recorded = self._quest_statuses.get(required_id, NOT_STARTED)
                state = STATUS_LABELS[recorded] if required_id in self.tasks_by_id else "Unknown"
                if required_id in self.tasks_by_id and status_matches(recorded, frozenset(statuses)):
                    state += " [MET]"
                accepted = ", ".join(statuses) if statuses else "unknown"
                parts.append(
                    f"<li><b>{name}</b> — {escape(state)}; "
                    f"required status: {escape(accepted)}"
                )
                if required_id in visited:
                    parts.append(" <i>(cycle detected)</i>")
                else:
                    parts.append(render(required_id, visited | {required_id}, depth + 1))
                parts.append("</li>")
            parts.append("</ul>")
            return "".join(parts)

        return render(quest_id, {quest_id}, 0)

    def _task_status_label(self, entry, title):
        if entry.recorded_status != NOT_STARTED:
            return STATUS_LABELS[entry.recorded_status]
        if title == "Available":
            return "Manual" if entry.quest_id in self._visible_ids else "Likely"
        if entry.quest_id in self._hidden_ids:
            return "Manual"
        return TASK_PREDICTION_LABELS.get(entry.state, entry.state)

    def _requirements_sort_key(self, entry):
        trader = self.tasks_by_id.get(entry.quest_id, {}).get("trader")
        notes = (
            tuple(self._display_name(qid).casefold() for qid in entry.missing_quests),
            tuple(self._display_name(qid).casefold() for qid in entry.alternative_quests),
            tuple(self._readable_reason(reason).casefold() for reason in entry.reasons),
        )
        return get_trader_name(trader).casefold(), notes

    def _sort_task_rows(self, entries, title):
        order = self.sort_combo.currentData()
        if order in ("unlock", "level", "trader"):
            entries.sort(key=self._sort_key)
            return
        entries.sort(key=lambda entry: (entry.name.casefold(), entry.quest_id))
        if order == "name_desc":
            entries.sort(key=lambda entry: entry.name.casefold(), reverse=True)
        elif order in ("status_asc", "status_desc"):
            def status_key(entry):
                label = self._task_status_label(entry, title)
                rank = TASK_STATUS_ORDER.get(label, len(TASK_STATUS_ORDER))
                if order == "status_desc" and rank < 2:
                    rank = 1 - rank
                return rank, label.casefold()
            entries.sort(key=status_key)
        elif order in ("requirements_asc", "requirements_desc"):
            entries.sort(key=self._requirements_sort_key, reverse=order == "requirements_desc")

    def _rows_for_tab(self, title):
        return [
            entry for entry in self.evaluations.values()
            if self._lane(entry) == title
            and (entry.state != "faction_locked" or self.show_other_faction.isChecked())
        ]

    def _render_rows(self, *_):
        query = self.search.text().strip().casefold()
        selected_id = self._selected_quest_id
        current_table = self.tabs.currentWidget()
        for title, table in self._tables.items():
            scrollbar = table.verticalScrollBar()
            scroll_position = scrollbar.value()
            trader_filter = self.trader_filter.currentData()
            entries = [
                entry for entry in self._rows_for_tab(title)
                if query in entry.name.casefold()
                and (
                    not trader_filter
                    or (trader_filter == '__other__' and get_trader_name(
                        self.tasks_by_id.get(entry.quest_id, {}).get('trader'))
                        not in LOYALTY_TRADERS)
                    or get_trader_name(self.tasks_by_id.get(entry.quest_id, {}).get(
                        'trader')) == trader_filter
                )
            ]
            self._sort_task_rows(entries, title)
            table.blockSignals(True)
            table.setRowCount(len(entries))
            table.clearSelection()
            table.setCurrentCell(-1, -1)
            for row, entry in enumerate(entries):
                trader_data = self.tasks_by_id.get(entry.quest_id, {}).get("trader")
                trader = get_trader_name(trader_data) if trader_data else ""
                seasonal = self.tasks_by_id[entry.quest_id].get("seasonalQuestline")
                quest = QTableWidgetItem(f"{entry.name} · Seasonal" if seasonal else entry.name)
                quest.setToolTip(f"{entry.name}\n{trader}".strip())
                quest.setData(Qt.ItemDataRole.UserRole, entry.quest_id)
                table.setItem(row, 0, quest)
                label = self._task_status_label(entry, title)
                status_item = QTableWidgetItem(label)
                tone = {"Active": "active", "Completed": "positive", "Likely": "available",
                        "Verify": "warning", "Failed": "negative"}.get(label, "muted")
                font = table.font()
                font.setBold(True)
                status_item.setFont(font)
                status_item.setForeground(QColor(theme.PMC_STATUS_COLORS[tone]))
                table.setItem(row, 1, status_item)
                summary = self._requirements_summary(entry)
                note = QTableWidgetItem(f"{trader}\n{summary}" if trader else summary)
                note.setToolTip(summary)
                table.setItem(row, 2, note)
                if table is current_table and entry.quest_id == selected_id:
                    table.setCurrentCell(row, 0)
            scrollbar.setValue(scroll_position)
            table.blockSignals(False)
        self._category_changed()

    def _category_changed(self, *_):
        self._selection_changed(self.tabs.currentWidget())

    def _selection_changed(self, table):
        if table is not self.tabs.currentWidget():
            return
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        self._selected_quest_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        qid = self._selected_quest_id
        entry = self.evaluations.get(qid)
        selectable = bool(entry and entry.recorded_status == NOT_STARTED)
        self.open_quests_button.setEnabled(bool(entry))
        self.force_available_button.setEnabled(selectable and qid not in self._visible_ids)
        self.force_unavailable_button.setEnabled(selectable and qid not in self._hidden_ids)
        self.clear_override_button.setEnabled(
            bool(entry) and (qid in self._visible_ids or qid in self._hidden_ids)
        )
        self.quest_status_panel.setVisible(bool(entry))
        self.refresh_task_pin()
        seasonal = bool(entry and self.tasks_by_id[qid].get("seasonalQuestline"))
        min_action_height = self.open_quests_button.sizeHint().height() if seasonal else 0
        self.task_pin_button.setMinimumHeight(min_action_height)
        for status, button in self.status_buttons.items():
            if status != NOT_STARTED:
                button.setMinimumHeight(min_action_height)
            available = bool(entry and entry.recorded_status != status)
            button.setEnabled(available)
            button.setVisible(available)
            if status == NOT_STARTED:
                seasonal_completion = seasonal and entry.recorded_status == COMPLETED
                button.setText("Mark Incomplete" if seasonal_completion else "Reset Status")
        if entry:
            summary = (
                f"Recorded Status | {STATUS_LABELS[entry.recorded_status]}\n"
                f"Predicted Availability | {PREDICTION_LABELS[entry.predicted_state]}"
            )
            if entry.predicted_state != "potentially_available":
                if entry.recorded_status in (ACTIVE, COMPLETED):
                    summary += "\nRecorded status differs from the prediction. Check start requirements."
                else:
                    summary += "\nCheck start requirements before recording in-game progress."
            self.quest_status_summary.setText(summary)
        if not qid:
            self.details.setHtml(theme.PMC_TASK_EMPTY)
            return
        self._show_quest_details(qid)

    def seasonal_route_summary(self, task):
        if not (task.get("seasonalRoute") or task.get("seasonalAlternatives")):
            return ""
        mode = self._mode()
        catalog = seasonal_questline(mode)
        if catalog is None:
            return ""
        try:
            _, choices = read_story_progress(self._profile_settings, mode)
        except (TypeError, ValueError, RecursionError):
            return "Laptop delivery choice could not be read."
        selected = dict(catalog.route_options).get(choices.get(catalog.route_key), "Unrecorded")
        return f"{catalog.route_prompt} (recorded): {selected}"

    def _show_quest_details(self, quest_id):
        entry = self.evaluations.get(quest_id)
        task = self.tasks_by_id.get(quest_id, {})
        if not entry:
            return
        esc = lambda value: html.escape(str(value), quote=True)
        lines = [
            f"<h2>{esc(entry.name)}</h2>",
            f"<p><b>Trader:</b> {esc(get_trader_name(task.get('trader')))}</p>",
            f"<p><b>Minimum level (known):</b> {esc(self._minimum_level(task))}</p>",
        ]
        if task.get("seasonalQuestline"):
            route = self.seasonal_route_summary(task)
            if route:
                lines.append(f"<p>{esc(route)}</p>")
        if quest_id in self._visible_ids:
            lines.append("<p>Display override: available</p>")
        elif quest_id in self._hidden_ids:
            lines.append("<p>Display override: unavailable</p>")
        objective_progress = self.progress.get_quest_objective_progress(self._mode(), quest_id)
        lines.append(quest_preview_html(task, self._preview_item_names, objective_progress))
        travel_hint = map_travel_hint(task, self._tour_stage())
        if travel_hint:
            lines.append(f"<p><b>Map travel (not an availability gate):</b> {esc(travel_hint)}</p>")
        if entry.reasons:
            lines.append("<h3>Start requirements / warnings</h3><ul>")
            lines.extend(
                f"<li>{esc(self._readable_reason(reason))}</li>"
                for reason in entry.reasons
            )
            lines.append("</ul>")
        if entry.alternative_quests:
            _, options, _ = read_prerequisite_groups(task, self.enriched_by_id.get(quest_id, {}))
            lines.append("<h3>Alternative unlock paths (OR)</h3>")
            lines.append("<p>One alternative must meet its required status.</p><ul>")
            for edge in options:
                accepted = ", ".join(sorted(edge.statuses)) or "unverified"
                met = " (met)" if edge.quest_id in entry.satisfied_alternatives else ""
                lines.append(f"<li>{esc(self._display_name(edge.quest_id))} ({esc(accepted)}){met}</li>")
            lines.append("</ul>")
        if entry.conflicting_quests:
            lines.append("<h3>Mutually exclusive / failure risks</h3><ul>")
            for rid in entry.conflicting_quests:
                state_label = "ALREADY COMPLETED — verify in game" if rid in self._completed_ids else "Avoid completing before this quest"
                lines.append(f"<li>{esc(self._display_name(rid))}: {esc(state_label)}</li>")
            lines.append("</ul>")
        if entry.missing_quests:
            lines.append("<h3>Uncompleted prerequisites (AND)</h3><ul>")
            for required in entry.missing_quests:
                lines.append(f"<li>{esc(self._display_name(required))}</li>")
            lines.append("</ul>")
        tree = self._prerequisite_tree(quest_id)
        if tree:
            lines.append("<h3>Known prerequisite chain</h3>")
            lines.append(tree)
        if entry.predicted_state == "upcoming":
            depth = estimated_unlock_depth(
                quest_id, self.tasks_by_id, self._completed_ids, self.enriched_by_id
            )
            lines.append(
                f"<p><b>Estimated unfinished prerequisite layers:</b> {depth}</p>"
            )
        impacts = self.impacts.get(quest_id)
        if impacts:
            unlock_note = ("Other published or unresolved Seasonal requirements may still apply."
                           if is_seasonal(self._mode()) else
                           "Other requirements (LL, Tour, quest batches) may still apply.")
            for title, ids, qualifier in (
                ("May unlock after completion", impacts.possible_unlocks, unlock_note),
                ("May fail / block if completed", impacts.possible_failures,
                 "Only known exclusive-branch effects are shown."),
                ("Other dependent quests", impacts.other_effects,
                 "Some dependencies require active or failed states."),
            ):
                if ids:
                    names = sorted((self._display_name(rid) for rid in ids), key=str.casefold)
                    lines.append(f"<h3>{esc(title)}</h3><ul>")
                    lines.extend(f"<li>{esc(name)}</li>" for name in names[:18])
                    if len(names) > 18:
                        lines.append(f"<li>...and {len(names)-18} more</li>")
                    lines.append(f"</ul><p><i>{esc(qualifier)}</i></p>")
        lines.append(
            "<p><i>Only known conditions are evaluated. Prerequisite chains "
            "can branch or require active/failed states; levels, trader loyalty "
            "and patch changes may require checking in-game. "
            "Manual overrides change only the displayed category.</i></p>"
        )
        self.details.setHtml("".join(lines))

    def _set_visibility_override(self, destination):
        qid = self._selected_quest_id
        entry = self.evaluations.get(qid)
        if not entry or entry.recorded_status != NOT_STARTED:
            return
        self._visible_ids.discard(qid)
        self._hidden_ids.discard(qid)
        if destination == 'available':
            self._visible_ids.add(qid)
        elif destination == 'unavailable':
            self._hidden_ids.add(qid)
        else:
            return
        self._save_visible()
        self.refresh()
        self._focus_quest(qid)

    def _clear_visibility_override(self):
        qid = self._selected_quest_id
        if not qid:
            return
        self._visible_ids.discard(qid)
        self._hidden_ids.discard(qid)
        self._save_visible()
        self.refresh()
        self._focus_quest(qid)

    def _open_in_quests(self):
        quest_id = self._selected_quest_id
        if not quest_id:
            return
        # Reuse the application's existing item->quest navigation, which
        # already synchronizes PvP/PvE, clears search and selects by quest ID.
        opener = getattr(self.window(), "open_quest_from_items", None)
        if callable(opener):
            opener(quest_id, self._mode())
        else:
            QMessageBox.information(
                self, "Quests navigation unavailable",
                "This app version does not expose open_quest_from_items().",
            )

    def refresh_task_pin(self):
        quest_id = self._selected_quest_id
        available = quest_id in self.evaluations
        pinned = available and self.progress.get_state(self._mode(), quest_id)["pinned"]
        self.task_pin_button.setEnabled(available)
        self.task_pin_button.setText("Unpin Quest" if pinned else "Pin Quest")

    def _toggle_task_pin(self):
        quest_id = self._selected_quest_id
        if quest_id not in self.evaluations:
            return
        mode = self._mode()
        pinned = self.progress.get_state(mode, quest_id)["pinned"]
        self.progress.set_pinned(mode, quest_id, not pinned)
        if self.on_pin_changed is None:
            self.refresh_task_pin()
        else:
            self.on_pin_changed()

    def _set_quest_status(self, status):
        quest_id = self._selected_quest_id
        entry = self.evaluations.get(quest_id)
        if entry is None or entry.recorded_status == status:
            return
        mode = self._mode()
        if status in (ACTIVE, COMPLETED) and entry.has_known_blockers:
            prediction = PREDICTION_LABELS[entry.predicted_state]
            answer = QMessageBox.question(
                self, "Confirm quest status",
                f"{entry.name} has incompatible start conditions. Prediction: {prediction}.\n\n"
                f"Record {STATUS_LABELS[status]} anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        seasonal = self.tasks_by_id[quest_id].get("seasonalQuestline")
        if seasonal and entry.recorded_status == COMPLETED and status == NOT_STARTED:
            self.progress.set_completed(mode, quest_id, False)
        else:
            self.progress.set_quest_status(mode, quest_id, status)
        if callable(self.on_progress_changed):
            self.on_progress_changed()
        else:
            self.refresh()
        updated = self.evaluations.get(quest_id)
        if updated:
            if seasonal:
                self._focus_quest(quest_id)
            lane = self._lane(updated)
            confirmation = f"{updated.name} recorded as {STATUS_LABELS[updated.recorded_status]}. See {lane}."
            self.task_status.setText(f"{self.status.text()} {confirmation}" if is_seasonal(mode) else confirmation)

    def _focus_quest(self, quest_id):
        entry = self.evaluations.get(quest_id)
        if not entry:
            return
        table = self._tables[self._lane(entry)]
        self.tabs.setCurrentWidget(table)
        for row in range(table.rowCount()):
            item = table.item(row, 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) == quest_id:
                table.selectRow(row)
                table.scrollToItem(item)
                break
