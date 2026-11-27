"""Manual chapter objectives, branches, and coverage details."""

import json

from PySide6.QtCore import QSettings, QSignalBlocker, Qt
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.models.story_catalog import (
    C1_OBJECTIVE, CHAPTERS, DECISIONS, OBJECTIVES, STORY_PROGRESS_FIELD,
    active_objectives, blocked, load_progress, next_objective,
)

EMPTY_PROGRESS = '{"done":[],"choices":{}}'


class StoryChecklist(QWidget):
    def __init__(self, profile, mode, boreas_checkbox):
        super().__init__()
        self.profile = profile
        self.mode = mode
        self.boreas_checkbox = boreas_checkbox
        self.boreas_checkbox.setParent(self)
        self.boreas_checkbox.hide()
        self._chapter = None
        self._signature = None
        self._rows = {}
        self._done = set()
        self._choices = {}
        self._writable = True
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.summary = self._label("sectionTitle")
        self.progress_caption = self._label("pmcProgress")
        self.guidance = self._label("pmcContext")
        self.next_caption = self._label("pmcLead")
        self.notice = self._label("status")
        self.gaps = self._label("muted")
        overview = QFrame()
        overview.setProperty("role", "card")
        header = QVBoxLayout(overview)
        header.setContentsMargins(11, 8, 11, 8)
        for widget in (self.summary, self.progress_caption, self.guidance, self.next_caption, self.notice, self.gaps):
            header.addWidget(widget)
        self.references = self._label("muted")
        self.references.setTextFormat(Qt.TextFormat.RichText)
        self.references.setOpenExternalLinks(True)
        header.addWidget(self.references)
        root.addWidget(overview)
        self.content = QVBoxLayout()
        root.addLayout(self.content)
        boreas_checkbox.toggled.connect(self.refresh)

    @staticmethod
    def _label(role, text=""):
        label = QLabel(text)
        label.setProperty("role", role)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    def show_chapter(self, chapter_id):
        self._chapter = CHAPTERS[chapter_id]
        self.refresh()

    def _key(self):
        return f"pmc/{self.mode()}/{STORY_PROGRESS_FIELD}"

    def _save(self, done, choices):
        if self._writable:
            self.profile.setValue(self._key(), json.dumps({"done": sorted(done), "choices": choices}))
            self.profile.sync()
        self.refresh()

    def _mark(self, key, checked):
        done = self._done.copy()
        if checked:
            done.add(key)
        else:
            done.discard(key)
        self._save(done, self._choices)

    def _choose(self, key, value):
        choices = self._choices.copy()
        if value:
            choices[key] = value
        else:
            choices.pop(key, None)
        self._save(self._done, choices)

    def refresh(self):
        chapter = self._chapter
        if chapter is None:
            return
        try:
            self._done, self._choices = load_progress(self.profile.value(self._key(), EMPTY_PROGRESS))
            self._done.discard(C1_OBJECTIVE)
            self._writable = self.profile.status() == QSettings.Status.NoError
        except (ValueError, TypeError, RecursionError):
            self._done, self._choices, self._writable = set(), {}, False
        done = self._done | ({C1_OBJECTIVE} if self.boreas_checkbox.isChecked() else set())
        active = active_objectives(chapter, self._choices)
        required = [obj for obj in active if not obj.optional]
        next_step = next_objective(chapter, done, self._choices)
        needs_choice = any(self._choices.get(obj.decision) not in dict(DECISIONS[obj.decision].options)
                           for obj in chapter.objectives if obj.decision)
        finished = sum(obj.key in done for obj in required)

        if not chapter.objectives:
            state = "Unavailable"
        elif needs_choice and next_step is None:
            state = "Decision pending"
        elif required and not needs_choice and finished == len(required):
            state = "Checklist complete"
        else:
            state = "In progress" if any(obj.key in done for obj in active) else "Not started"
        self.summary.setText(f"{chapter.title} \u00b7 {chapter.coverage}")
        self.progress_caption.setText(f"{finished}/{len(required)} required \u00b7 {state}")
        self.guidance.setText(chapter.entry)
        self.next_caption.setText(
            "Next tracked objective: " + next_step.description if next_step
            else "All applicable tracked requirements marked." if required and not needs_choice and finished == len(required)
            else "No tracked objective is currently available."
        )
        message = ("Record the applicable decision to show its branch." if needs_choice else "")
        if needs_choice and chapter.id == "boreas":
            message = "Record the armored-case decision in Falling Skies to show the corresponding Boreas step."
        self.notice.setText(message if self._writable else "Story progress is unreadable or could not be saved.")
        self.notice.setVisible(bool(self.notice.text()))
        self.gaps.setText(chapter.gaps)
        links = " · ".join(f'<a href="{url}">{"Aquapado" if i == 0 else url.split("/")[2]}</a>'
                           for i, url in enumerate(chapter.sources))
        self.references.setText(f"{links} · {chapter.revision}")

        signature = (chapter.id, self.mode(), tuple(sorted(self._choices.items())))
        if signature != self._signature:
            self._rebuild(chapter, active)
            self._signature = signature
        for obj in active:
            checkbox, status = self._rows[obj.key]
            checked = obj.key in done
            waiting = blocked(obj, done)
            with QSignalBlocker(checkbox):
                checkbox.setChecked(checked)
                checkbox.setEnabled(self._writable and (checked or not waiting))
            status.setText("Completed" if checked else "Future" if waiting
                           else "Next" if obj is next_step else "Optional" if obj.optional else "Available")
            tone = "positive" if checked or obj is next_step else "muted"
            frame = checkbox.parentWidget()
            state = "next" if obj is next_step else "future" if waiting else ""
            if frame.property("rowState") != state or status.property("role") != tone:
                frame.setProperty("rowState", state)
                status.setProperty("role", tone)
                for widget in (frame, *frame.findChildren(QLabel)):
                    widget.style().unpolish(widget)
                    widget.style().polish(widget)


    def _rebuild(self, chapter, active):
        self.boreas_checkbox.setParent(self)
        self.boreas_checkbox.hide()
        while self.content.count():
            widget = self.content.takeAt(0).widget()
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        self._rows.clear()
        if chapter.decisions:
            self.content.addWidget(self._label("sectionTitle", "Decisions"))
        for decision in chapter.decisions:
            self.content.addWidget(self._label("sectionTitle", decision.prompt))
            choice = QComboBox()
            choice.setAccessibleName(decision.prompt)
            choice.addItem("Not recorded", "")
            for key, label in decision.options:
                choice.addItem(label, key)
            choice.setCurrentIndex(max(0, choice.findData(self._choices.get(decision.key, ""))))
            choice.setEnabled(self._writable)
            choice.currentIndexChanged.connect(
                lambda _index, box=choice, key=decision.key: self._choose(key, box.currentData())
            )
            self.content.addWidget(choice)
            self.content.addWidget(self._label("muted", decision.consequence))

        if active:
            self.content.addWidget(self._label("sectionTitle", "Objectives"))
        for obj in active:
            frame = QFrame()
            frame.setProperty("role", "checklistRow")
            row = QHBoxLayout(frame)
            row.setContentsMargins(9, 5, 9, 5)
            checkbox = self.boreas_checkbox if obj.key == C1_OBJECTIVE else QCheckBox()
            checkbox.setText("")
            checkbox.setAccessibleName(obj.description)
            if checkbox is not self.boreas_checkbox:
                checkbox.toggled.connect(lambda checked, key=obj.key: self._mark(key, checked))
            row.addWidget(checkbox)
            checkbox.show()
            text = obj.description
            metadata = [value for value in (obj.location, obj.items) if value]
            if obj.optional:
                metadata.append("Optional")
            if obj.prerequisite:
                metadata.append("Requires: " + OBJECTIVES[obj.prerequisite].description)
            if obj.key == C1_OBJECTIVE:
                metadata.append("Unlocks four linked side tasks")
            if obj.decision:
                metadata.append(dict(DECISIONS[obj.decision].options)[obj.choice])
            if metadata:
                text += "\n" + " · ".join(metadata)
            row.addWidget(self._label("dashboardDetail", text), 1)
            status = self._label("status")
            row.addWidget(status)
            self._rows[obj.key] = checkbox, status
            self.content.addWidget(frame)
