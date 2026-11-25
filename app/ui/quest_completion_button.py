"""Inline, two-step quest completion shared by both Companion displays."""

from time import monotonic

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QPushButton


class QuestCompletionButton(QPushButton):
    CONFIRM_TIMEOUT_MS = 6000

    def __init__(self, progress, mode, quest_id, on_completed):
        super().__init__("Complete Task")
        self._progress = progress
        self._mode = mode
        self._quest_id = quest_id
        self._on_completed = on_completed
        self._armed_at = None
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(self.cancel_confirmation)
        self.setToolTip("Click twice to record quest completion.")
        self.clicked.connect(self._confirm)

    def cancel_confirmation(self):
        self._timeout.stop()
        self._armed_at = None
        self.setText("Complete Task")
        self.setStyleSheet("")

    def _confirm(self):
        if not self.isVisible():
            return
        now = monotonic()
        if self._armed_at is None:
            self._armed_at = now
            self.setText("Confirm Complete?")
            self.setStyleSheet("QPushButton { color: #f0d49a; border: 1px solid #bb9459; }")
            self._timeout.start(self.CONFIRM_TIMEOUT_MS)
            return

        elapsed_ms = (now - self._armed_at) * 1000
        if elapsed_ms >= self.CONFIRM_TIMEOUT_MS:
            self.cancel_confirmation()
            return
        if elapsed_ms <= QApplication.doubleClickInterval():
            return

        self.cancel_confirmation()
        if self._progress.complete_pinned_quest(self._mode, self._quest_id):
            self.setEnabled(False)
            self._on_completed()

    def hideEvent(self, event):
        self.cancel_confirmation()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self._armed_at is not None:
            self.cancel_confirmation()
            event.accept()
            return
        super().keyPressEvent(event)
