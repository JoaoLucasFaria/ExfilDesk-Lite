"""Shared Owned and Found in Raid editing controls."""

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import (
    QAbstractSpinBox, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from app.models.pmc_item_inventory import ItemInventory, MAX_ITEM_COUNT
from app.ui.scroll_safe_controls import ScrollSafeSpinBox


class CountSpinBox(ScrollSafeSpinBox):
    """Use an internal unrecorded sentinel while accepting only nonnegative input."""

    def __init__(self, name):
        super().__init__()
        self.limit = MAX_ITEM_COUNT
        self.setAccessibleName(name)
        self.setRange(-1, MAX_ITEM_COUNT)
        self.setSpecialValueText("Not recorded")
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setKeyboardTracking(False)
        self.setGroupSeparatorShown(True)

    def validate(self, text, position):
        if text.strip().startswith(("-", "−")):
            return QValidator.State.Intermediate, text, position
        return super().validate(text, position)

    def stepBy(self, steps):
        start = self.value()
        if start < 0 and steps > 0 and self.limit > 0:
            self.setValue(1)
        elif start >= 0:
            self.setValue(max(0, min(self.limit, start + steps)))


class InventoryCounter(QWidget):
    def __init__(self, title):
        super().__init__()
        self.spin = CountSpinBox(title)
        self.spin.setMinimumWidth(105)
        self.spin.setMaximumWidth(136)
        self.minus = QToolButton()
        self.plus = QToolButton()
        for button, text, description, step in ((self.minus, "−", "Decrease", -1),
                                                 (self.plus, "+", "Increase", 1)):
            button.setText(text)
            button.setAccessibleName(f"{description} {title}")
            button.setFixedWidth(25)
            button.clicked.connect(lambda checked=False, value=step: self.spin.stepBy(value))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        label = QLabel(title)
        label.setBuddy(self.spin)
        layout.addWidget(label, 1)
        layout.addWidget(self.minus)
        layout.addWidget(self.spin)
        layout.addWidget(self.plus)

    def show_count(self, value, maximum, enabled):
        with QSignalBlocker(self.spin):
            self.spin.limit = maximum
            self.spin.setValue(-1 if value is None else value)
        self.spin.setEnabled(enabled)
        self.minus.setEnabled(enabled and value is not None and value > 0)
        self.plus.setEnabled(enabled and (value or 0) < maximum)


class ItemCountsEditor(QWidget):
    """Edit one item. The owner supplies mode-aware storage and refreshes both views."""

    def __init__(self, save):
        super().__init__()
        self._save = save
        self.item_id = None
        self.counts = None
        self.owned = InventoryCounter("Owned")
        self.fir = InventoryCounter("Found in Raid")
        self.clear = QPushButton("Clear counts")
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        for widget in (self.owned, self.fir, self.clear, self.message):
            layout.addWidget(widget)
        self.owned.spin.valueChanged.connect(lambda value: self._edit("owned", value))
        self.fir.spin.valueChanged.connect(lambda value: self._edit("fir", value))
        self.clear.clicked.connect(self._clear)
        self.set_item(None, None)

    def set_item(self, item_id, counts, fir_relevant=False):
        if self.item_id != item_id:
            self._message("")
        self.item_id = item_id
        self.counts = counts
        self.fir_relevant = fir_relevant
        self._update_controls()

    def _update_controls(self):
        counts = self.counts
        self.owned.show_count(counts.owned if counts else None, MAX_ITEM_COUNT, self.item_id is not None)
        self.fir.show_count(counts.fir if counts else None, counts.owned if counts else 0,
                            counts is not None and counts.owned > 0)
        self.fir.setVisible(self.fir_relevant or bool(counts and counts.fir))
        self.fir.setToolTip("Record Owned before entering Found in Raid." if counts is None else "")
        self.clear.setEnabled(counts is not None)

    def _message(self, text):
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def _edit(self, field, value):
        if self.item_id is None or value < 0:
            return
        before = self.counts
        message = ""
        if field == "owned":
            after = before.with_owned(value) if before else ItemInventory(value, 0 if value == 0 else None)
            if before and before.fir is not None and before.fir > value:
                message = f"Found in Raid adjusted to {value:,} to fit Owned."
        elif before is not None and value <= before.owned:
            after = ItemInventory(before.owned, value)
        else:
            self._update_controls()
            self._message("Found in Raid cannot exceed Owned.")
            return
        self._commit(after, message)

    def _clear(self):
        if self.item_id is not None and self.counts is not None:
            self._commit(None, "Saved counts cleared.")

    def _commit(self, counts, message):
        if self._save(self.item_id, counts):
            self._message(message)
        else:
            self._update_controls()
            self._message("Could not save item counts.")
