"""Paginated, responsive item cards with a bounded number of widgets."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QStyle, QStyleOptionToolButton, QStylePainter,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from app.models.pmc_item_currency import CURRENCY_CODES


PRIORITY_NAMES = {
    1: "P1 — Keep Now", 2: "P2 — Keep Soon", 3: "P3 — Future Needs", 4: "P4 — Long-Term Needs",
    None: "Needs Verification", "context": "Objective Context", "reusable": "Reusable Equipment",
    "recorded": "Recorded Counts",
}
DESCRIPTIONS = {
    1: "Active deliveries and your next ready upgrades.",
    2: "Available quests, needs one milestone away, and required items for tracked goals.",
    3: "Needs two or three verified milestones away.",
    4: "Needs four or more verified milestones away.",
    None: "Conditional or unconfirmed consumable requirements.",
    "context": "Acquisition, raid use, and quest-only items.",
    "reusable": "Equipment and keys used by quest objectives.",
    "recorded": "Saved counts with no pending requirement.",
}



class ItemCard(QToolButton):
    HEIGHT = 137

    def __init__(self, row, priority, icon, inventory):
        super().__init__()
        self.item_id = row.item_id
        self.row = row
        self.priority = priority
        self.setObjectName("NeededItemCard")
        self.setCheckable(True)
        self.setIconSize(QSize(32, 32))
        self.setFixedHeight(self.HEIGHT)
        self.setMinimumWidth(128)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setProperty("role", "pmcItem")
        name = row.short_name if row.name == f"Item {row.item_id}" else row.name
        self.setToolTip(f"{name}\n{row.item_id}")
        self.setAccessibleName(name)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 5)
        layout.setSpacing(2)
        self.thumbnail = self._label(layout)
        self.thumbnail.setFixedHeight(32)
        self.name_label = self._label(layout, "pmcItemName")
        self.name_label.setText(name)
        self.name_label.setWordWrap(True)
        self.name_label.setFixedHeight(34)
        self.need_label = self._label(layout, "pmcNeed")
        self.total_label = self._label(layout, "pmcItemCounts")
        self.counts_label = self._label(layout, "pmcItemCounts")
        layout.addStretch()
        self.setIcon(icon)
        self.update_counts(inventory)

    def _label(self, layout, role=None):
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if role:
            label.setProperty("role", role)
        layout.addWidget(label)
        return label

    def setIcon(self, icon):
        super().setIcon(icon)
        self.thumbnail.setPixmap(icon.pixmap(self.iconSize()))

    def paintEvent(self, event):
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ""
        option.icon = QIcon()
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)

    def update_counts(self, inventory):
        row = self.row
        total = row.plan.known.remaining.exact if row.plan else None
        owned = f"{inventory.owned:,}" if inventory is not None else "\u2014"
        owned_line = f"Owned {owned}"
        if row.fir_required or (inventory is not None and inventory.fir is not None):
            fir = f"{inventory.fir:,}" if inventory is not None and inventory.fir is not None else "\u2014"
            owned_line += f" \u00b7 FIR {fir}"
        if self.priority in (1, 2, 3, 4):
            need = row.plan.for_priority(self.priority).remaining.exact
            label = "Need Now" if self.priority == 1 else f"P{self.priority} Need"
            need_line = f"{label} {need:,}"
            total_line = f"Total {total:,}"
        else:
            labels = {None: "Verify need", "context": "Quest context", "reusable": "Reusable",
                      "recorded": "No pending needs"}
            need_line = labels[self.priority]
            total_line = ""
        self.need_label.setText(need_line)
        self.total_label.setText(total_line)
        self.total_label.setVisible(bool(total_line))
        self.counts_label.setText(owned_line)
        self.setText("\n".join(filter(None, (self.name_label.text(), need_line, total_line, owned_line))))


class PrioritySection(QFrame):
    selected = Signal(str)
    contents_changed = Signal()
    page_turned = Signal()
    PAGE_SIZE = 12

    def __init__(self, priority, icon_for, counts_for):
        super().__init__()
        self.priority = priority
        self.icon_for = icon_for
        self.counts_for = counts_for
        self.rows = []
        self.cards = {}
        self.page = 0
        self.selected_id = None
        self._columns = 0
        self._rendered = ()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 10)
        layout.setSpacing(4)
        self.heading = QToolButton()
        self.heading.setCheckable(True)
        self.heading.setChecked(priority in (1, 2))
        self.heading.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.heading.setProperty("role", "pmcSection")
        self.heading.setProperty("tone", "warning" if priority is None else "positive")
        layout.addWidget(self.heading)
        description = QLabel(DESCRIPTIONS[priority])
        description.setWordWrap(True)
        description.setProperty("role", "muted")
        layout.addWidget(description)
        self.card_area = QWidget()
        self.card_area.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.card_area.hide()
        self.grid = QGridLayout(self.card_area)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        layout.addWidget(self.card_area)
        pager = QHBoxLayout()
        self.previous_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        self.page_label = QLabel()
        for widget in (self.previous_button, self.page_label, self.next_button):
            pager.addWidget(widget)
        pager.addStretch()
        layout.addLayout(pager)
        self.heading.toggled.connect(self._render)
        self.previous_button.clicked.connect(lambda: self._turn_page(-1))
        self.next_button.clicked.connect(lambda: self._turn_page(1))
        self._render()

    def set_rows(self, rows, *, reset_page=False):
        self.rows = rows
        self.page = 0 if reset_page else min(self.page, max(0, (len(rows) - 1) // self.PAGE_SIZE))
        self._render()

    def set_selected(self, item_id):
        self.selected_id = item_id
        for key, card in self.cards.items():
            card.setChecked(key == item_id)

    def reveal(self, item_id):
        index = next((i for i, row in enumerate(self.rows) if row.item_id == item_id), None)
        if index is None:
            return None
        self.page = index // self.PAGE_SIZE
        self.heading.setChecked(True)
        self._render()
        return self.cards.get(item_id)

    def _turn_page(self, direction):
        self.page += direction
        self._render()
        self.page_turned.emit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        columns = max(1, min(6, (event.size().width() + 6) // 136))
        if columns != self._columns:
            self._columns = columns
            self._relayout()

    def _relayout(self):
        columns = max(1, self._columns)
        for card in self.cards.values():
            self.grid.removeWidget(card)
        for column in range(6):
            self.grid.setColumnStretch(column, int(column < columns))
        for index, card in enumerate(self.cards.values()):
            self.grid.addWidget(card, index // columns, index % columns)
        rows = (len(self.cards) + columns - 1) // columns
        self.card_area.setFixedHeight(rows * ItemCard.HEIGHT + max(0, rows - 1) * self.grid.spacing())
        self.card_area.setVisible(bool(rows))
        self.contents_changed.emit()

    def _render(self, *_):
        expanded = self.heading.isChecked()
        self.heading.setText(f"{PRIORITY_NAMES[self.priority]}  ({len(self.rows):,})")
        self.heading.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        start = self.page * self.PAGE_SIZE
        rows = tuple(self.rows[start:start + self.PAGE_SIZE]) if expanded else ()
        if rows != self._rendered:
            for card in self.cards.values():
                self.grid.removeWidget(card)
                card.hide()
                card.deleteLater()
            self.cards = {}
            self._rendered = rows
            for row in rows:
                card = ItemCard(row, self.priority, self.icon_for(row.item_id), self.counts_for(row.item_id))
                card.clicked.connect(lambda checked=False, key=row.item_id: self.selected.emit(key))
                self.cards[row.item_id] = card
            self._relayout()
            self.set_selected(self.selected_id)
        has_pages = expanded and len(self.rows) > self.PAGE_SIZE
        self.previous_button.setVisible(has_pages)
        self.page_label.setVisible(has_pages)
        self.next_button.setVisible(has_pages)
        if has_pages:
            total = (len(self.rows) + self.PAGE_SIZE - 1) // self.PAGE_SIZE
            self.page_label.setText(f"Page {self.page + 1} of {total}")
            self.previous_button.setEnabled(self.page > 0)
            self.next_button.setEnabled(self.page + 1 < total)

    def visible_cards(self, viewport):
        if self.isVisible():
            for card in self.cards.values():
                if QRect(card.mapTo(viewport, QPoint()), card.size()).intersects(viewport.rect()):
                    yield card


class CurrencySection(QFrame):
    selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.rows = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 10)
        layout.setSpacing(4)
        self.heading = QToolButton()
        self.heading.setText("Currency Requirements")
        self.heading.setCheckable(True)
        self.heading.setChecked(True)
        self.heading.setArrowType(Qt.ArrowType.DownArrow)
        self.heading.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading.setToolTip("Select a currency to see its quest and upgrade sources.")
        self.heading.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.heading.setProperty("role", "pmcSection")
        self.heading.setProperty("tone", "warning")
        layout.addWidget(self.heading)
        self.body = QWidget()
        grid = QGridLayout(self.body)
        grid.setContentsMargins(5, 0, 5, 0)
        grid.setColumnStretch(3, 1)
        grid.addWidget(QLabel("Currency"), 0, 0)
        grid.addWidget(QLabel("Need Now"), 0, 1)
        grid.addWidget(QLabel("Known Total"), 0, 2)
        self._slots = {}
        for index, (item_id, code) in enumerate(CURRENCY_CODES.items(), 1):
            button = QPushButton(code)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, key=item_id: self.selected.emit(key))
            now, total = QLabel(), QLabel()
            for col, widget in enumerate((button, now, total)):
                grid.addWidget(widget, index, col)
            self._slots[item_id] = (button, now, total)
        self.heading.toggled.connect(self._toggle)
        layout.addWidget(self.body)

    def _toggle(self, expanded):
        self.body.setVisible(expanded)
        self.heading.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def set_rows(self, rows, *, reset_page=False):
        self.rows = rows
        lookup = {row.item_id: row for row in rows}
        for item_id, (button, now, total) in self._slots.items():
            row = lookup.get(item_id)
            for widget in (button, now, total):
                widget.setVisible(row is not None)
            if row is not None:
                now.setText(f"{row.plan.for_priority(1).remaining.exact:,}" if row.plan.priority else "—")
                total.setText(f"{row.plan.known.remaining.exact:,}" if row.plan.priority else "Verify")

    def set_selected(self, item_id):
        for key, (button, _, _) in self._slots.items():
            button.setChecked(key == item_id)

    def reveal(self, item_id):
        self.heading.setChecked(True)
        return self._slots[item_id][0]
