"""Location selection for the main Maps page."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QLabel, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)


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
        title = QLabel("<h2>Maps</h2>")
        root.addWidget(title)
        self.grid = QGridLayout()
        root.addLayout(self.grid)
        root.addStretch()
        self.catalog.setWidget(content)
        self.addWidget(self.catalog)
        self.addWidget(viewer)
        self.buttons = {}
        self._columns = 0
        for location in locations:
            button = QPushButton(location, content)
            button.setMinimumHeight(46)
            button.clicked.connect(lambda _checked=False, name=location: self.open_location(name))
            self.buttons[location] = button
        viewer.back_button.clicked.connect(self.show_catalog)
        self._reflow()

    def _reflow(self):
        columns = max(1, min(4, self.catalog.viewport().width() // 185))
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
        self._reflow()

    def open_location(self, name):
        self.viewer.location.setCurrentText(name)
        self.setCurrentWidget(self.viewer)
