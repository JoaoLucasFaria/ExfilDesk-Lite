"""Let wheel events pass from form fields to their scrollable parent."""

from PySide6.QtWidgets import QComboBox, QSlider, QSpinBox


class ScrollSafeComboBox(QComboBox):
    def wheelEvent(self, event):
        # The open popup handles scrolling through its own item view.
        event.ignore()


class ScrollSafeSpinBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class ScrollSafeSlider(QSlider):
    def wheelEvent(self, event):
        event.ignore()
