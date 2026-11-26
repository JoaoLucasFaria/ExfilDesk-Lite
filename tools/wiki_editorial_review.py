"""Edit the active Wiki Baseline by exception, using the same profile as the app."""

import argparse
import json
from pathlib import Path

from PySide6.QtCore import QMimeData, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QDrag, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from app.services.profile_storage import user_data_root
from app.ui.guide_viewer import GuideDialog
from tools.editorial_review_store import effective_catalog

ROOT = Path(__file__).resolve().parents[1]


class Handle(QPushButton):
    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            data = QMimeData()
            data.setData("application/x-exfildesk-image", str(self.parent().index).encode())
            drag = QDrag(self)
            drag.setMimeData(data)
            drag.exec(Qt.DropAction.MoveAction)


class Cards(QWidget):
    def __init__(self, move):
        super().__init__()
        self.move = move
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-exfildesk-image"):
            event.acceptProposedAction()

    def dropEvent(self, event):
        source = int(bytes(event.mimeData().data("application/x-exfildesk-image")))
        y = event.position().y()
        target = sum(self.layout().itemAt(i).widget().geometry().center().y() < y
                     for i in range(self.layout().count()))
        self.move(source, target - (source < target))
        event.acceptProposedAction()


class WikiEditorialReview(QWidget):
    def __init__(self, catalog, images):
        super().__init__()
        self.catalog, self.images = catalog, images
        self.edition = None
        self.quest = None
        self.original = []
        self.rows = []
        self.cards = []
        self.expected = {}
        self.batches = []
        self.setWindowTitle("ExfilDesk LITE · Editorial Review")
        self.resize(1040, 740)
        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.button(actions, "Activate Wiki Baseline", self.activate)
        self.button(actions, "Restore Previous Source", self.deactivate)
        actions.addStretch()
        nav = QHBoxLayout()
        layout.addLayout(nav)
        self.batch = QComboBox()
        self.quests = QComboBox()
        nav.addWidget(self.batch)
        nav.addWidget(self.quests, 1)
        self.button(nav, "Next Quest", self.next_quest)
        state = QHBoxLayout()
        layout.addLayout(state)
        self.status = QLabel()
        state.addWidget(self.status, 1)
        self.rollback_button = self.button(state, "Undo Previous Correction", self.rollback)
        self.apply_button = self.button(state, "Apply Changes", self.apply)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        layout.addWidget(self.scroll, 1)
        self.scroll.verticalScrollBar().valueChanged.connect(self.visible_images)
        self.batch.currentIndexChanged.connect(self.select_batch)
        self.quests.currentIndexChanged.connect(self.select_quest)
        self.reload()

    @staticmethod
    def button(layout, title, action):
        button = QPushButton(title)
        layout.addWidget(button)
        button.clicked.connect(action)
        return button

    def reload(self):
        label, source = self.catalog.source()
        self.edition = self.catalog.wiki.active() if label == "Wiki Baseline" else None
        names = {}
        if self.edition:
            manifest = self.catalog.wiki.root / "editions" / f"{self.edition}.json"
            names = {quest: guide.get("name") or quest for quest, guide in json.loads(manifest.read_bytes())["guides"].items()}
        ids = sorted(names, key=lambda quest: (names[quest].casefold(), quest))
        self.batches = [[(names[quest], quest) for quest in ids[i:i + 10]] for i in range(0, len(ids), 10)]
        with QSignalBlocker(self.batch):
            self.batch.clear()
            self.batch.addItems([f"Batch {i + 1}" for i in range(len(self.batches))])
        self.original = []
        self.rows = []
        self.active_batch = -1
        self.select_batch(self.batch.currentIndex())

    def select_batch(self, index):
        if not self.can_leave():
            with QSignalBlocker(self.batch):
                self.batch.setCurrentIndex(self.active_batch)
            return
        self.active_batch = index
        with QSignalBlocker(self.quests):
            self.quests.clear()
            if index >= 0:
                for name, quest in self.batches[index]:
                    self.quests.addItem(name, quest)
        self.open_quest(self.quests.currentData())

    def select_quest(self, index):
        if not self.can_leave():
            with QSignalBlocker(self.quests):
                self.quests.setCurrentIndex(self.quests.findData(self.quest))
            return
        self.open_quest(self.quests.itemData(index))

    def next_quest(self):
        if self.quests.currentIndex() + 1 < self.quests.count():
            self.quests.setCurrentIndex(self.quests.currentIndex() + 1)
        elif self.batch.currentIndex() + 1 < self.batch.count():
            self.batch.setCurrentIndex(self.batch.currentIndex() + 1)

    def open_quest(self, quest):
        self.quest = quest
        self.expected = self.catalog.wiki.correction(self.edition, quest) if quest else {}
        guide = self.catalog.lookup({"id": quest}) if quest else None
        self.original = [dict(image) for image in guide.images] if guide else []
        self.rows = [dict(image) for image in self.original]
        self.render()

    def render(self):
        content = Cards(self.move)
        layout = QVBoxLayout(content)
        self.cards = []
        for index, image in enumerate(self.rows):
            card = QWidget()
            card.index = index
            item = QHBoxLayout(card)
            preview = QPushButton("Loading preview")
            preview.setFixedSize(320, 180)
            preview.clicked.connect(lambda _=False, row=image: self.enlarge(row))
            item.addWidget(preview)
            right = QVBoxLayout()
            item.addLayout(right, 1)
            right.addWidget(Handle(f"{index + 1}   Drag to reorder", card))
            meta = image.get("wiki_baseline", {})
            flags = ["Missing Caption" if flag == "Wiki caption unavailable" else flag
                     for flag in meta.get("issues", [])]
            source = QLabel(" · ".join(flags) or "Wiki Baseline")
            source.setToolTip("\n".join(str(meta[key]) for key in ("page", "revision_url", "timestamp") if meta.get(key)))
            right.addWidget(source)
            caption = QPlainTextEdit(image.get("description", ""))
            caption.setPlaceholderText("Wiki caption unavailable")
            caption.setMaximumHeight(96)
            caption.textChanged.connect(lambda row=image, field=caption: self.edit(row, field.toPlainText()))
            right.addWidget(caption)
            layout.addWidget(card)
            self.cards.append((card, preview, image["url"]))
        self.scroll.setWidget(content)
        self.update_status()
        QTimer.singleShot(0, self.visible_images)

    def visible_images(self):
        top = self.scroll.verticalScrollBar().value()
        bottom = top + self.scroll.viewport().height()
        for card, preview, url in self.cards:
            if preview.property("requested") or card.y() > bottom + 180 or card.y() + card.height() < top - 180:
                continue
            preview.setProperty("requested", True)
            self.images.load(url, lambda path, error, button=preview: self.preview_ready(button, path))

    def preview_ready(self, button, path):
        from shiboken6 import isValid
        from PySide6.QtGui import QIcon
        if not isValid(button):
            return
        if path:
            reader = QImageReader(str(path))
            reader.setScaledSize(reader.size().scaled(button.size(), Qt.AspectRatioMode.KeepAspectRatio))
            pixmap = QPixmap.fromImage(reader.read())
            button.setIcon(QIcon(pixmap))
            button.setIconSize(button.size())
        button.setText("" if path else "Image unavailable")

    def enlarge(self, row):
        GuideDialog(self.quests.currentText(), [row], self.images, self).exec()

    def edit(self, row, value):
        row["description"] = value
        self.update_status()

    def move(self, source, target):
        if not 0 <= source < len(self.rows) or not 0 <= target < len(self.rows):
            return
        scroll = self.scroll.verticalScrollBar().value()
        self.rows.insert(target, self.rows.pop(source))
        self.render()
        self.scroll.verticalScrollBar().setValue(scroll)

    def changes(self):
        return self.rows != self.original

    def update_status(self):
        self.apply_button.setEnabled(self.changes())
        self.rollback_button.setEnabled(bool(self.expected.get("history")) and not self.changes())
        correction = self.expected.get("current", {})
        text = "Modified" if self.changes() else (
            "Customized" if any(correction.values()) else "Wiki Baseline" if self.quest else "Activate a local Wiki edition to begin."
        )
        self.status.setText(text)

    def confirm(self, title, message):
        return QMessageBox.question(self, title, message, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                    QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes

    def can_leave(self):
        return not self.changes() or self.confirm("Discard changes", "Discard the unapplied caption or order changes?")

    def apply(self):
        if self.changes():
            self.write(lambda: self.catalog.wiki.apply(self.edition, self.quest, self.rows, self.expected))

    def rollback(self):
        if not self.changes() and self.confirm("Undo correction", "Restore the previous correction for this quest?"):
            self.write(lambda: self.catalog.wiki.rollback(self.edition, self.quest, self.expected))

    def write(self, action):
        try:
            action()
            self.open_quest(self.quest)
        except (OSError, ValueError, KeyError) as error:
            self.status.setText(str(error))

    def activate(self):
        if not self.can_leave():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose a local Wiki Baseline edition",
                                             str(ROOT / "test-output/wiki-baseline"), "JSON files (*.json)")
        if not path:
            return
        try:
            payload = json.loads(Path(path).read_bytes())
            if self.confirm("Activate Wiki Baseline", "Use this local edition for Quests and Companion in this profile?"):
                self.catalog.wiki.activate(payload)
                self.reload()
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.status.setText(str(error))

    def deactivate(self):
        if self.edition and self.can_leave() and self.confirm("Restore Previous Source", "Restore the previous catalog precedence?"):
            try:
                self.catalog.wiki.deactivate()
                self.reload()
            except (OSError, ValueError) as error:
                self.status.setText(str(error))

    def closeEvent(self, event):
        if not self.can_leave():
            event.ignore()


def main():
    from tools.editorial_review import ReviewImages, STYLE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=user_data_root() / "profile")
    args = parser.parse_args()
    app = QApplication([])
    app.setStyleSheet(STYLE)
    images = ReviewImages(ROOT / "test-output/editorial-review/images", ROOT / "cache/guide_images", app)
    window = WikiEditorialReview(effective_catalog(args.profile), images)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
