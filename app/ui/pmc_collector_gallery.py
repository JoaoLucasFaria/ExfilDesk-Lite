"""On-demand Collector item cards and a read-only image lightbox."""

from PySide6.QtCore import QPoint, QRect, QSize, QTimer, Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QGridLayout, QLabel, QScrollArea, QSizePolicy, QStyle,
    QToolButton, QVBoxLayout, QWidget,
)

from app.models.quest_status import NOT_STARTED


def _amount(value):
    return str(value) if value is not None else "Unknown"


def hand_in_state(item, quest_status):
    delivered = item.recorded_delivered
    if delivered == item.required:
        return "Delivered"
    fir = 0 if item.recorded_owned == 0 else item.recorded_fir
    if fir is None:
        return "Unknown"
    if delivered is None and quest_status != NOT_STARTED:
        return "Owned FIR" if fir >= item.required else "Unknown"
    return "Owned FIR" if fir >= item.required - (delivered or 0) else "Missing"


def _item_name(item, names):
    _, separator, name = item.description.partition(": ")
    return names.get(item.item_id) or (name if separator else item.description)


def _facts(item):
    inventory = "Inventory not recorded"
    if item.recorded_owned is not None or item.recorded_fir is not None:
        inventory = f"Owned {_amount(item.recorded_owned)} · FIR Owned {_amount(item.recorded_fir)}"
    return (
        f"Required {item.required} FIR",
        inventory,
        f"Delivered {_amount(item.recorded_delivered)}",
    )


class CollectorImageDialog(QDialog):
    def __init__(self, name, item, state, thumbnails, parent=None):
        super().__init__(parent)
        self.setWindowTitle(name)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setModal(True)
        self.item_id = item.item_id
        self.thumbnails = thumbnails
        self.previews = thumbnails.previews() if thumbnails is not None else None
        self.displayed_size = QSize()
        self.resize(495, 475)
        contents = QVBoxLayout(self)
        heading = QLabel(name)
        heading.setTextFormat(Qt.TextFormat.PlainText)
        heading.setWordWrap(True)
        heading.setStyleSheet("font-weight:700; font-size:16px;")
        contents.addWidget(heading)
        self.image = QLabel()
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumHeight(170)
        self.image.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        contents.addWidget(self.image, 1)
        facts = QLabel("\n".join((*_facts(item), state)))
        facts.setTextFormat(Qt.TextFormat.PlainText)
        facts.setWordWrap(True)
        contents.addWidget(facts)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.rejected.connect(self.reject)
        contents.addWidget(buttons)
        if self.previews is not None:
            self.previews.settled.connect(self._refresh_image)
            self.thumbnails.updated.connect(self._refresh_image)

    def showEvent(self, event):
        super().showEvent(event)
        if self.thumbnails is not None:
            self.thumbnails.request(self.item_id)
        self._refresh_image()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible():
            self._refresh_image()

    def _refresh_image(self, *_):
        if not self.isVisible():
            return
        large = self.previews.request(self.item_id) if self.previews is not None else None
        icon = large if large is not None and not large.isNull() else (
            self.thumbnails.cached(self.item_id) if self.thumbnails is not None else None
        )
        if icon is None or icon.isNull():
            self.image.setText("Image unavailable")
            return
        size = max(1, min(512, self.image.width(), self.image.height()))
        pixmap = icon.pixmap(QSize(size, size))
        self.image.setPixmap(pixmap)
        self.displayed_size = pixmap.size()


class _CollectorCard(QToolButton):
    WIDTH = 158
    HEIGHT = 134

    def __init__(self, item_id, action):
        super().__init__()
        self.item_id = item_id
        self.name = ""
        self.lines = ()
        self.state = "Unknown"
        self.setObjectName("CollectorCard")
        self.setCheckable(True)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setMinimumWidth(self.WIDTH)
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setIconSize(QSize(46, 46))
        self.setStyleSheet(
            "QToolButton#CollectorCard {background:#1b252b; border:1px solid #405348; border-radius:7px; padding:4px;}"
            "QToolButton#CollectorCard:hover {background:#222f32;}"
            "QToolButton#CollectorCard:checked {background:#293832; border-color:#a6b58b;}"
        )
        self.clicked.connect(lambda: action(item_id))

    def update_item(self, item, name, state):
        lines = (*_facts(item), state)
        if (name, state, lines) == (self.name, self.state, self.lines):
            return
        self.name, self.state = name, state
        self.lines = lines
        self.setAccessibleName(name)
        self.setToolTip("\n".join((name, *self.lines)))
        self._update_text()

    def _update_text(self):
        width = max(self.WIDTH - 10, self.width() - 10)
        metrics = self.fontMetrics()
        self.setText("\n".join(metrics.elidedText(line, Qt.TextElideMode.ElideRight, width)
                               for line in (self.name, *self.lines)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_text()


class CollectorGallery(QWidget):
    def __init__(self, thumbnails=None, item_names=None):
        super().__init__()
        self.thumbnails = thumbnails
        self.item_names = item_names or (lambda _ids: {})
        self.cards = {}
        self.rows = {}
        self.names = {}
        self.selected_id = None
        self.quest_status = None
        self.mode = None
        self.preview_dialog = None
        self._columns = 0
        self._placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.heading = QToolButton()
        self.heading.setCheckable(True)
        self.heading.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.heading.setStyleSheet("QToolButton {text-align:left; color:#bdd393; font-weight:700;}")
        self.heading.toggled.connect(self._toggle)
        layout.addWidget(self.heading)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMinimumHeight(142)
        self.content = QWidget()
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(3, 3, 3, 3)
        self.empty = QLabel("Collector hand-ins unavailable in the local catalog.")
        self.empty.setWordWrap(True)
        content_layout.addWidget(self.empty)
        self.grid = QGridLayout()
        self.grid.setSpacing(6)
        content_layout.addLayout(self.grid)
        content_layout.addStretch()
        self.scroll.setWidget(self.content)
        layout.addWidget(self.scroll, 1)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._request_visible)
        self.scroll.verticalScrollBar().valueChanged.connect(self._schedule_icons)
        self.scroll.verticalScrollBar().rangeChanged.connect(self._schedule_icons)
        if thumbnails is not None:
            thumbnails.updated.connect(self._paint_icons)
            thumbnails.settled.connect(self._schedule_icons)
        self._toggle(False)

    def set_rows(self, mode, items, quest_status):
        rows = {item.item_id: item for item in items}
        if (mode, rows, quest_status) == (self.mode, self.rows, self.quest_status):
            return
        if self.mode != mode:
            self.selected_id = None
        if self.mode != mode or self.rows.keys() != rows.keys():
            self.names = {}
        self.mode, self.rows, self.quest_status = mode, rows, quest_status
        self.heading.setText(f"Collector — Required FIR Items ({len(rows)})")
        self.heading.setToolTip(self.heading.text())
        self.empty.setVisible(not rows)
        if self.heading.isChecked():
            self._update_cards()

    def _toggle(self, expanded):
        self.heading.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self.scroll.setVisible(expanded)
        self.setMaximumHeight(430 if expanded else self.heading.sizeHint().height())
        if expanded:
            self._update_cards()

    def _update_cards(self):
        if not self.names:
            self.names = self.item_names(set(self.rows))
        changed = tuple(self.cards) != tuple(self.rows)
        for item_id in self.cards.keys() - self.rows.keys():
            card = self.cards.pop(item_id)
            self.grid.removeWidget(card)
            card.deleteLater()
        for item_id, item in self.rows.items():
            if item_id not in self.cards:
                card = _CollectorCard(item_id, self.open_preview)
                card.setIcon(self._placeholder)
                self.cards[item_id] = card
            card = self.cards[item_id]
            card.update_item(item, _item_name(item, self.names), hand_in_state(item, self.quest_status))
            card.setChecked(item_id == self.selected_id)
        if changed:
            self._relayout(force=True)
        self._paint_icons()
        self._schedule_icons()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()
        self._schedule_icons()

    def showEvent(self, event):
        super().showEvent(event)
        self._schedule_icons()

    def _relayout(self, *, force=False):
        columns = max(1, (self.width() - 20) // (_CollectorCard.WIDTH + 6))
        if not force and columns == self._columns:
            return
        for card in self.cards.values():
            self.grid.removeWidget(card)
        for index in range(max(columns, self._columns)):
            self.grid.setColumnStretch(index, int(index < columns))
        self._columns = columns
        for index, item_id in enumerate(self.rows):
            if item_id in self.cards:
                self.grid.addWidget(self.cards[item_id], index // columns, index % columns)
        rows = (len(self.cards) + columns - 1) // columns
        self.content.setMinimumHeight(6 + rows * _CollectorCard.HEIGHT + max(0, rows - 1) * self.grid.spacing())

    def visible_cards(self):
        if self.scroll.isVisible():
            viewport = self.scroll.viewport()
            for card in self.cards.values():
                if card.isVisible() and QRect(card.mapTo(viewport, QPoint()), card.size()).intersects(viewport.rect()):
                    yield card

    def _schedule_icons(self, *_):
        if self.thumbnails is not None and self.scroll.isVisible():
            self._timer.start(0)

    def _request_visible(self):
        for card in self.visible_cards():
            self.thumbnails.request(card.item_id)
        self._paint_icons()

    def _paint_icons(self, *_):
        for card in self.visible_cards():
            icon = self.thumbnails.cached(card.item_id) if self.thumbnails is not None else self._placeholder
            card.setIcon(self._placeholder if icon.isNull() else icon)

    def open_preview(self, item_id):
        item = self.rows.get(item_id)
        if item is None or self.preview_dialog is not None:
            return
        self.selected_id = item_id
        for key, card in self.cards.items():
            card.setChecked(key == item_id)
        name = _item_name(item, self.names)
        self.preview_dialog = CollectorImageDialog(name, item, hand_in_state(item, self.quest_status),
                                                   self.thumbnails, self)
        self.preview_dialog.finished.connect(self._preview_closed)
        self.preview_dialog.open()

    def _preview_closed(self, _result):
        self.preview_dialog = None
