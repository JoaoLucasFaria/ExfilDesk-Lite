"""Read-only PMC requirements for the item selected in Flea Market."""

from html import escape
import sqlite3

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from app.services.pmc_item_usage_index import usage_horizon


QUEST_STATES = {"active": "Active", "potentially_available": "Available", "upcoming": "Upcoming"}
INCOMPLETE = {
    "missing_objectives", "invalid_objective_record", "conflicting_quest_records",
    "invalid_item_id", "missing_item_options", "intermediate_upgrade_missing",
}


class PmcItemUsagePanel(QWidget):
    source_requested = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        self._pmc = None
        self._mode = None
        self._item_id = None
        self._future = None
        self._report = None
        self._inputs = None
        self._incomplete = False
        self._unavailable = False
        self._links = []
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._request)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        heading = QLabel("<b>My PMC — Item Usage</b>")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.RichText)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.details.setOpenExternalLinks(False)
        self.details.setWordWrap(True)
        self.details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.details.linkActivated.connect(self._open_source)
        layout.addWidget(self.details)
        self._render()

    def bind(self, pmc):
        self._pmc = pmc
        pmc.usage_inputs_changed.connect(self._invalidate)
        pmc.item_usage.ready.connect(self._finished, Qt.ConnectionType.QueuedConnection)

    def showEvent(self, event):
        super().showEvent(event)
        self._invalidate(self._mode)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def set_item(self, mode, item_id):
        if mode == self._mode and item_id == self._item_id:
            return
        changed_mode = mode != self._mode
        self._mode, self._item_id = mode, item_id
        if changed_mode:
            self._invalidate(mode)
        elif self._future is None and not self._unavailable and self._pmc is not None and self.isVisible() and item_id:
            self._timer.start()
        self._render()

    def _invalidate(self, mode):
        if mode != self._mode:
            return
        self._future = self._report = self._inputs = None
        self._unavailable = False
        if self.isVisible() and self._pmc is not None:
            self._timer.start()
        self._render()

    def _request(self):
        if not self.isVisible() or self._pmc is None or self._item_id is None:
            return
        try:
            inputs = self._pmc.needed_item_inputs()
        except (sqlite3.Error, OSError, ValueError):
            self._unavailable = True
            self._render()
            return
        if inputs.profile.mode != self._mode:
            return
        self._inputs = inputs
        self._future = self._pmc.item_usage.request(inputs)
        if self._future.done():
            self._finished(self._mode, self._future)

    def _finished(self, mode, future):
        if (mode != self._mode or future is not self._future or
                not self._pmc.item_usage.is_current(mode, future)):
            return
        if future.cancelled() or future.exception() is not None:
            self._unavailable = True
            self._render()
            return
        self._report = future.result()
        self._incomplete = any(issue.code in INCOMPLETE for issue in self._report.issues)
        self._render()

    def _render(self):
        self._links = []
        if self._item_id is None:
            self.details.setText("Select an item to see its known uses.")
            return
        if self._report is None:
            self.details.setText("PMC requirements unavailable." if self._unavailable or self._pmc is None
                                 else "Loading PMC requirements…")
            return

        rows = self._report.by_item.get(self._item_id.lower(), ())
        quest_available = bool(self._inputs.tasks)
        hideout_available = bool(self._inputs.stations)
        parts = []
        if quest_available and hideout_available and not any(usage_horizon(row) != "Verify" for row in rows):
            parts.append("<p>No known pending quest or hideout requirements.</p>")

        for kind, title, available in (
            ("quest", "Quest Requirements", quest_available),
            ("hideout", "Hideout Requirements", hideout_available),
        ):
            group = [row for row in rows if row.source.source_type == kind]
            if not available:
                parts.append(f"<p><b>{title}</b><br>Catalog unavailable.</p>")
            elif group:
                parts.append(f"<p><b>{title}</b></p>")
                for horizon in ("Current", "Future", "Verify"):
                    selected = [row for row in group if usage_horizon(row) == horizon]
                    if selected:
                        parts.append(f"<p><b>{horizon}</b><br>" + "<br>".join(
                            self._source_line(row) for row in selected
                        ) + "</p>")
            elif not quest_available or not hideout_available or rows:
                parts.append(f"<p><b>{title}</b><br>No known pending requirements.</p>")

        if self._incomplete or (quest_available and not self._inputs.supplemental):
            parts.append("<p><small>Catalog coverage is incomplete. Some requirements may be unknown.</small></p>")
        if rows:
            parts.append("<p><small>Required quantities describe each activity. Owned quantity is not shown here.</small></p>")
        self.details.setText("".join(parts))

    def _source_line(self, need):
        source = need.source
        link = len(self._links)
        self._links.append((source.source_type, source.source_id))
        label = source.name
        status = QUEST_STATES.get(source.availability, "Verify availability")
        if source.source_type == "hideout":
            label = f"{label} · Level {source.upgrade_level}"
            status = {None: "Upgrade order unverified", 1: "Next upgrade"}.get(
                source.upgrade_steps, "Later upgrade"
            )
            if source.availability == "blocked":
                status += " · Blocked"
        quantity = f"Required {need.required:,}" if need.required is not None else "Quantity unknown"
        if need.choice_id:
            quantity += " across accepted options"
        fir = {True: "Required", False: "Not required", None: "Unknown"}[need.found_in_raid]
        summary = f'{status} · {quantity} · FIR: {fir}'
        reason = next(iter(source.blockers or source.verify), "")
        if not reason and usage_horizon(need) == "Verify":
            reason = "Conditional or incomplete requirement."
        return (f'<a href="{link}">{escape(label)}</a> · {escape(summary)}'
                + (f"<br><small>{escape(reason)}</small>" if reason else ""))

    def _open_source(self, link):
        if link.isascii() and link.isdecimal() and len(link) <= len(str(len(self._links))) and int(link) < len(self._links):
            kind, source_id = self._links[int(link)]
            self.source_requested.emit(self._mode, kind, source_id)
