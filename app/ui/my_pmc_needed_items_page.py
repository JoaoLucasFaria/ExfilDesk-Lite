"""Needed Items priorities, source details, and mode-aware manual inventory."""

from dataclasses import dataclass
from html import escape
import sqlite3

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QSplitter, QStyle, QTextBrowser,
    QVBoxLayout, QWidget,
)

from app.models.game_modes import mode_name
from app.models.pmc_item_inventory import item_shortage
from app.ui import desktop_theme as theme
from app.models.pmc_item_currency import CURRENCY_CODES
from app.models.pmc_item_priorities import ItemPriority, PRIORITIES, prioritize_item_needs
from app.models.pmc_item_verification import CONTEXT_REASONS, VERIFICATION_LABELS, primary_reason
from app.models.pmc_needed_items import CONSUMABLE_KINDS, consumable_totals
from app.ui.pmc_item_counts import ItemCountsEditor
from app.ui.pmc_priority_grid import CurrencySection, PRIORITY_NAMES, PrioritySection
from app.ui.scroll_safe_controls import ScrollSafeComboBox


KIND_LABELS = {
    "handover": "Delivery", "placement": "Placement", "marker": "Marker",
    "hideout_material": "Construction material", "acquisition": "Acquisition",
    "possession": "Possession", "equipment": "Equipment", "key": "Key",
    "quest_item": "Quest-specific item", "assembly": "Weapon assembly",
    "assembly_component": "Assembly component", "use": "Item use",
}
STATE_LABELS = {
    "active": "Active", "potentially_available": "Available", "upcoming": "Upcoming",
    "needs_review": "Verify", "met": "Ready", "blocked": "Blocked",
    "verify": "Verify",
}
ISSUE_LABELS = {
    "exclusive_quest_path": "This quest belongs to an exclusive path.",
    "item_alternative": "Acceptable item choices share one requirement.",
    "optional_objective": "This objective is optional.",
    "quest_unlock_unverified": "Quest access needs verification.",
    "station_level_unverified": "Record the station level to verify what remains.",
    "intermediate_upgrade_missing": "An intermediate upgrade is missing from the catalog.",
    "upgrade_requirements_unverified": "Verify the requirements for this upgrade.",
    "earlier_upgrade_unverified": "Verify the requirements of earlier upgrades.",
    "unverified_delivery_progress": "No uniquely matched delivery count was recorded.",
    "invalid_delivery_progress": "The recorded delivery count does not match this objective.",
    "unverified_objective_progress": "Remaining units cannot be verified from objective progress.",
    "ambiguous_duplicate_item": "The catalog repeats this item under the same objective ID.",
    "unknown_fir": "Found in Raid requirement is unknown.",
}


def shortage_text(shortage, conditional=False, empty="—"):
    if shortage.state == "exact":
        return f"{shortage.units:,}" + (f" ({shortage.fir_units:,} FIR)" if shortage.fir_units else "")
    if shortage.state == "none":
        return "Verify" if conditional else empty
    return "Verify" if shortage.state == "verify" else "Unknown"


def _amount(totals):
    units, fir = totals.remaining.exact, totals.remaining_fir.exact
    if units is None or fir is None:
        return "Verify"
    return f"{units:,}" + (f" ({fir:,} FIR)" if fir else "")


@dataclass(frozen=True)
class ItemRow:
    item_id: str
    name: str
    short_name: str
    plan: ItemPriority | None

    @property
    def section(self):
        if self.plan is None:
            return "recorded"
        if self.item_id in CURRENCY_CODES:
            return "currency"
        if self.plan.priority is not None:
            return self.plan.priority
        reasons = self.plan.verification_reasons
        if reasons and reasons <= CONTEXT_REASONS:
            return primary_reason(reasons)
        return None

    @property
    def fir_required(self):
        return bool(self.plan and self.plan.fir_required)


class MyPMCNeededItemsPage(QWidget):
    report_changed = Signal()
    counts_changed = Signal(str)

    def __init__(self, progress, build_report, catalog=None, thumbnails=None, short_names=None):
        super().__init__()
        self.progress = progress
        self.build_report = build_report
        self.catalog = catalog
        self.thumbnails = thumbnails
        self.short_names = short_names or dict
        self.overview = None
        self.mode = None
        self.rows = {}
        self.inventory = {}
        self._dirty = True
        self._report = None
        self._selected_id = None
        self._info = ""
        self._expanded_sources = set()
        self._catalog_mode = None
        self._catalog_key = None
        self._before_search = None
        self._refresh_timer = QTimer(self, singleShot=True)
        self._refresh_timer.timeout.connect(self._refresh)
        self._icons_timer = QTimer(self, singleShot=True)
        self._icons_timer.timeout.connect(self._load_visible_icons)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        toolbar = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Search items by name or ID…")
        self.search.setAccessibleName("Search items")
        toolbar.addWidget(self.search, 1)
        self.need_filter = ScrollSafeComboBox()
        self.need_filter.setAccessibleName("Filter by item need")
        self.need_filter.addItems(("All Needs", "P1 & P2", "Currency", "FIR required", "Missing",
                                   "Needs Verification", "Context & Equipment", "Recorded Counts"))
        toolbar.addWidget(self.need_filter)
        self.origin = ScrollSafeComboBox()
        self.origin.setAccessibleName("Filter by source")
        self.origin.addItems(("All sources", "Quest", "Hideout"))
        toolbar.addWidget(self.origin)
        root.addLayout(toolbar)
        self.reason_filter = ScrollSafeComboBox()
        self.reason_filter.setAccessibleName("Verification reason")
        self.reason_filter.addItem("All verification reasons")
        for code, label in VERIFICATION_LABELS.items():
            if code not in CONTEXT_REASONS:
                self.reason_filter.addItem(label, code)
        root.addWidget(self.reason_filter, 0, Qt.AlignmentFlag.AlignLeft)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setProperty("role", "muted")
        root.addWidget(self.summary)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        root.addWidget(self.splitter, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        sections_layout = QVBoxLayout(content)
        sections_layout.setContentsMargins(6, 6, 6, 6)
        sections_layout.setSpacing(0)
        self.placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        self.sections = {}
        self.currency = CurrencySection()
        self.currency.selected.connect(self._select)
        for priority in (*PRIORITIES, None, "context", "reusable", "recorded"):
            section = PrioritySection(priority, self.item_icon, self.inventory_for)
            section.selected.connect(self._select)
            section.contents_changed.connect(self._schedule_icons)
            section.page_turned.connect(lambda current=section: self.scroll.ensureWidgetVisible(current.heading))
            self.sections[priority] = section
            sections_layout.addWidget(section)
            if priority == 4:
                sections_layout.addWidget(self.currency)
        sections_layout.addStretch()
        self.scroll.setWidget(content)
        self.splitter.addWidget(self.scroll)

        pane = QFrame()
        pane.setProperty("role", "card")
        body = QVBoxLayout(pane)
        body.setContentsMargins(8, 8, 8, 8)
        header = QHBoxLayout()
        self.detail_icon = QLabel()
        self.detail_icon.setFixedSize(48, 48)
        header.addWidget(self.detail_icon)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.title.setProperty("role", "sectionTitle")
        headings = QVBoxLayout()
        headings.setSpacing(2)
        headings.addWidget(self.title)
        self.priority_title = QLabel()
        self.priority_title.setProperty("role", "positive")
        self.priority_reason = QLabel()
        self.priority_reason.setWordWrap(True)
        self.priority_reason.setProperty("role", "muted")
        headings.addWidget(self.priority_title)
        headings.addWidget(self.priority_reason)
        header.addLayout(headings, 1)
        body.addLayout(header)
        self.editor = ItemCountsEditor(self.save_counts)
        body.addWidget(self.editor)
        self.details = QTextBrowser()
        self.details.setOpenLinks(False)
        self.details.document().setDefaultStyleSheet(theme.PMC_DETAIL_CSS)
        self.details.anchorClicked.connect(self._toggle_source)
        body.addWidget(self.details, 1)
        self.splitter.addWidget(pane)
        self.splitter.setSizes((650, 330))

        self.search.textChanged.connect(self._change_filter)
        self.need_filter.currentIndexChanged.connect(self._change_filter)
        self.reason_filter.currentIndexChanged.connect(self._change_filter)
        self.origin.currentIndexChanged.connect(self._change_filter)
        self.scroll.verticalScrollBar().valueChanged.connect(self._schedule_icons)
        self.splitter.splitterMoved.connect(self._schedule_icons)
        if self.thumbnails is not None:
            self.thumbnails.updated.connect(self._repaint_icons)
            self.thumbnails.settled.connect(self._schedule_icons)
        self._filter()

    def inventory_for(self, item_id):
        return self.inventory.get(item_id)

    def _active_surface(self):
        return self.isVisible() or (self.overview is not None and self.overview.isVisible())

    def request_refresh(self):
        if self._active_surface():
            self._refresh_timer.start(0)

    def invalidate(self, mode=None):
        if mode is not None and mode != self.mode:
            self.mode = mode
            self._selected_id = None
            self.rows = {}
            self.inventory = {}
            self._report = None
            self._catalog_mode = None
            self._info = ""
            self._filter()
            self.report_changed.emit()
        self._dirty = True
        self.request_refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self._catalog_mode = None
        self._filter()
        self.request_refresh()
        self._schedule_icons()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        orientation = Qt.Orientation.Vertical if self.width() < 740 else Qt.Orientation.Horizontal
        if self.splitter.orientation() != orientation:
            self.splitter.setOrientation(orientation)
            self.splitter.setSizes((650, 330) if orientation == Qt.Orientation.Horizontal else (210, 270))
        self._schedule_icons()

    def _catalog_changed(self):
        self.invalidate()

    def _refresh(self):
        if not self._active_surface() or self.mode is None:
            return
        if self.catalog is not None:
            if self._catalog_mode != self.mode:
                self._catalog_mode = self.mode
                self.catalog.ensure(self.mode, self._catalog_changed)
            key = (self.mode, self.catalog.metadata(self.mode).get("revision"), self.catalog.status(self.mode))
            if key != self._catalog_key:
                self._catalog_key = key
                self._dirty = True
        if not self._dirty:
            return
        self._dirty = False
        try:
            report, names, notices = self.build_report()
            inventory = self.progress.get_item_inventory(self.mode)
            goals = self.progress.get_main_goals_selection(self.mode)
        except (sqlite3.Error, OSError, ValueError):
            self._report = None
            self.rows = {}
            self.inventory = {}
            self._info = "Could not load item needs or inventory. Reopen this tab to retry."
            self._dirty = True
        else:
            self._report = report
            self.inventory = inventory
            self._info = " ".join(notices)
            plans = prioritize_item_needs(report, goal_selection=goals)
            short_names = self.short_names()
            self.rows = {}
            for item_id in plans.keys() | inventory.keys():
                plan = plans.get(item_id)
                name = names.get(item_id) or (plan.sources[0].need.item_name if plan else f"Item {item_id}")
                short = short_names.get(item_id) or ("Unknown item" if name == f"Item {item_id}" else name)
                self.rows[item_id] = ItemRow(item_id, name, short, plan)
        if self.isVisible():
            self._filter()
        self.report_changed.emit()

    def sort_key(self, row, *, overview=False):
        plan = row.plan
        counts = self.inventory_for(row.item_id)
        rank = plan.priority if overview else 1
        shortage = item_shortage(counts, plan.for_priority(rank)) if rank and plan else None
        missing = bool(shortage and shortage.state == "exact" and shortage.units)
        fir = plan.for_priority(plan.priority).remaining_fir.minimum if plan and plan.priority else row.fir_required
        goal_preview = bool(overview and rank == 2 and plan.tracked_goals)
        return (not goal_preview, not missing, not fir, plan.distance if plan and plan.distance is not None else 999,
                row.name.casefold(), row.item_id)

    def _change_filter(self, *_):
        self._filter(reset_page=True)

    def _filter(self, *, reset_page=False):
        search = self.search.text().casefold().split()
        kind = self.need_filter.currentText()
        origin = self.origin.currentText()
        expanded = bool(search) or kind != "All Needs" or origin != "All sources"
        self.reason_filter.setVisible(kind == "Needs Verification")
        reason = self.reason_filter.currentData() if kind == "Needs Verification" else None
        if expanded and self._before_search is None:
            self._before_search = {key: section.heading.isChecked() for key, section in self.sections.items()}
        grouped = {key: [] for key in (*PRIORITIES, "currency", None, "context", "reusable", "recorded")}
        for row in self.rows.values():
            if (kind == "Recorded Counts") != (row.plan is None):
                continue
            if any(token not in f"{row.item_id} {row.name} {row.short_name}".casefold() for token in search):
                continue
            key = row.section
            if kind == "P1 & P2" and key not in (1, 2):
                continue
            if kind == "Currency" and key != "currency":
                continue
            if kind == "Context & Equipment" and key not in CONTEXT_REASONS:
                continue
            if row.plan:
                sources = [source for source in row.plan.sources
                           if origin == "All sources" or source.need.source.source_type == origin.lower()]
                if not sources or (kind == "FIR required" and not any(s.need.found_in_raid is True for s in sources)):
                    continue
                if kind == "Needs Verification":
                    codes = {code for source in sources for code in source.verification} - CONTEXT_REASONS
                    if not codes or (reason is not None and reason not in codes):
                        continue
                if kind == "Missing":
                    shortage = item_shortage(self.inventory_for(row.item_id), row.plan.known)
                    if shortage.state != "exact" or not shortage.units:
                        continue
            grouped[key].append(row)
        total = 0
        first = None
        matching = set()
        for key, rows in grouped.items():
            rows.sort(key=self.sort_key)
            total += len(rows)
            matching.update(row.item_id for row in rows)
            section = self.currency if key == "currency" else self.sections[key]
            section.set_rows(rows, reset_page=reset_page)
            show_empty = not search and (
                (kind == "All Needs" and key in PRIORITIES) or (kind == "P1 & P2" and key in (1, 2))
            )
            section.setVisible(show_empty or bool(rows))
            if expanded and rows and reset_page:
                section.heading.setChecked(True)
            elif not expanded and self._before_search is not None and key != "currency":
                section.heading.setChecked(self._before_search[key])
            if first is None and rows:
                first = rows[0].item_id
        if not expanded:
            self._before_search = None
        mode = mode_name(self.mode)
        label = "item" if total == 1 else "items"
        self.summary.setText(" · ".join(part for part in (mode, f"{total:,} {label}", self._info) if part))
        self._select(self._selected_id if self._selected_id in matching else first)
        self._schedule_icons()

    def open_priorities(self):
        with QSignalBlocker(self.search), QSignalBlocker(self.origin):
            self.search.clear()
            self.origin.setCurrentIndex(0)
        self.need_filter.setCurrentText("P1 & P2")
        self._filter(reset_page=True)

    def open_item(self, item_id):
        row = self.rows.get(item_id)
        if row is None:
            return
        with QSignalBlocker(self.search), QSignalBlocker(self.need_filter), QSignalBlocker(self.origin):
            self.search.clear()
            self.need_filter.setCurrentText("All Needs" if row.plan else "Recorded Counts")
            self.origin.setCurrentIndex(0)
        self._selected_id = item_id
        self._expanded_sources.clear()
        self._filter()
        section = self.currency if row.section == "currency" else self.sections[row.section]
        card = section.reveal(item_id)
        if card is not None:
            self.scroll.ensureWidgetVisible(card)

    def item_icon(self, item_id):
        if self.thumbnails is not None:
            icon = self.thumbnails.cached(item_id)
            if not icon.isNull():
                return icon
        return self.placeholder

    def _schedule_icons(self, *_):
        if self.thumbnails is not None and self.isVisible():
            self._icons_timer.start(0)

    def _load_visible_icons(self):
        if not self.isVisible() or self.thumbnails is None:
            return
        if self._selected_id:
            self.thumbnails.request(self._selected_id)
        for section in self.sections.values():
            for card in section.visible_cards(self.scroll.viewport()):
                self.thumbnails.request(card.item_id)
        self._repaint_icons()

    def _repaint_icons(self, *_):
        if not self.isVisible():
            return
        for section in self.sections.values():
            for card in section.visible_cards(self.scroll.viewport()):
                card.setIcon(self.item_icon(card.item_id))
        if self._selected_id:
            self.detail_icon.setPixmap(self.item_icon(self._selected_id).pixmap(QSize(48, 48)))

    def _select(self, item_id):
        if self._selected_id != item_id:
            self._expanded_sources.clear()
        self._selected_id = item_id
        for section in self.sections.values():
            section.set_selected(item_id)
        self.currency.set_selected(item_id)
        self._show_item(self.rows.get(item_id))
        self._schedule_icons()

    def _show_item(self, row):
        self.title.setText((row.short_name if row.name == f"Item {row.item_id}" else row.name)
                           if row else "Select an item")
        self.title.setToolTip(f"Item ID: {row.item_id}" if row else "")
        self.detail_icon.setVisible(row is not None)
        self.editor.setVisible(row is not None)
        self.editor.set_item(row.item_id if row else None, self.inventory_for(row.item_id) if row else None,
                             row.fir_required if row else False)
        plan = row.plan if row else None
        self.priority_title.setVisible(plan is not None)
        self.priority_reason.setVisible(plan is not None)
        if plan is not None:
            first = min((source for source in plan.sources if source.priority == plan.priority),
                        key=lambda source: source.distance or 0)
            label = PRIORITY_NAMES[row.section] if row.section in CONTEXT_REASONS else PRIORITY_NAMES[plan.priority]
            code = CURRENCY_CODES.get(row.item_id, "")
            self.priority_title.setText(f"{label} · {code}" if code else label)
            reason = first.reason
            if plan.tracked_goals and plan.priority == 2:
                reason = "P2 — Tracked Goal: " + ", ".join(plan.tracked_goals)
            self.priority_reason.setText(reason)
        if row:
            self.detail_icon.setPixmap(self.item_icon(row.item_id).pixmap(QSize(48, 48)))
        self._render_details(row)

    def _toggle_source(self, url):
        if url.scheme() != "source" or not url.path().isdigit():
            return
        index = int(url.path())
        if index in self._expanded_sources:
            self._expanded_sources.remove(index)
        else:
            self._expanded_sources.add(index)
        self._render_details(self.rows.get(self._selected_id), preserve_scroll=True)

    def _render_details(self, row, *, preserve_scroll=False):
        if row is None:
            self.details.setPlainText("Choose an item to see its sources and update your counts.")
            return
        entries = []
        plan = row.plan
        if plan is None:
            entries.append("<p>No pending needs in the loaded catalogs. You can edit or clear these counts.</p>")
        else:
            verified = plan.priority is not None
            counts = self.inventory_for(row.item_id)
            now, soon, future, long_term = plan.totals
            tracked = tuple(source for source in plan.sources if source.tracked_goals)
            if tracked:
                def horizon(rank):
                    return consumable_totals(source.need for source in plan.sources
                                             if (source.base_priority if source.tracked_goals else source.priority) == rank)

                soon, future, long_term = (horizon(rank) for rank in (2, 3, 4))
            goal_later = consumable_totals(source.need for source in tracked if source.base_priority is None)
            neutral = [source.need for source in plan.sources
                       if source.priority is None and source.need.kind in CONSUMABLE_KINDS]
            conditional_now = any(need.is_current for need in neutral)
            missing_now = shortage_text(item_shortage(counts, now), conditional_now, "0" if verified else "—")
            missing_total = shortage_text(item_shortage(counts, plan.known), bool(neutral))
            metrics = (
                ("Needed Now", _amount(now) if verified and not (conditional_now and not now.remaining.exact)
                 else "Verify" if conditional_now else "—"),
                ("Needed Soon", _amount(soon) if verified else "—"),
                ("Needed Later", (_amount(future) + " P3 · " + _amount(long_term) + " P4"
                                 + (f" · {_amount(goal_later)} goal-only" if goal_later.remaining.minimum else ""))
                 if verified else "—"),
                ("Total Known Need", _amount(plan.known) if verified else "Verify" if neutral else "—"),
                ("Missing Now", missing_now), ("Missing Total", missing_total),
            )
            entries.append("<p>" + "<br>".join(f"<b>{name}</b> &nbsp; {value}" for name, value in metrics) + "</p>")
            if neutral:
                entries.append("<p>Conditional sources are separate from the known totals.</p>")
            def source_group(entry):
                if entry.tracked_goals:
                    return "Tracked Goals · Future"
                if entry.priority == 1:
                    return "Active Quests" if entry.need.source.source_type == "quest" else "Ready Upgrades"
                if entry.priority == 2:
                    return "Needed Soon"
                if entry.priority is not None:
                    return "Future Needs"
                if entry.verification[0] in CONTEXT_REASONS:
                    return PRIORITY_NAMES[entry.verification[0]]
                return "Conditional / Verify"

            grouped = {}
            for index, entry in enumerate(plan.sources):
                grouped.setdefault(source_group(entry), []).append(self._source_line(entry, index))
            for title in ("Active Quests", "Ready Upgrades", "Needed Soon", "Tracked Goals · Future", "Future Needs",
                          "Conditional / Verify", "Objective Context", "Reusable Equipment"):
                lines = grouped.get(title, ())
                if lines:
                    entries.append(f"<h4>{title}</h4>" + "".join(lines))
        scrollbar = self.details.verticalScrollBar()
        position = scrollbar.value()
        self.details.setHtml("".join(entries))
        if preserve_scroll:
            scrollbar.setValue(position)

    def _source_line(self, entry, index):
        need, source = entry.need, entry.need.source
        name = f"{source.name} · Level {source.upgrade_level}" if source.upgrade_level else source.name
        kind = KIND_LABELS.get(need.kind, "Context")
        if need.kind in {"equipment", "key", "possession"}:
            kind += " · Reusable"
        state = STATE_LABELS.get(source.availability, "Verify")
        quantity = ""
        if need.required is not None:
            group = " across accepted items" if need.choice_id else ""
            quantity = " · Remaining" + group + (f" {need.remaining:,}" if need.remaining is not None else " Unknown")
        if need.found_in_raid is True:
            quantity += " FIR"
        label = (" · Reusable" if kind.endswith(" · Reusable") else "")
        if entry.tracked_goals:
            label += " · " + escape(entry.reason)
        if entry.priority in (3, 4):
            label += f" · P{entry.priority}"
        line = f'<p style="margin-top:3px;margin-bottom:4px"><b>{escape(name)}</b> · {state}{quantity}{label}'
        expanded = index in self._expanded_sources
        line += f' · <a href="source:{index}">{"Hide details" if expanded else "Details"}</a>'
        if expanded:
            details = [f"{kind} · {entry.reason}"]
            details.extend(VERIFICATION_LABELS[code] for code in entry.verification[1:])
            if need.required is not None:
                details.append(f"Originally required {need.required:,}")
            if need.choice_id:
                details.append(f"{len(need.choices)} acceptable choices share this requirement.")
            if source.exclusive_with:
                evaluations = self._report.quest_evaluations
                details.append("Competing paths: " + ", ".join(
                    evaluations[qid].name if qid in evaluations else qid for qid in source.exclusive_with
                ))
            if need.objective_id:
                details.append(need.objective_id)
            if source.source_type == "quest":
                evaluations = self._report.quest_evaluations
                missing = evaluations[source.source_id].missing_quests
                if missing:
                    details.append("Pending prerequisite quests: " + ", ".join(
                        evaluations[qid].name if qid in evaluations else qid for qid in missing
                    ))
            details.extend((*source.blockers, *source.verify))
            details.extend(ISSUE_LABELS.get(code, code.replace("_", " ").capitalize() + ".")
                           for code in (*need.conditions, *need.uncertainty))
            line += "".join(f"<br>{escape(detail)}" for detail in dict.fromkeys(details))
        return line + "</p>"

    def save_counts(self, item_id, counts):
        row = self.rows.get(item_id)
        if row is None or self.mode is None:
            return False
        try:
            self.progress.set_item_inventory(self.mode, item_id, counts)
        except (sqlite3.Error, OSError, ValueError):
            return False
        if counts is None:
            self.inventory.pop(item_id, None)
            if row.plan is None:
                del self.rows[item_id]
        else:
            self.inventory[item_id] = counts
        if self.isVisible():
            self._filter()
            section = self.sections.get(row.section)
            card = section.cards.get(item_id) if section else None
            if card is not None:
                card.update_counts(counts)
        self.counts_changed.emit(item_id)
        return True
