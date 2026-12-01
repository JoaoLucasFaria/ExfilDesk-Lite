"""Main Goals cards, details and a compact Overview preview."""

from html import escape

from PySide6.QtCore import QSize, QSignalBlocker, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QSplitter, QStyle, QToolButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.models.game_modes import is_seasonal
from app.models.pmc_main_goals import (
    GOAL_NAMES, GoalState, campaign_ending_names, main_goal_names, main_goals_catalog_available,
)
from app.models.quest_status import ACTIVE, STATUS_LABELS
from app.ui.pmc_collector_gallery import CollectorGallery
from app.ui.desktop_theme import PMC_STATUS_COLORS
from app.ui.scroll_safe_controls import ScrollSafeComboBox


STATE_LABELS = {
    GoalState.COMPLETED: "Completed", GoalState.IN_PROGRESS: "In Progress",
    GoalState.AVAILABLE: "Available", GoalState.BLOCKED: "Blocked",
    GoalState.VERIFY: "Verify", GoalState.UNKNOWN: "Unknown",
    GoalState.UNAVAILABLE: "Unavailable in this mode",
    GoalState.LOADING: "Loading", GoalState.LOAD_ERROR: "Load failed",
}
STATE_COLORS = {
    label: PMC_STATUS_COLORS[tone] for label, tone in (
        ("Completed", "positive"), ("Available", "available"), ("Active", "active"),
        ("In Progress", "active"), ("Blocked", "negative"), ("Verify", "warning"), ("Unknown", "muted"),
        ("Unavailable in this mode", "muted"), ("Loading", "muted"), ("Load failed", "warning"),
    )
}
SUBTOTAL_LABELS = {
    "ragman_quests_completed": "Ragman quests",
    "corroborated_quests": "Verified quest gates",
    "traders_at_ll4": "Traders at LL4",
    "recorded_fir_hand_ins": "FIR hand-ins recorded",
    "recorded_completed_chapters": "Chapters recorded complete",
    "confirmed_ending": "Confirmed ending",
    "seasonal_quests_completed": "Published route quests completed",
    "seasonal_hand_ins": "Hand-ins recorded complete",
}
GOAL_ICONS = {
    "kappa_container": QStyle.StandardPixmap.SP_DriveHDIcon,
    "bigger_pockets": QStyle.StandardPixmap.SP_DirIcon,
    "escape_tarkov": QStyle.StandardPixmap.SP_ArrowForward,
}
MODE_NAMES = {"regular": "PvP", "pve": "PvE"}
RULES_UNAVAILABLE = "Main Goals rules are unavailable in this installation."


def _label(text=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def _state_text(state, recorded=None):
    if recorded == ACTIVE and state == GoalState.IN_PROGRESS:
        return "Active"
    return STATE_LABELS[state]


def _subtotal_text(row):
    value = str(row.met) if row.total is None else f"{row.met}/{row.total}"
    return f"{SUBTOTAL_LABELS[row.id]} {value}"


def _card_summary(goal):
    return "  ·  ".join(_subtotal_text(row) for row in goal.subtotals) if goal else ""


def _status_label(label, goal):
    text = STATE_LABELS[goal.state] if goal else "Unknown"
    label.setText(text)
    label.setStyleSheet(f"color:{STATE_COLORS[text]}; font-weight:600;")


class _GoalCard(QFrame):
    def __init__(self, name, select, track):
        super().__init__()
        self.setObjectName("MainGoalCard")
        self._select = select
        column = QVBoxLayout(self)
        column.setContentsMargins(10, 8, 10, 8)
        column.setSpacing(4)
        self.title = QToolButton()
        self.title.setText(name)
        self.title.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.title.setIconSize(QSize(18, 18))
        self.title.setProperty("role", "pmcSection")
        self.title.clicked.connect(lambda: select())
        column.addWidget(self.title, 0, Qt.AlignmentFlag.AlignLeft)
        self.description, self.state, self.summary, self.next_action = (_label() for _ in range(4))
        self.description.setProperty("role", "muted")
        _status_label(self.state, None)
        for label in (self.description, self.state, self.summary, self.next_action):
            column.addWidget(label)
        self.track = QCheckBox("Track Goal")
        self.track.setAccessibleName(f"Track {name}")
        self.track.toggled.connect(track)
        column.addWidget(self.track, 0, Qt.AlignmentFlag.AlignLeft)
        self._goal = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._select()
        super().mousePressEvent(event)

    def set_selected(self, selected):
        if self.property("selected") != selected:
            self.setProperty("selected", selected)
            self.style().unpolish(self)
            self.style().polish(self)

    def update_goal(self, goal):
        if self._goal != goal:
            self._goal = goal
            self.description.setText(goal.description if goal else "")
            _status_label(self.state, goal)
            summary = ""
            if goal and goal.subtotals:
                summary = (_card_summary(goal) if is_seasonal(goal.mode) else
                           _subtotal_text(goal.subtotals[-1 if goal.id == "kappa_container" else 0]))
            self.summary.setText(summary)
            self.next_action.setText(goal.actions[0].text if goal and goal.actions else "")
        self.summary.setVisible(bool(self.summary.text()))
        self.next_action.setVisible(bool(self.next_action.text()))


class MyPMCMainGoalsPage(QWidget):
    def __init__(self, track_goal, save_observation, open_quest, *, thumbnails=None, item_names=None):
        super().__init__()
        self.track_goal = track_goal
        self.save_observation = save_observation
        self.open_quest = open_quest
        self.mode = None
        self.selection = None
        self.goals = {}
        legacy_rules = main_goals_catalog_available()
        self.names = main_goal_names() if legacy_rules else GOAL_NAMES
        self.endings = campaign_ending_names() if legacy_rules else {}
        self.selected_id = next(iter(self.names))
        self._icons = {}
        self._detail_key = None
        self._expanded_sections = {}
        self.navigable = frozenset()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.message = _label()
        self.message.hide()
        layout.addWidget(self.message)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        card_panel = QWidget()
        self.card_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, card_panel)
        self.card_layout.setContentsMargins(0, 0, 4, 4)
        self.card_layout.setSpacing(8)
        self.cards = {}
        for goal_id, name in self.names.items():
            card = _GoalCard(name, lambda key=goal_id: self.select_goal(key),
                             lambda tracked, key=goal_id: self.track_goal(self.mode, key, tracked))
            self.cards[goal_id] = card
            self.card_layout.addWidget(card)
        self.card_layout.addStretch()
        self.card_scroll = QScrollArea()
        self.card_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.card_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.card_scroll.setWidgetResizable(True)
        self.card_scroll.setWidget(card_panel)
        self.splitter.addWidget(self.card_scroll)

        details = QWidget()
        panel = QVBoxLayout(details)
        panel.setContentsMargins(6, 0, 0, 0)
        panel.setSpacing(5)
        header = QHBoxLayout()
        self.detail_title = _label()
        self.detail_title.setProperty("role", "sectionTitle")
        self.detail_state = QLabel()
        header.addWidget(self.detail_title, 1)
        header.addWidget(self.detail_state)
        panel.addLayout(header)
        self.detail_description = _label()
        self.detail_description.setProperty("role", "muted")
        panel.addWidget(self.detail_description)
        self.controls = QWidget()
        controls_layout = QVBoxLayout(self.controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        self._control_pages = {
            "bigger_pockets": self._pocket_controls(),
            "kappa_container": self._fence_controls(),
            "escape_tarkov": self._campaign_controls(),
        }
        for page in self._control_pages.values():
            controls_layout.addWidget(page)
        panel.addWidget(self.controls)

        self.detail = QTreeWidget()
        self.detail.setAccessibleName("Goal details")
        self.detail.setHeaderLabels(["Step or requirement", "Status"])
        self.detail.header().setStretchLastSection(False)
        self.detail.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.detail.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.detail.setAlternatingRowColors(True)
        self.detail.setProperty("role", "pmcList")
        self.detail.setWordWrap(True)
        self.detail.setIndentation(17)
        font = self.detail.font()
        font.setPixelSize(14)
        self.detail.setFont(font)
        self.detail.itemClicked.connect(self._open_tree_quest)
        self.detail.itemActivated.connect(self._open_tree_quest)
        panel.addWidget(self.detail, 1)
        self.collector_gallery = CollectorGallery(thumbnails, item_names)
        self.collector_gallery.hide()
        panel.addWidget(self.collector_gallery, 1)
        self.splitter.addWidget(details)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes((250, 570))
        layout.addWidget(self.splitter, 1)
        self.select_goal(self.selected_id)

    def showEvent(self, event):
        super().showEvent(event)
        for key, card in self.cards.items():
            if key not in self._icons:
                self._icons[key] = self.style().standardIcon(GOAL_ICONS[key])
                card.title.setIcon(self._icons[key])
        self.card_scroll.ensureWidgetVisible(self.cards[self.selected_id], 0, 6)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        direction = Qt.Orientation.Vertical if self.width() < 760 else Qt.Orientation.Horizontal
        if self.splitter.orientation() != direction:
            self.splitter.setOrientation(direction)
            self.splitter.setSizes((225, 325) if direction == Qt.Orientation.Vertical else (250, 570))
        strip = 550 <= self.width() < 760
        card_direction = QBoxLayout.Direction.LeftToRight if strip else QBoxLayout.Direction.TopToBottom
        if self.card_layout.direction() != card_direction:
            self.card_layout.setDirection(card_direction)
            for index in range(len(self.cards)):
                self.card_layout.setStretch(index, 1 if strip else 0)
            self.card_layout.setStretch(len(self.cards), 0 if strip else 1)

    def _form(self):
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 3, 0, 3)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        return page, form

    def _pocket_controls(self):
        page, form = self._form()
        self.pocket_choice = ScrollSafeComboBox()
        self.pocket_choice.setAccessibleName("Expanded PMC pockets")
        self.pocket_choice.addItem("Not recorded", None)
        self.pocket_choice.addItem("Expanded pockets obtained", True)
        self.pocket_choice.addItem("Expansion not obtained", False)
        self.pocket_choice.currentIndexChanged.connect(
            lambda: self.save_observation(self.mode, "expanded_pockets", self.pocket_choice.currentData())
        )
        form.addRow("Pocket upgrade", self.pocket_choice)
        return page

    def _fence_controls(self):
        page, form = self._form()
        row = QHBoxLayout()
        self.fence_value = QLineEdit()
        self.fence_value.setAccessibleName("Fence reputation")
        self.fence_value.setPlaceholderText("Not recorded")
        self.fence_value.setToolTip("Enter the numeric reputation shown in game, using a decimal point.")
        row.addWidget(self.fence_value, 1)
        self.fence_save = QPushButton("Save")
        self.fence_save.clicked.connect(self._save_fence)
        self.fence_value.returnPressed.connect(self._save_fence)
        row.addWidget(self.fence_save)
        self.fence_clear = QPushButton("Clear")
        self.fence_clear.setAccessibleName("Clear Fence reputation")
        self.fence_clear.clicked.connect(lambda: self.save_observation(self.mode, "fence_reputation", None))
        row.addWidget(self.fence_clear)
        form.addRow("Fence reputation", row)
        return page

    def _save_fence(self):
        try:
            reputation = float(self.fence_value.text().strip())
        except ValueError:
            self.set_message("Enter the Fence reputation shown in game, or choose Clear.")
            return
        self.save_observation(self.mode, "fence_reputation", reputation)

    def _ending_combo(self, first):
        combo = ScrollSafeComboBox()
        combo.addItem(first, None)
        for key, name in self.endings.items():
            combo.addItem(name, key)
        return combo

    def _campaign_controls(self):
        page, form = self._form()
        self.target_ending = self._ending_combo("No target ending")
        self.target_ending.setAccessibleName("Desired campaign ending")
        self.target_ending.currentIndexChanged.connect(
            lambda: self.save_observation(self.mode, "target_ending", self.target_ending.currentData())
        )
        form.addRow("Desired ending", self.target_ending)
        self.ending_record = _label("Not recorded")
        form.addRow("Achieved ending", self.ending_record)
        self.achieved_ending = self._ending_combo("Choose ending")
        self.achieved_ending.setAccessibleName("Ending reached in the current campaign")
        self.confirm_ending = QPushButton("Confirm ending")
        self.confirm_ending.setEnabled(False)
        self.confirm_ending.clicked.connect(
            lambda: self.save_observation(self.mode, "achieved_ending", self.achieved_ending.currentData())
        )
        self.achieved_ending.currentIndexChanged.connect(
            lambda: self.confirm_ending.setEnabled(self.achieved_ending.currentData() is not None)
        )
        row = QHBoxLayout()
        row.addWidget(self.achieved_ending, 1)
        row.addWidget(self.confirm_ending)
        form.addRow("Current campaign", row)
        self.clear_ending = QPushButton("Clear achieved ending")
        self.clear_ending.setToolTip("Clear the recorded outcome for a new campaign or after a profile reset.")
        self.clear_ending.clicked.connect(lambda: self.save_observation(self.mode, "achieved_ending", None))
        form.addRow("", self.clear_ending)
        return page

    def set_message(self, message):
        self.message.setText(message)
        self.message.setVisible(bool(message))

    def set_snapshot(self, mode, selection, goals, navigable):
        previous_mode, previous = self.mode, self.selection
        self.mode, self.selection, self.goals = mode, selection, goals
        self.navigable = navigable
        tracked = selection.tracked if selection is not None else ()
        for key, card in self.cards.items():
            card.update_goal(goals.get(key))
            goal = goals.get(key)
            card.track.setEnabled(selection is not None and
                                  (goal is None or goal.state != GoalState.UNAVAILABLE or key in tracked))
            with QSignalBlocker(card.track):
                card.track.setChecked(key in tracked)
        self.controls.setEnabled(selection is not None)
        facts = selection.observations if selection is not None else None
        old = previous.observations if previous is not None and previous_mode == mode else None
        self._sync_controls(facts, old)
        self._control_pages["escape_tarkov"].setVisible(
            self.selected_id == "escape_tarkov" and not is_seasonal(mode),
        )
        self._show_details()

    def _sync_controls(self, facts, old):
        pockets = facts.expanded_pockets if facts else None
        # Qt can compare False and null QVariant loosely. The explicit index
        # keeps a confirmed negative separate from "Not recorded".
        index = {None: 0, True: 1, False: 2}[pockets]
        with QSignalBlocker(self.pocket_choice):
            self.pocket_choice.setCurrentIndex(index)
        if old is None or facts is None or facts.fence_reputation != old.fence_reputation:
            reputation = facts.fence_reputation if facts else None
            self.fence_value.setText("" if reputation is None else format(reputation, ".15g"))
        self.fence_clear.setEnabled(facts is not None and facts.fence_reputation is not None)
        campaign = facts.campaign if facts else None
        achieved = campaign.achieved_ending if campaign else None
        with QSignalBlocker(self.target_ending):
            self.target_ending.setCurrentIndex(max(0, self.target_ending.findData(
                campaign.target_ending if campaign else None,
            )))
        if old is None or campaign is None or achieved != old.campaign.achieved_ending:
            self.achieved_ending.setCurrentIndex(0)
        self.ending_record.setText(self.endings.get(achieved, "Not recorded"))
        self.clear_ending.setEnabled(achieved is not None)

    def select_goal(self, goal_id):
        if goal_id in self.cards:
            self.selected_id = goal_id
        for key, card in self.cards.items():
            card.set_selected(key == self.selected_id)
        for key, page in self._control_pages.items():
            page.setVisible(key == self.selected_id and (key != "escape_tarkov" or not is_seasonal(self.mode)))
        self._show_details()
        self.card_scroll.ensureWidgetVisible(self.cards[self.selected_id], 0, 6)

    def _show_details(self):
        selected = self.selected_id
        goal = self.goals.get(selected)
        key = (self.mode, selected, goal, self.navigable)
        if key == self._detail_key:
            return
        if self._detail_key is not None:
            before_mode, before_goal = self._detail_key[:2]
            self._expanded_sections[before_mode, before_goal] = {
                row.data(0, Qt.ItemDataRole.UserRole)
                for row in (self.detail.topLevelItem(i) for i in range(self.detail.topLevelItemCount()))
                if row.isExpanded()
            }
        self._detail_key = key
        self.detail_title.setText(self.names[selected])
        self.detail_description.setText(goal.description if goal else "")
        _status_label(self.detail_state, goal)
        self.detail.clear()
        has_details = goal is not None and not goal.status_only
        self.detail.setVisible(has_details or not is_seasonal(self.mode))
        self.collector_gallery.setVisible(selected == "kappa_container" and has_details)
        if not has_details:
            return
        status = self._section("completion", "Completion and progress")
        if selected == "kappa_container":
            collector = next(step for step in goal.stages if step.quest_id == goal.completion.quest_id)
            self.collector_gallery.set_rows(goal.mode, goal.hand_ins, collector.recorded_status)
            self._row(status, collector.name, _state_text(collector.state, collector.recorded_status),
                      quest_id=collector.quest_id)
        self._row(status, goal.completion.detail, STATE_LABELS[goal.completion.state])
        for subtotal in goal.subtotals:
            self._row(status, _subtotal_text(subtotal))

        if goal.actions:
            actions = self._section("actions", "Next actions")
            main_actions = actions
            for index, action in enumerate(goal.actions):
                if index == 4:
                    actions = self._row(main_actions, f"More actions · {len(goal.actions) - index}")
                self._row(actions, action.text, "Active" if action.quest_id and action.state == GoalState.IN_PROGRESS
                          else STATE_LABELS[action.state],
                          quest_id=action.quest_id if action.can_open_quest else None)
        if goal.unlock_checks:
            title = "Quest unlock requirements" if is_seasonal(goal.mode) else "Collector unlock requirements"
            unlocks = self._section("unlocks", title)
            for check in goal.unlock_checks:
                parent = self._row(unlocks, check.name, STATE_LABELS[check.state], detail=check.detail)
                self._row(parent, check.detail, quest_id=check.quest_id)
                if check.accepted_quest_statuses and isinstance(check.observed, str):
                    self._row(parent, f"Recorded quest status · {STATUS_LABELS.get(check.observed, check.observed)}")

        stages = self._section("stages", "Chapters" if selected == "escape_tarkov" else "Quest progression")
        names = {step.id: step.name for step in goal.stages}
        for index, step in enumerate(goal.stages):
            name = f"{index + 1}. {step.name}" if selected == "bigger_pockets" and index < 5 else step.name
            parent = self._row(stages, name, _state_text(step.state, step.recorded_status),
                               detail="\n".join(step.reasons))
            for reason in step.reasons:
                status = "Verify" if reason in step.uncertainties else ""
                for quest_id, quest_name in names.items():
                    if len(quest_id) == 24 and quest_id in reason:
                        reason = reason.replace(quest_id, quest_name)
                self._row(parent, reason, status)
            if step.all_of or step.any_of:
                for label, edges in (("Requires", step.all_of), ("One of", step.any_of)):
                    for edge in edges:
                        accepted = " or ".join(
                            STATUS_LABELS.get(s, "Completed" if s == "complete" else s)
                            for s in sorted(edge.statuses)
                        )
                        heading = f"{label} · {names.get(edge.quest_id, edge.quest_id)}"
                        self._row(parent, heading, accepted, quest_id=edge.quest_id)
            if step.catalog_present:
                self._row(parent, "Open quest details", quest_id=step.quest_id)

        if goal.hand_ins and selected != "kappa_container":
            self._show_hand_ins(goal)
        if goal.ending_routes:
            endings = self._section("endings", "Alternative endings")
            for route in goal.ending_routes:
                parent = self._row(endings, route.name + (" · Target" if route.selected else ""),
                                   STATE_LABELS[route.state], detail=route.detail)
                self._row(parent, route.detail)

        evidence = self._section("sources", "Sources and coverage")
        self._row(evidence, goal.progress_limit)
        sources = dict.fromkeys(source for record in (
            goal, goal.completion, *goal.stages, *goal.unlock_checks, *goal.hand_ins, *goal.ending_routes,
        ) for source in record.evidence.sources)
        for source in sources:
            self._row(evidence, source)
        if goal.evidence.audited_on:
            self._row(evidence, f"Audit snapshot · {goal.evidence.audited_on}")

    def _section(self, key, title):
        row = QTreeWidgetItem([title])
        row.setData(0, Qt.ItemDataRole.UserRole, key)
        row.setForeground(0, QColor("#bdd393"))
        self.detail.addTopLevelItem(row)
        defaults = {"completion", "actions", "stages"} if self.selected_id != "kappa_container" else {
            "completion", "actions",
        }
        if self.selected_id == "bigger_pockets":
            defaults.add("hand_ins")
        row.setExpanded(key in self._expanded_sections.get((self.mode, self.selected_id), defaults))
        return row

    def _show_hand_ins(self, goal):
        items = self._section("hand_ins", f"Hand-ins · {len(goal.hand_ins)}" if goal.hand_ins else "Hand-ins")
        for item in goal.hand_ins:
            _, separator, name = item.description.partition(": ")
            recorded = (f"Delivered {item.recorded_delivered}/{item.required}"
                        if item.recorded_delivered is not None else "Delivery unknown")
            requirement = f"Required · {item.required} · " + ("FIR" if item.found_in_raid else "FIR not required")
            owned = item.recorded_owned if item.recorded_owned is not None else "Unknown"
            fir = item.recorded_fir if item.recorded_fir is not None else "Unknown"
            inventory = f"Owned · {owned}    FIR owned · {fir}"
            parent = self._row(items, name if separator else item.description, recorded,
                               detail=f"{requirement}\n{inventory}")
            self._row(parent, requirement)
            self._row(parent, inventory)
            if goal.id == "bigger_pockets":
                parent.setExpanded(True)

    def _row(self, parent, title, status="", *, detail="", quest_id=None):
        row = QTreeWidgetItem(parent, [title, status])
        row.setToolTip(0, detail or title)
        row.setToolTip(1, status)
        if status in STATE_COLORS:
            row.setForeground(1, QColor(STATE_COLORS[status]))
            if status != "Unknown":
                font = self.detail.font()
                font.setBold(True)
                row.setFont(1, font)
        if quest_id in self.navigable:
            row.setForeground(0, QColor("#b2cee0"))
            row.setData(0, Qt.ItemDataRole.UserRole, quest_id)
            row.setToolTip(0, f"{title}\nOpen in My PMC Tasks")
        return row

    def _open_tree_quest(self, row, _column):
        quest_id = row.data(0, Qt.ItemDataRole.UserRole)
        if quest_id in self.navigable:
            self.open_quest(self.mode, quest_id)


class MainGoalsOverview(QWidget):
    """Reuse the visible snapshot and keep untracked goals out of Overview."""

    def __init__(self, open_goal, open_quest):
        super().__init__()
        self.open_quest = open_quest
        self._snapshot = None
        self.rows = {}
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(5)
        self.rules_notice = _label(RULES_UNAVAILABLE)
        column.addWidget(self.rules_notice)
        legacy_rules = main_goals_catalog_available()
        self.rules_notice.setVisible(not legacy_rules)
        self.invite = QPushButton("Choose goals to track")
        self.invite.clicked.connect(lambda: open_goal(None))
        column.addWidget(self.invite, 0, Qt.AlignmentFlag.AlignLeft)
        self.invite.setVisible(legacy_rules)
        for goal_id, name in (main_goal_names() if legacy_rules else GOAL_NAMES).items():
            wrapper = QWidget()
            row = QHBoxLayout(wrapper)
            row.setContentsMargins(0, 0, 0, 0)
            button = QPushButton(name)
            button.clicked.connect(lambda checked=False, key=goal_id: open_goal(key))
            row.addWidget(button)
            state = QLabel()
            row.addWidget(state)
            summary = _label()
            summary.setTextFormat(Qt.TextFormat.RichText)
            summary.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse
                                            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
            summary.linkActivated.connect(lambda qid, key=goal_id: self._open_action(key, qid))
            row.addWidget(summary, 1)
            self.rows[goal_id] = (wrapper, button, state, summary)
            wrapper.hide()
            column.addWidget(wrapper)

    def set_catalog_available(self, available):
        self.rules_notice.setVisible(not available)
        self.invite.setVisible(available and (self._snapshot is None or not self._snapshot[0]))

    def _open_action(self, goal_id, quest_id):
        goal = self._snapshot[1].get(goal_id)
        if goal is not None and quest_id in self._snapshot[2]:
            self.open_quest(goal.mode, quest_id)

    def set_snapshot(self, tracked, goals, navigable=frozenset()):
        key = (tracked, goals, navigable)
        if self._snapshot == key:
            return
        self._snapshot = key
        self.invite.setVisible(self.rules_notice.isHidden() and not tracked)
        for goal_id, (wrapper, _, state, summary) in self.rows.items():
            goal = goals.get(goal_id)
            wrapper.setVisible(goal_id in tracked)
            _status_label(state, goal)
            parts = [escape(goal.description if goal and goal.status_only else _card_summary(goal))]
            if goal and goal.actions:
                action = goal.actions[0]
                text = escape(action.text)
                if action.can_open_quest and action.quest_id in navigable:
                    text = f'<a style="color:#b2cee0" href="{escape(action.quest_id)}">{text}</a>'
                parts.append(text)
            summary.setText("<br>".join(filter(None, parts)))
