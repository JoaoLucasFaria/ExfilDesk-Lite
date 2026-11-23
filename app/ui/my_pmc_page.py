"""My PMC beta: manual profile and conservative quest progression browser.

Reads the existing quest cache and progress database. Does not alter the
schema, the underlying quest list, or the quest requirements snapshot.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from PySide6.QtCore import Qt, QSettings
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_progression import estimated_unlock_depth, immediate_prerequisites
from app.models.quest import name_of
from app.services.pmc_enriched import load_requirements
from app.services.traders import get_trader_name


ROOT = Path(__file__).resolve().parents[2]

STATE_ORDER = (
    ("potentially_available", "Potentially Available"),
    ("upcoming", "Upcoming Tasks"),
    ("needs_review", "Needs Review"),
    ("completed", "Completed Tasks"),
    ("faction_locked", "Faction Locked"),
)


class MyPMCPage(QWidget):
    """Read-only requirements evaluation with manual completion tracking."""

    def __init__(self, progress, cache, global_mode_combo, on_progress_changed=None):
        super().__init__()
        self.progress = progress
        self.cache = cache
        self.global_mode_combo = global_mode_combo
        self.on_progress_changed = on_progress_changed
        self.settings = QSettings(
            str(ROOT / "config" / "preferences.ini"),
            QSettings.Format.IniFormat,
        )
        self.tasks_by_id = {}
        self._completed_ids = set()
        self.evaluations = {}
        self._selected_quest_id = None
        self._rows_by_state = {state: [] for state, _ in STATE_ORDER}
        self._tables = {}
        self._build_ui()
        self.global_mode_combo.currentIndexChanged.connect(self._global_mode_changed)
        self._global_mode_changed()

    def _build_ui(self):
        self.setObjectName("MyPMCPage")
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(11)

        heading = QLabel("MY PMC")
        heading.setStyleSheet("font-size: 26px; font-weight: bold; color: #bdd393;")
        root.addWidget(heading)

        intro = QLabel("Your quest progression. All tracking is manual; availability is an estimate.")
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #9babad;")
        root.addWidget(intro)

        profile = QFrame()
        profile.setObjectName("PMCProfile")
        profile.setStyleSheet("""
            QFrame#PMCProfile {background: #202c2d; border: 1px solid #405348; border-radius: 8px;}
        """)
        profile_row = QHBoxLayout(profile)
        profile_row.setContentsMargins(14, 10, 14, 10)
        profile_row.setSpacing(9)

        profile_row.addWidget(QLabel("MODE"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("PvP", "regular")
        self.mode_combo.addItem("PvE", "pve")
        profile_row.addWidget(self.mode_combo)

        profile_row.addWidget(QLabel("FACTION"))
        self.faction_combo = QComboBox()
        self.faction_combo.addItems(["USEC", "BEAR"])
        profile_row.addWidget(self.faction_combo)

        profile_row.addWidget(QLabel("PMC LEVEL"))
        self.level_spin = QSpinBox()
        self.level_spin.setRange(1, 79)
        self.level_spin.setFixedWidth(80)
        profile_row.addWidget(self.level_spin)

        refresh_button = QPushButton("Recalculate")
        refresh_button.clicked.connect(self.refresh)
        profile_row.addWidget(refresh_button)
        root.addWidget(profile)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #c3a979;")
        root.addWidget(self.status)

        summaries = QHBoxLayout()
        self.count_labels = {}
        for state, label in STATE_ORDER:
            frame = QFrame()
            frame.setStyleSheet("""
                QFrame {background: #1e292d; border: 1px solid #405348; border-radius: 7px;}
            """)
            group = QVBoxLayout(frame)
            group.setContentsMargins(8, 8, 8, 8)
            count = QLabel("—")
            count.setAlignment(Qt.AlignmentFlag.AlignCenter)
            count.setStyleSheet("font-size: 22px; font-weight: bold; color: #bdd393; border: none;")
            caption = QLabel(label)
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            caption.setWordWrap(True)
            caption.setStyleSheet("font-size: 11px; color: #b8c6c6; border: none;")
            group.addWidget(count)
            group.addWidget(caption)
            self.count_labels[state] = count
            summaries.addWidget(frame, 1)
        root.addLayout(summaries)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a quest in the selected category...")
        self.search.textChanged.connect(self._render_rows)
        root.addWidget(self.search)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.tabs = QTabWidget()
        for state, title in STATE_ORDER:
            table = QTableWidget(0, 2)
            table.setHorizontalHeaderLabels(["Quest", "Known requirements / notes"])
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.verticalHeader().hide()
            table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
            table.setColumnWidth(1, 245)
            table.setAlternatingRowColors(True)
            table.itemSelectionChanged.connect(
                lambda table=table, state=state: self._selection_changed(table, state)
            )
            self._tables[state] = table
            self.tabs.addTab(table, title)
        self.tabs.currentChanged.connect(self._category_changed)
        splitter.addWidget(self.tabs)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(5, 0, 0, 0)
        right_layout.setSpacing(7)
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.setHtml("<p>Select a quest to see what is known about its unlock conditions.</p>")
        right_layout.addWidget(self.details, 1)
        self.completion_button = QPushButton("Mark Completed")
        self.completion_button.setEnabled(False)
        self.completion_button.clicked.connect(self._toggle_completed)
        right_layout.addWidget(self.completion_button)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([570, 360])
        root.addWidget(splitter, 1)

        small_print = QLabel(
            "Upcoming is ordered by estimated distance through known prerequisite chains "
            "and level gates, not a guaranteed in-game unlock order. "
            "Trader loyalty and alternate paths may need manual confirmation."
        )
        small_print.setWordWrap(True)
        small_print.setStyleSheet("color: #8da1a3; font-size: 11px;")
        root.addWidget(small_print)

        self.mode_combo.currentIndexChanged.connect(self._user_mode_changed)
        self.level_spin.valueChanged.connect(self._profile_changed)
        self.faction_combo.currentIndexChanged.connect(self._profile_changed)

    def _mode(self):
        return self.global_mode_combo.currentData() or "regular"

    def _global_mode_changed(self, *_):
        mode = self._mode()
        index = self.mode_combo.findData(mode)
        before = self.mode_combo.blockSignals(True)
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)
        self.mode_combo.blockSignals(before)
        self._load_profile(mode)
        self.refresh()

    def _user_mode_changed(self, *_):
        target = self.mode_combo.currentData()
        index = self.global_mode_combo.findData(target)
        if index < 0:
            return
        if index != self.global_mode_combo.currentIndex():
            # Existing Quests/Home/Items mode remains the single source of truth.
            self.global_mode_combo.setCurrentIndex(index)
        else:
            self._global_mode_changed()

    def _load_profile(self, mode):
        faction = str(self.settings.value(f"pmc/{mode}/faction", "USEC"))
        level_raw = self.settings.value(f"pmc/{mode}/level", 1)
        try:
            level = max(1, min(79, int(level_raw)))
        except (ValueError, TypeError):
            level = 1
        for widget in (self.faction_combo, self.level_spin):
            widget.blockSignals(True)
        self.faction_combo.setCurrentText(faction if faction in ("USEC", "BEAR") else "USEC")
        self.level_spin.setValue(level)
        for widget in (self.faction_combo, self.level_spin):
            widget.blockSignals(False)

    def _profile_changed(self, *_):
        mode = self._mode()
        self.settings.setValue(f"pmc/{mode}/faction", self.faction_combo.currentText())
        self.settings.setValue(f"pmc/{mode}/level", self.level_spin.value())
        self.settings.sync()
        self.refresh()

    @staticmethod
    def _minimum_level(task):
        value = task.get("minPlayerLevel")
        return value if isinstance(value, (int, float)) and value > 0 else 1

    def refresh(self):
        """Read-only evaluation; the completion button is the only writer."""
        mode = self._mode()
        tasks = self.cache.load_tasks(mode) or []
        if not tasks:
            self._show_empty("Quest cache unavailable for this mode. Open Quests to download it.")
            return
        try:
            enriched = load_requirements()
        except (OSError, ValueError, TypeError) as exc:
            self._show_empty(f"Supplemental quest cache could not be loaded: {exc}")
            return
        if not enriched:
            self._show_empty("Supplemental cache missing. Run: python -m app.services.pmc_enriched")
            return
        try:
            completed = self.progress.get_completed_quest_ids(mode)
            evaluations = evaluate_quests(
                tasks, completed, self.level_spin.value(),
                self.faction_combo.currentText(), enriched,
            )
        except (ValueError, OSError) as exc:
            self._show_empty(f"Could not evaluate PMC progress: {exc}")
            return
        self.tasks_by_id = {
            str(task["id"]): task
            for task in tasks if isinstance(task, dict) and task.get("id")
        }
        self._completed_ids = set(completed)
        self.evaluations = evaluations
        self._rows_by_state = {state: [] for state, _ in STATE_ORDER}
        for quest_id, entry in evaluations.items():
            if entry.state in self._rows_by_state:
                self._rows_by_state[entry.state].append(entry)
        for state, _ in STATE_ORDER:
            self._rows_by_state[state].sort(key=self._sort_key)
            self.count_labels[state].setText(str(len(self._rows_by_state[state])))
        self.status.setText(
            f"{len(evaluations)} quests evaluated • {len(enriched)} supplemental records loaded • "
            "Potentially Available does not mean confirmed unlocked."
        )
        self._render_rows()

    def _show_empty(self, message):
        self.tasks_by_id = {}
        self._completed_ids = set()
        self.evaluations = {}
        self._rows_by_state = {state: [] for state, _ in STATE_ORDER}
        self.status.setText(message)
        for state, table in self._tables.items():
            self.count_labels[state].setText("0")
            table.setRowCount(0)
        self.details.setHtml("<p>Quest data not ready.</p>")
        self.completion_button.setEnabled(False)
        self._selected_quest_id = None

    def _sort_key(self, entry):
        task = self.tasks_by_id.get(entry.quest_id, {})
        if entry.state == "upcoming":
            depth = estimated_unlock_depth(
                entry.quest_id, self.tasks_by_id, self._completed_ids
            )
            level_gap = max(0, self._minimum_level(task) - self.level_spin.value())
            # A known missing dependency or a level gate adds at least one
            # step. This estimates proximity, not a canonical quest order.
            steps = max(depth, 1 if level_gap else 0)
            return (steps, level_gap, len(entry.missing_quests), entry.name.casefold())
        return (self._minimum_level(task), entry.name.casefold())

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
        if entry.missing_quests:
            labels = [self._display_name(qid) for qid in entry.missing_quests]
            notes.insert(0, "Needs: " + ", ".join(labels))
        if entry.state == "upcoming":
            depth = estimated_unlock_depth(
                entry.quest_id, self.tasks_by_id, self._completed_ids
            )
            if depth:
                notes.insert(0, f"Known dependency depth: {depth}")
        return "; ".join(dict.fromkeys(notes)) or "No tracked blockers"

    def _prerequisite_tree(self, quest_id):
        """Render direct and nested requirements without guessing unlocks."""
        escape = lambda value: html.escape(str(value), quote=True)

        def render(current_id, visited, depth):
            task = self.tasks_by_id.get(current_id)
            if not task:
                return ""
            rows = immediate_prerequisites(task)
            if not rows:
                return ""
            if depth >= 5:
                return "<p><i>Additional prerequisite layers omitted.</i></p>"
            parts = ["<ul>"]
            for required_id, statuses in rows:
                name = escape(self._display_name(required_id))
                state = "Completed" if required_id in self._completed_ids else "Not completed"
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

    def _render_rows(self, *_):
        query = self.search.text().strip().casefold()
        current_id = self._selected_quest_id
        for state, table in self._tables.items():
            entries = [
                entry for entry in self._rows_by_state[state]
                if query in entry.name.casefold()
            ]
            table.blockSignals(True)
            table.setRowCount(len(entries))
            for row, entry in enumerate(entries):
                item = QTableWidgetItem(entry.name)
                item.setData(Qt.ItemDataRole.UserRole, entry.quest_id)
                table.setItem(row, 0, item)
                note_text = self._requirements_summary(entry)
                note_item = QTableWidgetItem(note_text)
                note_item.setToolTip(note_text)
                table.setItem(row, 1, note_item)
            table.blockSignals(False)
            if current_id:
                for row in range(table.rowCount()):
                    if table.item(row, 0).data(Qt.ItemDataRole.UserRole) == current_id:
                        table.selectRow(row)
                        break
        self._category_changed()

    def _category_changed(self, *_):
        table = self.tabs.currentWidget()
        self._selection_changed(table, STATE_ORDER[self.tabs.currentIndex()][0])

    def _selection_changed(self, table, state):
        if table is not self.tabs.currentWidget():
            return
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        self._selected_quest_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.completion_button.setEnabled(bool(self._selected_quest_id))
        if not self._selected_quest_id:
            self.details.setHtml("<p>Select a quest to view known requirements.</p>")
            return
        self.completion_button.setText("Mark Incomplete" if state == "completed" else "Mark Completed")
        self._show_quest_details(self._selected_quest_id)

    def _show_quest_details(self, quest_id):
        entry = self.evaluations.get(quest_id)
        task = self.tasks_by_id.get(quest_id, {})
        if not entry:
            return
        esc = lambda value: html.escape(str(value), quote=True)
        lines = [
            f"<h2>{esc(entry.name)}</h2>",
            f"<p><b>Trader:</b> {esc(get_trader_name(task.get('trader')))}</p>",
            f"<p><b>State:</b> {esc(entry.state.replace('_', ' ').title())}</p>",
            f"<p><b>Minimum level (base):</b> {esc(self._minimum_level(task))}</p>",
        ]
        if entry.reasons:
            lines.append("<h3>Known blockers / warnings</h3><ul>")
            lines.extend(
                f"<li>{esc(self._readable_reason(reason))}</li>"
                for reason in entry.reasons
            )
            lines.append("</ul>")
        if entry.missing_quests:
            lines.append("<h3>Uncompleted prerequisites</h3><ul>")
            for required in entry.missing_quests:
                lines.append(f"<li>{esc(self._display_name(required))}</li>")
            lines.append("</ul>")
        tree = self._prerequisite_tree(quest_id)
        if tree:
            lines.append("<h3>Known prerequisite chain</h3>")
            lines.append(tree)
        if entry.state == "upcoming":
            depth = estimated_unlock_depth(
                quest_id, self.tasks_by_id, self._completed_ids
            )
            lines.append(
                f"<p><b>Estimated unfinished prerequisite layers:</b> {depth}</p>"
            )
        lines.append(
            "<p><i>Only known conditions are evaluated. Prerequisite chains "
            "can branch or require active/failed states; levels, trader loyalty "
            "and patch changes may require checking in-game.</i></p>"
        )
        self.details.setHtml("".join(lines))

    def _toggle_completed(self):
        quest_id = self._selected_quest_id
        if not quest_id:
            return
        mode = self._mode()
        was_completed = self.progress.get_state(mode, quest_id)["completed"]
        self.progress.set_completed(mode, quest_id, not was_completed)
        self._selected_quest_id = None
        if callable(self.on_progress_changed):
            self.on_progress_changed()
        self.refresh()
        if not was_completed:
            self.tabs.setCurrentIndex(3)  # Completed Tasks
        else:
            self.tabs.setCurrentIndex(0)
