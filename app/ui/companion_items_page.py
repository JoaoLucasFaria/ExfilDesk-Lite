"""Compact price lookup shared by the in-game and second-screen Companion."""

from datetime import datetime, timezone

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
    QStyle, QVBoxLayout, QWidget,
)

from app.models.game_modes import mode_name
from app.services.flea_market_prices import TTL
from app.ui.market_labels import _quote_age, _rub


def _label(text=""):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class CompanionItemsPage(QWidget):
    quests_requested = Signal()

    def __init__(self, catalog, mode="regular"):
        super().__init__()
        self.catalog = catalog
        self.mode = mode
        self._cards = []
        self._placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)

        self.header = QWidget()
        header = QHBoxLayout(self.header)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(4)
        self.quests_button = QPushButton("← Quests")
        self.quests_button.setAccessibleName("Return to Quests")
        self.quests_button.setProperty("role", "companionAction")
        self.quests_button.clicked.connect(self.quests_requested)
        header.addWidget(self.quests_button)
        self.mode_label = _label()
        self.mode_label.setWordWrap(False)
        self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mode_label.setProperty("role", "companionMuted")
        header.addWidget(self.mode_label, 1)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self._refresh)
        header.addWidget(self.refresh_button)
        root.addWidget(self.header)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search item or short name")
        self.search.setAccessibleName("Search Companion Items")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(0)
        root.addWidget(self.search)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        root.addWidget(self.scroll, 1)

        content = QWidget()
        content.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.content_layout.setContentsMargins(0, 0, 4, 0)
        self.content_layout.setSpacing(4)
        self.status = _label()
        self.status.setProperty("role", "companionMuted")
        self.content_layout.addWidget(self.status)
        self.results = QWidget()
        self.content_layout.addWidget(self.results)
        self.content_layout.addStretch()
        self.scroll.setWidget(content)
        content.setAutoFillBackground(False)

        self._search_timer = QTimer(self, singleShot=True, interval=120)
        self._search_timer.timeout.connect(self._apply_search)
        self.search.textChanged.connect(lambda: self._search_timer.start())
        self._icon_timer = QTimer(self, singleShot=True)
        self._icon_timer.timeout.connect(self._load_icons)
        self.scroll.verticalScrollBar().valueChanged.connect(self._schedule_icons)
        self._age_timer = QTimer(self, interval=60_000)
        self._age_timer.timeout.connect(self._update_prices)
        catalog.prices.updated.connect(self._market_changed)
        catalog.trader_prices.updated.connect(self._traders_changed)
        catalog.pins_changed.connect(self._market_changed)
        catalog.thumbnails.updated.connect(self._schedule_icons)
        catalog.thumbnails.settled.connect(self._schedule_icons)
        self._render()

    def showEvent(self, event):
        super().showEvent(event)
        self.catalog.prices.ensure(self.mode)
        self._render()
        self._age_timer.start()

    def hideEvent(self, event):
        self._age_timer.stop()
        self._search_timer.stop()
        self._icon_timer.stop()
        super().hideEvent(event)

    def set_mode(self, mode):
        if mode != self.mode:
            self.mode = mode
            if self.isVisible():
                self.catalog.prices.ensure(mode)
                self._render()

    def _apply_search(self):
        self.scroll.verticalScrollBar().setValue(0)
        self._render()

    def _refresh(self):
        self.catalog.prices.ensure(self.mode, force=True)

    def _market_changed(self, mode):
        if self.isVisible() and mode == self.mode:
            self._render()

    def _traders_changed(self, mode):
        if self.isVisible() and mode == self.mode:
            self._update_prices()

    def _render(self):
        prices = self.catalog.prices
        snapshot = prices.snapshot(self.mode)
        loading = prices.loading(self.mode)
        error = prices.error(self.mode)
        if loading:
            status = "Refreshing · cached prices" if snapshot else "Loading prices…"
        elif error:
            status = "Offline · cached prices" if snapshot else "Market prices unavailable"
        elif snapshot and datetime.now(timezone.utc).timestamp() - snapshot["downloaded"] >= TTL:
            status = "Cached prices · may be stale"
        elif snapshot:
            status = "Gross prices per unit"
        else:
            status = ""
        self.mode_label.setText(mode_name(self.mode))
        self.status.setText(status)
        self.status.setVisible(bool(status))
        self.status.setToolTip(error or "Flea and trader values are gross prices per unit.")
        self.refresh_button.setEnabled(not loading)
        bar = self.scroll.verticalScrollBar()
        position = bar.value()
        results = QWidget()
        results.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(results)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        pins = self.catalog.pins(self.mode)
        search = self.search.text().strip()
        self._cards = []
        if search:
            heading = _label("Search Results")
            heading.setProperty("role", "companionHeading")
            layout.addWidget(heading)
            matches = self.catalog.search(self.mode, search)
            if not matches:
                layout.addWidget(_label("Loading item catalog…" if loading and not snapshot else "No matching cached items."))
            for item in matches:
                layout.addWidget(self._card(item, item["id"] in pins))
        else:
            layout.addWidget(_label("Search for an item to see its prices."))
        heading = _label("Pinned Items")
        heading.setProperty("role", "companionHeading")
        layout.addWidget(heading)
        if not pins:
            layout.addWidget(_label("Pin an item from your search results."))
        for item_id, name in pins.items():
            layout.addWidget(self._card(self.catalog.item_for_pin(self.mode, item_id, name), True))
        old_results = self.results
        self.content_layout.replaceWidget(old_results, results)
        old_results.hide()
        old_results.setParent(None)
        old_results.deleteLater()
        self.results = results
        self.results.show()
        self.content_layout.activate()
        bar.setValue(position)
        self._update_prices()
        self._schedule_icons()

    def _card(self, item, pinned):
        card = QFrame()
        card.setObjectName("CompanionItem")
        row = QHBoxLayout(card)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(6)
        icon = QLabel()
        icon.setFixedSize(28, 28)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(icon)
        text = QVBoxLayout()
        text.setSpacing(0)
        name = self.catalog.name(item)
        title = _label(name)
        title.setProperty("role", "companionTitle")
        title.setToolTip(name)
        text.addWidget(title)
        flea = _label()
        flea.setProperty("role", "companionPositive")
        text.addWidget(flea)
        trader_price = _label()
        trader_price.setProperty("role", "companionMuted")
        text.addWidget(trader_price)
        age = _label()
        age.setProperty("role", "companionWarning")
        text.addWidget(age)
        row.addLayout(text, 1)
        pin = QPushButton("Unpin" if pinned else "Pin")
        if pinned:
            pin.setProperty("role", "companionAction")
        pin.setToolTip(f"{pin.text()} {name}")
        pin.setAccessibleName(pin.toolTip())
        pin.clicked.connect(lambda: self._toggle_pin(item["id"], name, not pinned))
        row.addWidget(pin, alignment=Qt.AlignmentFlag.AlignTop)
        self._cards.append((card, item, icon, flea, trader_price, age))
        return card

    def _toggle_pin(self, item_id, name, enabled):
        try:
            self.catalog.set_pinned(self.mode, item_id, name, enabled)
        except OSError as error:
            self.status.setText(str(error))
            self.status.show()

    def _update_prices(self):
        now = datetime.now(timezone.utc)
        for _card, item, _icon, flea, trader_price, age in self._cards:
            trader = self.catalog.best_trader(self.mode, item)
            trader_value = f"{_rub(trader['price_rub'])} · {trader['trader']}" if trader else _rub(None)
            flea.setText(f"Flea: {_rub(item.get('price'))}")
            trader_price.setText(f"Best Trader: {trader_value}")
            description, style = _quote_age(item.get("scan"), now)
            stale = description.rsplit(" · ", 1)[-1] if style else ""
            if item.get("price") is not None and description == "Age unknown":
                stale = description
            age.setText(stale)
            age.setVisible(bool(stale))
            age.setStyleSheet(style)

    def _schedule_icons(self, *_):
        if self.isVisible():
            self._icon_timer.start()

    def _load_icons(self):
        if not self.isVisible():
            return
        viewport = self.scroll.viewport()
        for card, item, icon, _flea, _trader_price, _age in self._cards:
            if not viewport.rect().intersects(card.rect().translated(card.mapTo(viewport, card.rect().topLeft()))):
                continue
            image = self.catalog.thumbnails.request(item["id"])
            icon.setPixmap((self._placeholder if image.isNull() else image).pixmap(26, 26))
