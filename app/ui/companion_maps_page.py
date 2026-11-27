"""Compact pinned-map list and inline preview for both Companion modes."""

from collections import Counter

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap, QTransform
from PySide6.QtWidgets import (
    QGraphicsPixmapItem, QGraphicsScene, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from app.services.local_map_images import read_local_map
from app.ui.maps_page import MapView


class CompanionMapsPage(QWidget):
    availability_changed = Signal(bool)

    def __init__(self, pins):
        super().__init__()
        self.pins = pins
        self.available = False
        self._future = None
        self._selected = None
        self._timer = QTimer(self, interval=30)
        self._timer.timeout.connect(self._complete)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.pages = QStackedWidget()
        self.pages.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        outer.addWidget(self.pages)

        self.list = QListWidget()
        self.list.setAccessibleName("Pinned Maps")
        self.list.setWordWrap(True)
        self.list.setObjectName("CompanionMapList")
        self.list.viewport().setAutoFillBackground(False)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self._open_item)
        self.list.itemActivated.connect(self._open_item)
        self.pages.addWidget(self.list)

        self.preview = QWidget()
        layout = QVBoxLayout(self.preview)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(6)
        self.back = QPushButton("Back to Pinned Maps")
        self.back.setProperty("role", "companionAction")
        self.back.clicked.connect(self.reset)
        header.addWidget(self.back)
        self.title = QLabel()
        self.title.setProperty("role", "companionTitle")
        self.credit = QLabel()
        self.credit.setProperty("role", "companionMuted")
        for label in (self.title, self.credit):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
        header.addWidget(self.title, 1)
        layout.addLayout(header)
        self.body = QStackedWidget()
        self.body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        layout.addWidget(self.body, 1)
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setProperty("role", "companionMuted")
        self.body.addWidget(self.status)
        self.scene = QGraphicsScene(self)
        self.item = QGraphicsPixmapItem()
        self.item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.scene.addItem(self.item)
        self.view = MapView(self.scene)
        self.view.setProperty("role", "companionImage")
        self.view.viewport().setAutoFillBackground(False)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body.addWidget(self.view)
        layout.addWidget(self.credit)
        self.pages.addWidget(self.preview)
        pins.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        keys = self.pins.keys()
        self.list.clear()
        resolved = [(key, self.pins.resolve(key)) for key in keys]
        labels = [image.title if image else f"{key[0]} · Map unavailable" for key, image in resolved]
        totals = Counter(labels)
        seen = Counter()
        for (key, _), label in zip(resolved, labels):
            seen[label] += 1
            text = f"{label} ({seen[label]})" if totals[label] > 1 else label
            row = QListWidgetItem(text, self.list)
            row.setData(Qt.ItemDataRole.UserRole, key)
        available = any(image is not None for _, image in resolved)
        if self._selected is not None:
            if self._selected not in keys:
                self.reset()
            elif self.pins.resolve(self._selected) is None:
                self._unavailable()
        if self.available != available:
            self.available = available
            self.availability_changed.emit(available)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.reset()

    def _cancel_preview(self):
        self._timer.stop()
        if self._future is not None:
            self._future.cancel()
            self._future = None
        self.item.setPixmap(QPixmap())

    def reset(self):
        self._selected = None
        self._cancel_preview()
        self.pages.setCurrentWidget(self.list)

    def _unavailable(self):
        self._cancel_preview()
        self.status.setText("Map image unavailable.")
        self.body.setCurrentWidget(self.status)

    def _open_item(self, row):
        key = tuple(row.data(Qt.ItemDataRole.UserRole))
        if key == self._selected:
            return
        self._selected = key
        self._cancel_preview()
        image = self.pins.resolve(key)
        self.title.setText(image.title if image else key[0])
        self.credit.setText(image.credit if image else "")
        self.credit.setVisible(image is not None)
        self.pages.setCurrentWidget(self.preview)
        if image is None:
            self._unavailable()
            return
        self.status.setText("Loading map…")
        self.body.setCurrentWidget(self.status)
        self._future = self.pins.submit(read_local_map, image.path)
        self._timer.start()

    def _complete(self):
        if not self._future.done():
            return
        self._timer.stop()
        future, self._future = self._future, None
        try:
            preview = future.result()
        except (OSError, ValueError, SyntaxError):
            self._unavailable()
            return
        image = preview.image
        self.item.setPixmap(QPixmap.fromImage(image))
        self.item.setTransform(QTransform.fromScale(preview.original_width / image.width(),
                                                     preview.original_height / image.height()))
        self.scene.setSceneRect(self.item.sceneBoundingRect())
        self.body.setCurrentWidget(self.view)
        self.view.fit_image()
