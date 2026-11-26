"""Responsive station cards for the My PMC Hideout planner."""
from html import escape

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QToolButton,
    QVBoxLayout, QWidget,
)


class HideoutStationCard(QFrame):
    selected = Signal(str)
    adjusted = Signal(str, int)

    def __init__(self, station_id):
        super().__init__()
        self.station_id = station_id
        self.icon_url = ""
        self._name = ""
        self._level_state = None
        self.setObjectName("HideoutStationCard")
        self.setMinimumWidth(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setStyleSheet("""
            QFrame#HideoutStationCard { background: #1b252b; border: 1px solid #405348; border-radius: 7px; }
            QFrame#HideoutStationCard[selected="true"] { border: 1px solid #a6b58b; background: #252f31; }
            QLabel { background: transparent; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(3)

        self.icon_button = QToolButton()
        self.icon_button.setAutoRaise(True)
        self.icon_button.setIconSize(QSize(50, 50))
        self.icon_button.setFixedSize(56, 56)
        self.icon_button.clicked.connect(self._select)
        layout.addWidget(self.icon_button, 0, Qt.AlignmentFlag.AlignHCenter)

        self.name_link = QLabel()
        self.name_link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_link.setWordWrap(True)
        self.name_link.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.name_link.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse
                                              | Qt.TextInteractionFlag.LinksAccessibleByKeyboard)
        self.name_link.linkActivated.connect(self._select)
        self.name_link.setFixedHeight(36)
        layout.addWidget(self.name_link)

        controls = QHBoxLayout()
        controls.setSpacing(3)
        self.minus_button = self._step_button("\u2212", -1)
        self.plus_button = self._step_button("+", 1)
        self.level_label = QLabel()
        self.level_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        controls.addWidget(self.minus_button)
        controls.addWidget(self.level_label, 1)
        controls.addWidget(self.plus_button)
        layout.addLayout(controls)

        self.level_note = QLabel()
        self.level_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.level_note.setStyleSheet("color: #a4b1a8; font-size: 11px;")
        self.level_note.setMinimumHeight(16)
        layout.addWidget(self.level_note)

    def _step_button(self, label, direction):
        button = QToolButton()
        button.setText(label)
        button.setFixedSize(25, 24)
        button.clicked.connect(lambda: self.adjusted.emit(self.station_id, direction))
        return button

    def _select(self, *_):
        self.selected.emit(self.station_id)

    def set_station(self, name, icon_url):
        if name != self._name:
            self._name = name
            self._level_state = None
            self.name_link.setText(f'<a href="select" style="color:#d5dfca; text-decoration:none;">{escape(name)}</a>')
            self.name_link.setAccessibleName(f"Select {name}")
            self.icon_button.setAccessibleName(f"Select {name}")
            self.icon_button.setToolTip(name)
        self.icon_url = icon_url

    def set_level(self, level, maximum, previous, following):
        state = (level, maximum, previous, following)
        if state == self._level_state:
            return
        self._level_state = state
        shown = "\u2014" if level is None else str(level)
        self.level_label.setText(f"{shown} / {maximum}")
        notes = {None: "Confirm level", 0: "Not built"}
        self.level_note.setText(notes.get(level, ""))
        spoken_level = "not recorded" if level is None else str(level)
        self.level_label.setAccessibleName(f"{self._name} level {spoken_level}, maximum {maximum}")
        for button, target, verb in ((self.minus_button, previous, "Lower"), (self.plus_button, following, "Raise")):
            button.setEnabled(target is not None)
            description = f"Set {self._name} to level {target}" if target is not None else f"{verb} {self._name} level"
            button.setToolTip(description)
            button.setAccessibleName(description)

    def set_selected(self, selected):
        if self.property("selected") != selected:
            self.setProperty("selected", selected)
            self.style().unpolish(self)
            self.style().polish(self)


class HideoutStationGrid(QScrollArea):
    station_selected = Signal(str)
    station_adjusted = Signal(str, int)
    visible_cards_changed = Signal()
    CARD_WIDTH = 118
    MAX_COLUMNS = 5

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setMinimumWidth(self.CARD_WIDTH + 20)
        self.cards = {}
        self.order = ()
        self.columns = 1
        host = QWidget()
        outer = QVBoxLayout(host)
        outer.setContentsMargins(0, 0, 5, 0)
        self.tiles = QGridLayout()
        self.tiles.setSpacing(7)
        outer.addLayout(self.tiles)
        outer.addStretch(1)
        self.setWidget(host)

        self._visible_timer = QTimer(self)
        self._visible_timer.setSingleShot(True)
        self._visible_timer.timeout.connect(self.visible_cards_changed)
        self.verticalScrollBar().valueChanged.connect(self.schedule_icons)
        self.viewport().installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.viewport() and event.type() == QEvent.Type.Resize:
            self._reflow()
            self.schedule_icons()
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        self.schedule_icons()

    def schedule_icons(self, *_):
        # Let the splitter and scroll area settle before measuring the tiles.
        self._visible_timer.start(25)

    def visible_cards(self):
        if self.isVisible():
            host = self.widget()
            host.layout().activate()
            viewport = self.viewport().rect().translated(-host.pos())
            for station_id in self.order:
                card = self.cards[station_id]
                if card.isVisible() and viewport.intersects(card.geometry()):
                    yield card

    def set_stations(self, stations):
        stations = tuple(stations)
        order = tuple(station_id for station_id, _, _ in stations)
        for removed in self.cards.keys() - set(order):
            card = self.cards.pop(removed)
            self.tiles.removeWidget(card)
            card.hide()
            card.deleteLater()
        for station_id, name, icon_url in stations:
            card = self.cards.get(station_id)
            if card is None:
                card = HideoutStationCard(station_id)
                card.selected.connect(self.station_selected)
                card.adjusted.connect(self.station_adjusted)
                self.cards[station_id] = card
            card.set_station(name, icon_url)
        if self.order != order:
            self.order = order
            self._reflow(force=True)
        self.schedule_icons()

    def _reflow(self, force=False):
        spacing = self.tiles.spacing()
        available = self.viewport().width() - 5
        columns = max(1, min(self.MAX_COLUMNS, len(self.order), (available + spacing) // (self.CARD_WIDTH + spacing)))
        if not force and columns == self.columns:
            return
        for card in self.cards.values():
            self.tiles.removeWidget(card)
        for column in range(self.MAX_COLUMNS):
            self.tiles.setColumnStretch(column, int(column < columns))
        self.columns = columns
        for position, station_id in enumerate(self.order):
            self.tiles.addWidget(self.cards[station_id], *divmod(position, columns))
