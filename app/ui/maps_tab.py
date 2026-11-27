"""Location selection for the main Maps page."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)


from app.ui import desktop_theme as theme


class MapLocationButton(QPushButton):
    def __init__(self, location, map_icon, pin_icon, parent):
        super().__init__(parent)
        self.setProperty("role", "mapLocation")
        self.setAccessibleName(location)
        self.setMinimumHeight(76)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        icon = QLabel()
        icon.setPixmap(map_icon)
        row.addWidget(icon)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        name = QLabel(location)
        name.setProperty("role", "mapLocationTitle")
        name.setWordWrap(True)
        text.addWidget(name)
        self.count = QLabel()
        self.count.setProperty("role", "muted")
        text.addWidget(self.count)
        row.addLayout(text, 1)
        self.pin = QLabel()
        self.pin.setPixmap(pin_icon)
        self.pin.setToolTip("Pinned")
        row.addWidget(self.pin)
        for label in (icon, name, self.count, self.pin):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.set_metadata(None, False)

    def set_metadata(self, count, pinned):
        detail = ""
        if count:
            detail = f"{count} image" if count == 1 else f"{count} images"
        self.count.setText(detail)
        self.count.setVisible(bool(detail))
        self.pin.setVisible(pinned)
        self.setAccessibleDescription(" · ".join(filter(None, (detail, "Pinned" if pinned else ""))))


class MapsTab(QStackedWidget):
    def __init__(self, viewer, locations):
        super().__init__()
        self.viewer = viewer
        viewer.location.hide()
        self.catalog = QScrollArea()
        self.catalog.setWidgetResizable(True)
        self.catalog.setFrameShape(QScrollArea.Shape.NoFrame)
        self.catalog.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(12)
        title = QLabel("Maps")
        title.setProperty("role", "pageTitle")
        root.addWidget(title)
        cards = QWidget()
        cards.setMaximumWidth(1000)
        self.grid = QGridLayout(cards)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        root.addWidget(cards)
        root.addStretch()
        self.catalog.setWidget(content)
        self.addWidget(self.catalog)
        self.addWidget(viewer)
        self.buttons = {}
        self._columns = 0
        map_icon = theme.icon("maps", 22).pixmap(QSize(22, 22), self.devicePixelRatioF())
        pin_icon = theme.icon("pin", 16).pixmap(
            QSize(16, 16), self.devicePixelRatioF(), state=QIcon.State.On,
        )
        for location in locations:
            button = MapLocationButton(location, map_icon, pin_icon, cards)
            button.clicked.connect(lambda _checked=False, name=location: self.open_location(name))
            self.buttons[location] = button
        viewer.back_button.clicked.connect(self.show_catalog)
        viewer.pins.changed.connect(self._refresh_metadata)
        self._reflow()

    def _refresh_metadata(self):
        pinned = {key[0] for key in self.viewer.pins.keys()}
        for location, button in self.buttons.items():
            count = self.viewer.installed_image_count(location)
            button.set_metadata(count, location in pinned)

    def showEvent(self, event):
        super().showEvent(event)
        if self.currentWidget() is self.catalog:
            self._refresh_metadata()

    def _reflow(self):
        columns = max(1, min(4, (self.catalog.viewport().width() - 24) // 193))
        if self._columns == columns:
            return
        for column in range(self._columns):
            self.grid.setColumnStretch(column, 0)
        self._columns = columns
        for index, button in enumerate(self.buttons.values()):
            self.grid.removeWidget(button)
            self.grid.addWidget(button, index // columns, index % columns)
        for column in range(columns):
            self.grid.setColumnStretch(column, 1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reflow()

    def show_catalog(self):
        self.viewer.close_fullscreen()
        self.setCurrentWidget(self.catalog)
        self._refresh_metadata()
        self._reflow()

    def open_location(self, name):
        self.viewer.location.setCurrentText(name)
        self.setCurrentWidget(self.viewer)
