"""Compact P1/P2 preview using the Needed Items snapshot and inventory editor."""

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.models.pmc_item_inventory import item_shortage
from app.ui.my_pmc_needed_items_page import shortage_text
from app.ui.pmc_item_counts import ItemCountsEditor
from app.ui.pmc_priority_grid import PRIORITY_NAMES


class NeededItemsOverview(QWidget):
    PREVIEW_LIMIT = 3

    def __init__(self, needed, open_item, open_priorities):
        super().__init__()
        self.needed = needed
        self.selected_id = None
        self.preview = {}
        self.setMaximumWidth(575)
        self._icons = QTimer(self, singleShot=True)
        self._icons.timeout.connect(self._request_icons)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)
        for rank in (1, 2):
            heading = QLabel(PRIORITY_NAMES[rank])
            heading.setStyleSheet("font-weight:bold; color:#bdd393;")
            root.addWidget(heading)
            grid = QGridLayout()
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 0)
            empty = QLabel("No verified items at this priority.")
            grid.addWidget(empty, 0, 0, 1, 2)
            slots = []
            for index in range(self.PREVIEW_LIMIT):
                button = QPushButton()
                button.setCheckable(True)
                button.setIconSize(QSize(22, 22))
                button.setStyleSheet("QPushButton {text-align:left; padding:3px 6px;}"
                                     "QPushButton:checked {background:#283631; border-color:#a6b58b;}")
                button.clicked.connect(lambda checked=False, widget=button: self._select(widget.property("item_id")))
                label = QLabel()
                label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                grid.addWidget(button, index + 1, 0)
                grid.addWidget(label, index + 1, 1)
                slots.append((button, label))
            self.preview[rank] = (heading, empty, slots)
            root.addLayout(grid)
        self.editor = ItemCountsEditor(needed.save_counts)
        root.addWidget(self.editor)
        actions = QHBoxLayout()
        self.open_button = QPushButton("Open selected item")
        self.open_button.clicked.connect(lambda: open_item(self.selected_id))
        actions.addWidget(self.open_button)
        self.list_button = QPushButton("View P1 / P2 list")
        self.list_button.clicked.connect(open_priorities)
        actions.addWidget(self.list_button)
        actions.addStretch()
        root.addLayout(actions)
        needed.report_changed.connect(self._update)
        needed.counts_changed.connect(self._update)
        if needed.thumbnails is not None:
            needed.thumbnails.updated.connect(self._paint_icons)
            needed.thumbnails.settled.connect(self._schedule_icons)
        self._update()

    def showEvent(self, event):
        super().showEvent(event)
        self.needed.request_refresh()
        self._schedule_icons()

    def _update(self, *_):
        first = None
        for rank, (heading, empty, slots) in self.preview.items():
            rows = sorted((row for row in self.needed.rows.values() if row.section == rank),
                          key=lambda row: self.needed.sort_key(row, overview=True))
            heading.setText(f"{PRIORITY_NAMES[rank]}  ({len(rows):,})")
            empty.setVisible(not rows)
            for index, (button, label) in enumerate(slots):
                row = rows[index] if index < len(rows) else None
                button.setVisible(row is not None)
                label.setVisible(row is not None)
                button.setProperty("item_id", row.item_id if row else None)
                if row is not None:
                    first = first or row.item_id
                    button.setText(row.short_name)
                    goal_names = row.plan.tracked_goals if rank == 2 else ()
                    button.setToolTip(row.name + ("\nTracked Goal: " + ", ".join(goal_names) if goal_names else ""))
                    counts = self.needed.inventory_for(row.item_id)
                    totals = row.plan.for_priority(rank)
                    need = totals.remaining.exact
                    result = item_shortage(counts, totals)
                    owned = f"{counts.owned:,}" if counts else "—"
                    text = f"Need {need:,}   ·   Owned {owned}"
                    if goal_names:
                        text += "   ·   Tracked Goal"
                    if result.state == "exact":
                        text += "   ·   Missing " + shortage_text(result)
                    label.setText(text)
        selected = self.needed.rows.get(self.selected_id)
        self._select(self.selected_id if selected and selected.section in (1, 2) else first)
        self._paint_icons()
        self._schedule_icons()

    def _schedule_icons(self, *_):
        if self.isVisible() and self.needed.thumbnails is not None:
            self._icons.start(0)

    def _request_icons(self):
        if self.isVisible():
            for button in self._displayed_buttons():
                self.needed.thumbnails.request(button.property("item_id"))
            self._paint_icons()

    def _displayed_buttons(self):
        return (button for _, _, slots in self.preview.values() for button, _ in slots
                if button.property("item_id"))

    def _paint_icons(self, *_):
        for button in self._displayed_buttons():
            button.setIcon(self.needed.item_icon(button.property("item_id")))

    def _select(self, item_id):
        self.selected_id = item_id
        for _, _, slots in self.preview.values():
            for button, _ in slots:
                button.setChecked(bool(item_id and button.property("item_id") == item_id))
        row = self.needed.rows.get(item_id)
        self.editor.setVisible(row is not None)
        self.editor.set_item(item_id, self.needed.inventory_for(item_id), bool(row and row.fir_required))
        self.open_button.setVisible(row is not None)
