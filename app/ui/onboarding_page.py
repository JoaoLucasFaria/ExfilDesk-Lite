"""Compact offline first-run setup."""

import sqlite3

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from app.services.pmc_onboarding import initialize_pmc
from app.ui.settings_page import request_progress_replacement
from app.ui.scroll_safe_controls import ScrollSafeComboBox


class OnboardingPage(QScrollArea):
    def __init__(self, progress, settings, transfer, on_complete):
        super().__init__()
        self.progress, self.settings, self.transfer = progress, settings, transfer
        self.on_complete = on_complete
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addStretch()

        card = QFrame()
        card.setObjectName("OnboardingCard")
        card.setMaximumWidth(560)
        card.setStyleSheet("""
            QFrame#OnboardingCard {
                background: #182226;
                border: 1px solid #405348;
                border-radius: 8px;
            }
            QLabel { background: transparent; }
        """)
        centered = QHBoxLayout()
        centered.addStretch(1)
        centered.addWidget(card, 100)
        centered.addStretch(1)
        layout.addLayout(centered)
        layout.addStretch()

        form = QVBoxLayout(card)
        form.setContentsMargins(24, 22, 24, 22)
        form.setSpacing(4)

        title = QLabel("Welcome, PMC.")
        title.setStyleSheet("font-size: 30px; font-weight: bold; color: #bdd393;")
        form.addWidget(title)
        intro = QLabel("Track your progress manually and look up Escape from Tarkov quests and items.")
        intro.setStyleSheet("font-size: 14px; color: #c5d0d2;")
        intro.setWordWrap(True)
        form.addWidget(intro)

        self.profile_name = QLineEdit()
        self.profile_name.setMaxLength(48)
        self.faction = ScrollSafeComboBox()
        self.faction.addItems(("USEC", "BEAR"))
        self.mode = ScrollSafeComboBox()
        self.mode.addItem("PvP", "regular")
        self.mode.addItem("PvE", "pve")
        for caption, field in (
            ("Profile Name (Optional)", self.profile_name),
            ("Faction", self.faction),
            ("Game Mode", self.mode),
        ):
            form.addSpacing(8)
            label = QLabel(caption)
            label.setBuddy(field)
            label.setStyleSheet("font-weight: bold;")
            form.addWidget(label)
            field.setMinimumHeight(34)
            form.addWidget(field)

        form.addSpacing(8)
        level = QLabel("Starting PMC Level")
        level.setStyleSheet("font-weight: bold;")
        form.addWidget(level)
        level_hint = QLabel("1 - You can update your level and progress in My PMC.")
        level_hint.setStyleSheet("color: #a3b2b3;")
        level_hint.setWordWrap(True)
        form.addWidget(level_hint)

        form.addSpacing(12)
        self.start_button = QPushButton("Start Tracking")
        self.start_button.setMinimumHeight(38)
        self.start_button.clicked.connect(self._start)
        form.addWidget(self.start_button)
        self.import_button = QPushButton("Import Existing Progress")
        self.import_button.setMinimumHeight(38)
        self.import_button.clicked.connect(self._import)
        form.addWidget(self.import_button)
        self.message = QLabel()
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        form.addWidget(self.message)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.Resize and self.widget() is not None:
            # Let wrapped text grow downward rather than widening the scroll content.
            self.widget().setMaximumWidth(event.size().width())
        return super().viewportEvent(event)

    def _start(self):
        mode = self.mode.currentData()
        try:
            initialize_pmc(self.progress, self.settings, self.profile_name.text(), self.faction.currentText(), mode)
        except (OSError, ValueError, sqlite3.Error) as error:
            self.message.setText(f"Could not save your profile. {error}")
            return
        self.on_complete(mode)

    def _import(self):
        mode = self.mode.currentData()
        backup = request_progress_replacement(
            self, self.transfer, "Import Existing Progress", self.message.setText, setup_mode=mode,
        )
        if backup is not None:
            self.on_complete(mode)
