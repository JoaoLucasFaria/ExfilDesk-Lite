"""Manual Seasonal quest tracking with the existing story progress store."""

from PySide6.QtCore import QSettings, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.models.seasonal_questline import seasonal_questline
from app.models.story_catalog import read_story_progress, write_story_progress
from app.ui.scroll_safe_controls import ScrollSafeComboBox


class SeasonalQuestTracker(QWidget):
    progress_changed = Signal()

    def __init__(self, profile, mode, level):
        super().__init__()
        self.profile = profile
        self.mode = mode
        self.level = level
        self.catalog = None
        self._done = set()
        self._choices = {}
        self._writable = False
        self._rendered_quest = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.progress = self._label("pmcProgress")
        self.recommendation = self._label("pmcLead")
        self.route = ScrollSafeComboBox()
        self.route.currentIndexChanged.connect(self._record_route)
        self.quest = ScrollSafeComboBox()
        self.quest.setAccessibleName("Seasonal quest")
        self.quest.currentIndexChanged.connect(self._show_quest)

        self.detail = QFrame()
        self.detail.setProperty("role", "card")
        details = QVBoxLayout(self.detail)
        self.title = self._label("sectionTitle")
        self.requirements = self._label("pmcContext")
        self.objective_progress = self._label("pmcProgress")
        self.accept = QCheckBox("Quest accepted in game")
        self.accept.clicked.connect(self._accept)
        self.confirm = QCheckBox("Quest completed in game")
        self.confirm.clicked.connect(self._confirm)
        self.objectives = QVBoxLayout()
        self.note = self._label("muted")
        self.offer = self._label("pmcContext")
        for widget in (self.title, self.requirements, self.objective_progress):
            details.addWidget(widget)
        details.addLayout(self.objectives)
        for widget in (self.accept, self.confirm, self.note, self.offer):
            details.addWidget(widget)
        self.references = self._label("muted")
        self.references.setTextFormat(Qt.TextFormat.RichText)
        self.references.setOpenExternalLinks(True)
        self.notice = self._label("warning")
        for widget in (self.progress, self.recommendation, self.route, self.quest, self.detail,
                       self.notice, self.references):
            layout.addWidget(widget)
        self._checks = {}

    @staticmethod
    def _label(role):
        label = QLabel()
        label.setProperty("role", role)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    def refresh(self):
        mode = self.mode()
        catalog = seasonal_questline(mode)
        if catalog is not self.catalog:
            self.catalog = catalog
            with QSignalBlocker(self.quest), QSignalBlocker(self.route):
                self.quest.clear()
                self.route.clear()
                if catalog:
                    self.route.setAccessibleName(catalog.route_prompt)
                    self.route.addItem(f"{catalog.route_prompt} (unrecorded)", "")
                    for value, title in catalog.route_options:
                        self.route.addItem(title, value)
                    for quest in catalog.quests.values():
                        self.quest.addItem(quest.title, quest.key)

        if not catalog:
            return
        try:
            self._done, self._choices = read_story_progress(self.profile, mode)
            self._writable = self.profile.status() == QSettings.Status.NoError
        except (TypeError, ValueError, RecursionError):
            self._done, self._choices, self._writable = set(), {}, False

        with QSignalBlocker(self.route):
            index = self.route.findData(self._choices.get(catalog.route_key, ""))
            self.route.setCurrentIndex(max(index, 0))
        self.route.setVisible(bool(catalog.route_options))
        self.route.setEnabled(self._writable)
        self.notice.setText("" if self._writable else "Seasonal progress could not be read or saved.")
        self.notice.setVisible(bool(self.notice.text()))
        self.references.setText(f'{catalog.revision} · <a href="{catalog.source}">Questline references</a>')
        quests = catalog.quests.values()
        count = sum(quest.completion_key in self._done for quest in quests)
        self.progress.setText(f"{count} quests confirmed · {len(catalog.quests)} catalogued entries across all routes")
        candidate = catalog.next_quest(self._done, self._choices, self.level()) if self._writable else None
        self.recommendation.setText(f"Next known quest · {candidate.title}" if candidate else
                                    "No next quest verified from the recorded progress. Check your route in game.")
        self._show_quest()

    def _show_quest(self, *_):
        if not self.catalog or self.quest.currentData() is None:
            return
        quest = self.catalog.quests[self.quest.currentData()]
        if quest is not self._rendered_quest:
            while self.objectives.count():
                widget = self.objectives.takeAt(0).widget()
                widget.hide()
                widget.deleteLater()
            self._checks = {}
            for step, text in quest.objectives:
                key = quest.progress_key(step)
                frame = QFrame()
                frame.setProperty("role", "checklistRow")
                row = QHBoxLayout(frame)
                row.setContentsMargins(9, 5, 9, 5)
                check = QCheckBox()
                check.setAccessibleName(text)
                check.clicked.connect(lambda checked, key=key: self._mark(key, checked))
                label = self._label("dashboardDetail")
                label.setText(text)
                row.addWidget(check)
                row.addWidget(label, 1)
                self.objectives.addWidget(frame)
                self._checks[key] = check
            self._rendered_quest = quest

        confirmed = quest.completion_key in self._done
        self.title.setText(f"{quest.title} · {quest.trader}" + (" · Side quest" if quest.side else ""))
        requirements = [self.catalog.quests[key].title for key in quest.after]
        if quest.after_any:
            requirements.append(" or ".join(self.catalog.quests[key].title for key in quest.after_any))
        if quest.after_accepting:
            requirements.append(f"Accept {self.catalog.quests[quest.after_accepting].title}")
        if quest.level:
            requirements.append(f"PMC level {quest.level}")
        pending = self.catalog.pending_requirements(quest, self._done, self._choices, self.level())
        lines = [f"Known prerequisites: {', '.join(requirements)}"] if requirements else []
        if pending:
            lines.append(f"Still unrecorded: {', '.join(pending)}")
        if quest.route:
            lines.append(f"{self.catalog.route_prompt}: {quest.trader}")
        self.requirements.setText("\n".join(lines))
        self.requirements.setVisible(bool(lines))
        for key, check in self._checks.items():
            check.setChecked(key in self._done)
            check.setEnabled(self._writable)
        self.accept.setVisible(True)
        self.accept.setChecked(confirmed or quest.acceptance_key in self._done)
        self.accept.setEnabled(self._writable and not confirmed)
        self.confirm.setChecked(confirmed)
        self.confirm.setEnabled(self._writable)
        count = sum(key in self._done for key in self._checks)
        self.objective_progress.setText(f"{count}/{len(self._checks)} tracked objectives"
                                        if self._checks else "Current objectives unverified")
        failed = quest.progress_key("failed") in self._done
        self.note.setText("Recorded status: Failed. " + quest.note if failed else quest.note)
        self.note.setVisible(bool(self.note.text()))
        self.offer.setText(
            f"Seasonal account offer · {quest.offer}\n"
            "Check the account unlock and trader availability in game. Acquisition is separate."
            if quest.offer else ""
        )
        self.offer.setVisible(bool(quest.offer))

    def _accept(self, checked):
        quest = self.catalog.quests[self.quest.currentData()]
        self._mark(quest.acceptance_key, checked, quest.progress_key("failed"))

    def _confirm(self, checked):
        quest = self.catalog.quests[self.quest.currentData()]
        self._mark(quest.completion_key, checked, quest.progress_key("failed"))

    def _mark(self, key, checked, failed_key=None):
        done = self._done | {key} if checked else self._done - {key}
        if checked and failed_key:
            done.discard(failed_key)
        self._save(done, self._choices)

    def _record_route(self, *_):
        choices = self._choices.copy()
        route = self.route.currentData()
        if route:
            choices[self.catalog.route_key] = route
        elif self.catalog:
            choices.pop(self.catalog.route_key, None)
        self._save(self._done, choices)

    def _save(self, done, choices):
        if not self._writable or self.catalog is not seasonal_questline(self.mode()):
            return
        write_story_progress(self.profile, self.mode(), done, choices)
        self.refresh()
        if self._writable:
            self.progress_changed.emit()
