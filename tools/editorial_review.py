"""Start the development-only Editorial Review window."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from PySide6.QtCore import QSize, QSignalBlocker, Qt
from PySide6.QtGui import QIcon, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from app.branding import APP_NAME
from app.models.guide_catalog import GUIDES_DIR
from app.services.guide_images import GuideImageCache
from app.services.profile_storage import user_data_root
from app.ui.guide_viewer import GuideDialog, GuideGallery
from tools.editorial_review_store import ReviewStore, atomic_write, effective_catalog, editorial_status, json_bytes
from tools.wiki_caption_batch import apply_batch, batch_plan, prepare_wiki_captions, rollback_batch

ROOT = Path(__file__).resolve().parents[1]
ROLE = Qt.ItemDataRole.UserRole

STYLE = """
QWidget { background: #12191d; color: #e6ecef; font-family: 'Segoe UI'; font-size: 13px; }
QLabel#heading { color: #bdd393; font-weight: bold; font-size: 24px; }
QPushButton, QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QListWidget {
    background: #1b252b; border: 1px solid #405348; border-radius: 5px; padding: 6px;
}
QPushButton:hover, QListWidget::item:selected { background: #354b40; }
QPushButton:disabled { color: #829092; }
QListWidget::item { padding: 5px; }
QSplitter::handle { background: #263238; }
"""


def task_index(cache):
    tasks = {}
    for mode in ("regular", "pve"):
        try:
            rows = json.loads((cache / f"tasks_{mode}.json").read_bytes())
        except (OSError, ValueError):
            continue
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and isinstance(row.get("id"), str):
                    tasks.setdefault(row["id"], row)
    return tasks


class ReviewImages(GuideImageCache):
    def __init__(self, destination, checkout_cache, parent):
        super().__init__(destination, parent)
        self.checkout_cache = checkout_cache

    def load(self, url, callback):
        path = self.checkout_cache / (hashlib.sha256(url.encode()).hexdigest() + ".img")
        if path.is_file() and QImageReader(str(path)).canRead():
            callback(path, None)
        else:
            super().load(url, callback)


class EditorialReview(QWidget):
    def __init__(self, store, catalog, images=None, wiki_report=None):
        super().__init__()
        self.store, self.catalog = store, catalog
        self.wiki_report = wiki_report or {}
        try:
            rows = json.loads((store.state / "wiki-decisions.json").read_text(encoding="utf-8"))
            self.local_wiki = {(row["quest_id"], row["url"]): row for row in rows}
        except (OSError, ValueError, TypeError, KeyError):
            self.local_wiki = {}
        self.images = images if images is not None else ReviewImages(
            store.state / "images", ROOT / "cache" / "guide_images", self,
        )
        self.batches = store.batches()
        self.document = None
        self.gallery = None
        self.quest_id = None
        self.batch_index = 0
        self.thumbnails = {}
        self.generation = 0
        self.setWindowTitle(f"{APP_NAME} - Editorial Review")
        self.setStyleSheet(STYLE)
        self.resize(1420, 830)
        self._build()
        self._resume()

    def _build(self):
        layout = QVBoxLayout(self)
        heading = QLabel("Editorial Review")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        self.progress = QLabel()
        layout.addWidget(self.progress)
        panes = QSplitter()
        layout.addWidget(panes, 1)

        sidebar = QWidget()
        side = QVBoxLayout(sidebar)
        self.batch = QComboBox()
        self.batch.addItems([name for name, _ in self.batches])
        self.batch.addItem(f"Without a guide ({len(self.store.missing())})")
        if self.store.invalid:
            self.batch.addItem(f"Invalid guides ({len(self.store.invalid)})")
        side.addWidget(self.batch)
        self.quests = QListWidget()
        self.quests.setWordWrap(True)
        side.addWidget(self.quests, 1)
        self._button(side, "Next quest", self.next_quest)
        self._button(side, "Prepare Wiki Captions", self.prepare_wiki_batch)
        self._button(side, "Apply Suggestions to Batch", self.apply_wiki_batch)
        self._button(side, "Roll Back Wiki Batch", self.rollback_wiki_batch)
        panes.addWidget(sidebar)

        center = QWidget()
        self.center = QVBoxLayout(center)
        self.source = QLabel()
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setWordWrap(True)
        self.source.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.center.addWidget(self.source)
        previews = QHBoxLayout()
        self.checkout_preview = self._button(previews, "Preview editorial draft", self.preview_checkout)
        self.effective_preview = self._button(previews, "Preview effective source", self.preview_effective)
        self.center.addLayout(previews)
        self.sequence = QListWidget()
        self.sequence.setFlow(QListWidget.Flow.LeftToRight)
        self.sequence.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.sequence.setDragDropOverwriteMode(False)
        self.sequence.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.sequence.setIconSize(QSize(96, 58))
        self.sequence.setFixedHeight(113)
        self.center.addWidget(self.sequence)
        self.gallery_holder = QVBoxLayout()
        self.center.addLayout(self.gallery_holder, 1)
        panes.addWidget(center)

        editor_scroll = QScrollArea()
        editor_scroll.setWidgetResizable(True)
        self.editor = QWidget()
        editor_scroll.setWidget(self.editor)
        edit = QVBoxLayout(self.editor)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.title = QLineEdit()
        self.caption = QPlainTextEdit()
        self.caption.setFixedHeight(110)
        self.kind = QComboBox()
        self.kind.setEditable(True)
        self.kind.addItems(["", "map", "overview", "location", "route", "extract", "item_spot",
                            "alternative_spawn", "item_icon"])
        self.objective = QComboBox()
        self.objective.setEditable(True)
        self.stage = QLineEdit()
        self.position = QSpinBox()
        self.position.setMinimum(1)
        self.position.setKeyboardTracking(False)
        self.review = QComboBox()
        self.review.addItems(["Unmarked", "Pending", "Reviewed"])
        self.note = QPlainTextEdit()
        self.note.setFixedHeight(75)
        for name, field in (
            ("Title", self.title), ("Caption", self.caption), ("Image type", self.kind),
            ("Objective ID", self.objective), ("Step label", self.stage), ("Position in sequence", self.position),
            ("Review status", self.review), ("Issue notes", self.note),
        ):
            form.addRow(name, field)
        edit.addLayout(form)
        self.caption_origin = QLabel()
        self.caption_origin.setWordWrap(True)
        edit.addWidget(self.caption_origin)
        self.compare_wiki = self._button(edit, "Compare Wiki caption", self.compare_wiki_caption)
        if self.wiki_report:
            self._button(edit, "Next manual caption gap", self.next_manual_caption_gap)
        self._button(edit, "Normalize order", self.normalize)
        self._button(edit, "Save Draft", self.save)
        self._button(edit, "Approve Quest", self.approve)
        self._button(edit, "Revert Unsaved Changes", self.revert)
        edit.addStretch()
        panes.addWidget(editor_scroll)
        panes.setSizes([270, 810, 340])
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        layout.addWidget(self.feedback)

        self.batch.currentIndexChanged.connect(self.select_batch)
        self.quests.currentRowChanged.connect(self.select_quest)
        self.sequence.currentRowChanged.connect(self.select_image)
        self.sequence.model().rowsMoved.connect(self.reorder_from_list)
        self.position.valueChanged.connect(self.move_selected)
        self.title.textEdited.connect(lambda text: self.edit_field("title", text))
        self.caption.textChanged.connect(lambda: self.edit_field("description", self.caption.toPlainText()))
        self.kind.editTextChanged.connect(lambda text: self.edit_field("image_type", text))
        self.objective.editTextChanged.connect(lambda text: self.edit_field("objective_id", text))
        self.stage.textEdited.connect(lambda text: self.edit_field("stage", text))
        self.review.currentIndexChanged.connect(
            lambda index: self.edit_field("visual_review", ("", "pending", "verified")[index]))
        self.note.textChanged.connect(lambda: self.edit_field("editorial_note", self.note.toPlainText()))
        for key, action in (
            ("Alt+Left", lambda: self.step_image(-1)), ("Alt+Right", lambda: self.step_image(1)),
            ("Ctrl+J", self.next_quest), ("Ctrl+S", self.save), ("Ctrl+R", self.mark_reviewed),
        ):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)

    @staticmethod
    def _button(layout, label, action):
        button = QPushButton(label)
        button.clicked.connect(action)
        layout.addWidget(button)
        return button

    def _resume(self):
        previous = self.store.last.get("quest_id")
        target = next((i for i, (_, batch) in enumerate(self.batches) if previous in batch), 0)
        with QSignalBlocker(self.batch):
            self.batch.setCurrentIndex(target)
        self.show_batch(target, previous)

    def can_leave(self):
        return not (self.document and self.document.dirty) or self.confirm_discard()

    def confirm_discard(self):
        return QMessageBox.question(
            self, "Discard unsaved edits?", "Save a draft to keep your edits, or discard them.",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Discard

    def show_batch(self, index, wanted=None):
        self.batch_index = index
        self.quest_id = None
        self.document = None
        with QSignalBlocker(self.quests):
            self.quests.clear()
            if index < len(self.batches):
                quest_ids = self.batches[index][1]
                for q in quest_ids:
                    self.add_quest(q)
            elif index == len(self.batches):
                quest_ids = self.store.missing()
                for q in quest_ids:
                    self.quests.addItem(f"{self.store.tasks[q].get('name', q)}\n{q}\nNo guide")
            else:
                quest_ids = list(self.store.invalid)
                for q in quest_ids:
                    self.quests.addItem(f"{q}\nInvalid guide")
        if quest_ids:
            self.quests.setCurrentRow(quest_ids.index(wanted) if wanted in quest_ids else 0)
        else:
            self.load_quest(None)
        self.update_progress()

    def add_quest(self, quest_id):
        item = QListWidgetItem(self.quest_label(quest_id))
        item.setData(ROLE, quest_id)
        self.quests.addItem(item)

    def quest_label(self, quest_id):
        name, total, reviewed, status, pending = self.store.summaries[quest_id]
        return f"{name}\n{quest_id}\n{reviewed}/{total} reviewed | {status} | {pending} issues"

    def select_batch(self, index):
        if self.can_leave():
            self.show_batch(index)
        else:
            with QSignalBlocker(self.batch):
                self.batch.setCurrentIndex(self.batch_index)

    def select_quest(self, row):
        item = self.quests.item(row)
        quest_id = item.data(ROLE) if item else None
        if self.can_leave():
            self.load_quest(quest_id)
        else:
            for index in range(self.quests.count()):
                if self.quests.item(index).data(ROLE) == self.quest_id:
                    with QSignalBlocker(self.quests):
                        self.quests.setCurrentRow(index)
                    break

    def load_quest(self, quest_id):
        self.quest_id = quest_id
        self.document = None
        self.feedback.clear()
        if quest_id:
            try:
                self.document = self.store.open(quest_id)
                self.store.remember(quest_id)
            except (OSError, ValueError) as error:
                self.feedback.setText(str(error))
        self.generation += 1
        self.thumbnails.clear()
        self.rebuild_images()
        self.describe_source()

    def update_progress(self):
        ids = self.batches[self.batch_index][1] if self.batch_index < len(self.batches) else []
        approved = sum(self.store.summaries[q][3] == "Approved" for q in ids)
        total = len(self.store.summaries)
        overall = sum(row[3] == "Approved" for row in self.store.summaries.values())
        self.progress.setText(f"Batch {approved}/{len(ids)} approved | Overall {overall}/{total} approved | "
                              f"{total - overall} guides remaining")

    def describe_source(self):
        self.checkout_preview.setEnabled(bool(self.document and self.document.images))
        self.effective_preview.setEnabled(bool(self.document))
        if not self.document:
            self.source.setText("Select a quest with a valid checkout guide.")
            return
        label, source = self.catalog.source()
        target = {"id": self.quest_id}
        effective = self.catalog.lookup(target)
        images = self.document.player_images()
        local_order = [i["url"] for i in images]
        effective_order = [i["url"] for i in effective.images]
        imported = (self.catalog.personal or {}).get(self.quest_id)
        differences = []
        local_draft = self.document.path.parent != self.store.guides
        try:
            checkout_images = self.store.open_checkout(self.quest_id).player_images() if local_draft else images
        except (OSError, ValueError):
            checkout_images = None
            differences.append("Checkout guide is unavailable.")
        if checkout_images is not None and effective.images != checkout_images:
            differences.append("Effective guide differs from the checkout draft.")
        if local_draft and effective.images != images:
            differences.append("Effective guide differs from the local Wiki draft.")
        if imported is not None and imported.images != checkout_images:
            differences.append("The imported copy for this quest differs.")
        location = f" ({source})" if isinstance(source, Path) else ""
        comparison = ""
        if effective_order != local_order:
            titles = " > ".join(str(i.get("title") or "Untitled") for i in effective.images)
            comparison = f"\nEffective sequence: {titles or 'No guide'}"
        self.source.setText(
            f"{'Local Wiki draft, review only' if local_draft else 'Editing'}: "
            f"{self.document.path}\nEffective source: {label}{location}"
            f"{comparison}\n{' '.join(differences)}".rstrip()
        )

    def prepare_wiki_batch(self):
        try:
            prepared = prepare_wiki_captions(self.store, self.wiki_report)
            descriptions = sum(bool(row.get("suggested_description"))
                               for rows in prepared["guides"].values() for row in rows)
            self.feedback.setText(f"{descriptions} description suggestions prepared for local review.")
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.feedback.setText(str(error))

    def apply_wiki_batch(self):
        if self.batch_index >= len(self.batches):
            return
        if self.document and self.document.dirty:
            self.feedback.setText("Save your manual draft before applying Wiki suggestions.")
            return
        quests = self.batches[self.batch_index][1]
        try:
            path = self.store.state / "wiki-prepared.json"
            if not path.is_file():
                raise ValueError("Run Prepare Wiki Captions first.")
            prepared = json.loads(path.read_bytes())
            plan = batch_plan(self.store, prepared, quests, self.local_wiki)
            if not plan:
                self.feedback.setText("This batch has no eligible Wiki suggestions.")
                return
            descriptions = sum("description" in fields for _, _, changes in plan.values() for _, _, fields in changes)
            titles = sum("title" in fields for _, _, changes in plan.values() for _, _, fields in changes)
            dialog = QMessageBox(self)
            dialog.setWindowTitle("Apply Suggestions to Batch")
            dialog.setTextFormat(Qt.TextFormat.PlainText)
            dialog.setText(f"Apply {descriptions} descriptions and {titles} titles across {len(plan)} quests "
                           "to local review drafts?")
            dialog.setDetailedText("\n".join(
                f"{self.store.summaries[quest][0]} · image {position}\n{field}: {before[field] or '(empty)'} → {value}"
                for quest, (_, _, changes) in plan.items()
                for position, before, fields in changes for field, value in fields.items()
            ))
            dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
            dialog.setDefaultButton(QMessageBox.StandardButton.Cancel)
            if dialog.exec() == QMessageBox.StandardButton.Yes:
                apply_batch(self.store, quests, plan)
                self.reload_wiki_batch(quests)
                self.feedback.setText(f"{descriptions} descriptions applied to local drafts. Visual review is pending.")
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.feedback.setText(str(error))

    def rollback_wiki_batch(self):
        if self.batch_index >= len(self.batches) or not self.can_leave():
            return
        quests = self.batches[self.batch_index][1]
        if QMessageBox.question(self, "Roll Back Wiki Batch", "Restore the checkout view and archive the local drafts, including saved edits?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        try:
            rollback_batch(self.store, quests)
            self.reload_wiki_batch(quests)
            self.feedback.setText("Wiki batch rolled back. The archived drafts and backups are available locally.")
        except (OSError, ValueError) as error:
            self.feedback.setText(str(error))

    def reload_wiki_batch(self, quests):
        for quest in quests:
            self.store.refresh(quest)
        self.show_batch(self.batch_index, self.quest_id)

    def rebuild_images(self, row=0):
        if self.gallery:
            self.gallery.cancel_pending()
            self.gallery_holder.removeWidget(self.gallery)
            self.gallery.deleteLater()
            self.gallery = None
        images = self.document.images if self.document else []
        self.editor.setEnabled(bool(images))
        with QSignalBlocker(self.sequence):
            self.sequence.clear()
            for index, image in enumerate(images):
                item = QListWidgetItem()
                item.setData(ROLE, index)
                self.sequence.addItem(item)
                self.set_thumbnail_label(item, index, image)
            if images:
                self.sequence.setCurrentRow(row)
        if not images:
            return
        self.gallery = GuideGallery(self.store.summaries[self.quest_id][0], images, self.images)
        self.gallery_holder.addWidget(self.gallery)
        self.gallery.image_changed.connect(self.gallery_selected)
        self.select_image(row)
        for url in dict.fromkeys(image["url"] for image in images):
            if url not in self.thumbnails:
                self.thumbnails[url] = (QIcon(), "Loading")
                self.images.load(url, lambda path, error, key=url, g=self.generation:
                                 self.thumbnail_loaded(g, key, path, error))

    def set_thumbnail_label(self, item, index, image):
        icon, status = self.thumbnails.get(image["url"], (QIcon(), ""))
        title = str(image.get("title") or "Untitled")
        item.setText(f"{index + 1:02d}")
        item.setToolTip(f"{title}\n{status}" if status else title)
        item.setIcon(icon)
        if status == "Unavailable":
            item.setText(f"{index + 1:02d} !")
        item.setSizeHint(QSize(107, 83))

    def thumbnail_loaded(self, generation, url, path, error):
        if generation != self.generation or not self.document:
            return
        pixmap = QPixmap()
        if path and not error:
            reader = QImageReader(str(path))
            size = reader.size()
            if size.isValid():
                reader.setScaledSize(size.scaled(QSize(96, 58), Qt.AspectRatioMode.KeepAspectRatio))
                pixmap = QPixmap.fromImage(reader.read())
        self.thumbnails[url] = (QIcon(pixmap), "" if not pixmap.isNull() else "Unavailable")
        for index, image in enumerate(self.document.images):
            if image["url"] == url:
                self.set_thumbnail_label(self.sequence.item(index), index, image)

    def gallery_selected(self, row):
        with QSignalBlocker(self.sequence):
            self.sequence.setCurrentRow(row)
        self.fill_editor(row)

    def select_image(self, row):
        if not self.gallery or row < 0:
            return
        if row != self.gallery.index:
            self.gallery.index = row
            self.gallery.show_image()
        else:
            self.fill_editor(row)

    def fill_editor(self, row):
        image = self.document.images[row]
        for widget, key in ((self.title, "title"), (self.caption, "description"), (self.kind, "image_type"),
                            (self.objective, "objective_id"), (self.stage, "stage"), (self.note, "editorial_note")):
            value = image.get(key)
            value = value if isinstance(value, str) else ""
            with QSignalBlocker(widget):
                if widget is self.objective:
                    widget.clear()
                    widget.addItem("")
                    task = self.store.tasks.get(self.quest_id, {})
                    widget.addItems(list(dict.fromkeys(o["id"] for o in task.get("objectives") or []
                                                       if isinstance(o, dict) and isinstance(o.get("id"), str))))
                if isinstance(widget, QComboBox):
                    widget.setEditText(value)
                elif isinstance(widget, QPlainTextEdit):
                    widget.setPlainText(value)
                else:
                    widget.setText(value)
        with QSignalBlocker(self.position), QSignalBlocker(self.review):
            self.position.setMaximum(len(self.document.images))
            self.position.setValue(row + 1)
            self.review.setCurrentIndex({"pending": 1, "verified": 2}.get(str(image.get("visual_review")), 0))
        self.update_caption_origin(image)

    def wiki_row(self, image):
        rows = self.wiki_report.get("guides", {}).get(self.quest_id, {}).get("rows", [])
        matches = [row for row in rows if row.get("url") == image.get("url") and image.get("url")]
        return matches[0] if len(matches) == 1 else None

    def next_manual_caption_gap(self):
        if not self.document or self.document.data.get("editorial_review", {}).get("approved_sha256"):
            return
        selected = self.sequence.currentRow()
        images = self.document.images
        for offset in range(1, len(images) + 1):
            index = (selected + offset) % len(images)
            image = images[index]
            row = self.wiki_row(image)
            if (row and row.get("manual_description_gap") and image.get("description", "") == row["current"]
                    and image.get("caption_origin") != "Manually Edited" and image.get("visual_review") != "verified"):
                self.sequence.setCurrentRow(index)
                return
        self.feedback.setText("No manual caption gaps from the audit in this quest.")

    def update_caption_origin(self, image):
        row = self.wiki_row(image)
        decision = self.local_wiki.get((self.quest_id, image.get("url")), {})
        origin = "Wiki Imported (local suggestion)" if decision.get("fields") and row and decision.get("row") == row else image.get("caption_origin")
        if not origin:
            origin = "Editorially Prepared" if image.get("description") else "Needs Review"
        state = editorial_status(self.document.data)
        label = "Approved" if state == "Approved" or (row and row.get("approved")) else (
            "Needs Review" if image.get("visual_review") != "verified" else "Visually Reviewed"
        )
        provenance = image.get("wiki_caption")
        history = " | Check historical wording" if isinstance(provenance, dict) and provenance.get(
            "possible_historical_text"
        ) else ""
        self.caption_origin.setText(f"Caption source: {origin} | {label}{history}")
        self.compare_wiki.setEnabled(row is not None)

    def compare_wiki_caption(self):
        index = self.sequence.currentRow()
        if not self.document or index < 0:
            return
        image = self.document.images[index]
        row = self.wiki_row(image)
        if row is None:
            return
        decision = self.local_wiki.get((self.quest_id, image.get("url")), {})
        dismissed = "rejected" in decision and decision["rejected"] == row.get("revision")
        candidates = "\n".join(c for c in row.get("caption_candidates", []) if c) or "No usable gallery caption."
        report_rights = self.wiki_report.get("rights", {})
        protected = (row.get("protected") or self.document.data.get("editorial_review", {}).get("approved_sha256")
                     or image.get("visual_review") == "verified"
                     or image.get("caption_origin") == "Manually Edited")
        changes = {}
        if not protected and image.get("description", "") == row.get("current") and not dismissed:
            if row.get("suggested_description"):
                changes["description"] = row["suggested_description"]
            if row.get("suggested_title") and not image.get("title"):
                changes["title"] = row["suggested_title"]
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Wiki caption comparison")
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(
            f"{row['match']} | {row['quality']}\n\n"
            f"Current: {image.get('description') or 'No caption'}\n\nWiki: {candidates}\n\n"
            f"Source: {row.get('source') or 'Unavailable'}\n"
            f"Revision: {row.get('revision_url') or 'Unavailable'}\n"
            f"Suggested Wiki position: {', '.join(map(str, row.get('wiki_order', []))) or 'Unavailable'}\n"
            f"Freshness: {row.get('freshness') or 'Unverified'}\n"
            f"{report_rights.get('statement', 'License unverified')} | Local review only"
        )
        accept = None
        reject = None
        if changes:
            accept = dialog.addButton("Accept for local review", QMessageBox.ButtonRole.AcceptRole)
            reject = dialog.addButton("Reject suggestion", QMessageBox.ButtonRole.DestructiveRole)
        dialog.addButton(QMessageBox.StandardButton.Close)
        dialog.exec()
        clicked = dialog.clickedButton()
        if accept is not None and clicked == accept:
            # Keep source text in local review material until redistribution is cleared.
            self.feedback.setText("Wiki suggestion accepted for local review.")
            self.local_wiki[(self.quest_id, image["url"])] = {"fields": changes, "row": row, "rights": report_rights}
            self.persist_local_wiki()
        elif reject is not None and clicked == reject:
            self.local_wiki[(self.quest_id, image["url"])] = {"rejected": row.get("revision")}
            self.persist_local_wiki()
            self.feedback.setText("Wiki suggestion rejected for local review.")
        self.update_caption_origin(image)
        # The player gallery continues to preview the actual guide.

    def persist_local_wiki(self):
        rows = [{"quest_id": quest, "url": url, **entry} for (quest, url), entry in self.local_wiki.items()]
        try:
            atomic_write(self.store.state / "wiki-decisions.json", json_bytes(rows))
        except OSError as error:
            self.feedback.setText(f"Could not save Wiki decision: {error}")

    def edit_field(self, key, value):
        row = self.sequence.currentRow()
        if self.document and row >= 0:
            image = self.document.images[row]
            if value:
                image[key] = value
            else:
                image.pop(key, None)
            if key in ("title", "description"):
                image["caption_origin"] = "Manually Edited"
                self.update_caption_origin(image)
            self.gallery.refresh_metadata()
            self.set_thumbnail_label(self.sequence.item(row), row, image)
            self.feedback.setText("Unsaved edits." if self.document.dirty else "")

    def reorder_from_list(self, *_):
        if not self.document:
            return
        rows = [self.sequence.item(i).data(ROLE) for i in range(self.sequence.count())]
        if any(type(row) is not int for row in rows) or sorted(rows) != list(range(len(self.document.images))):
            self.rebuild_images()
            return
        images = self.document.images
        images[:] = [images[index] for index in rows]
        self.normalize()

    def move_selected(self, position):
        row = self.sequence.currentRow()
        if self.document and row >= 0 and row != position - 1:
            self.document.move(row, position - 1)
            self.rebuild_images(position - 1)
            self.describe_source()
            self.feedback.setText("Unsaved order.")

    def normalize(self):
        if self.document and self.document.images:
            row = max(0, self.sequence.currentRow())
            self.document.normalize_order()
            self.rebuild_images(row)
            self.describe_source()
            self.feedback.setText("Unsaved order." if self.document.dirty else "")

    def step_image(self, offset):
        row = self.sequence.currentRow() + offset
        if 0 <= row < self.sequence.count():
            self.sequence.setCurrentRow(row)

    def mark_reviewed(self):
        if self.editor.isEnabled():
            self.review.setCurrentIndex(2)

    def next_quest(self):
        row = self.quests.currentRow() + 1
        if row < self.quests.count():
            self.quests.setCurrentRow(row)
        elif self.batch_index + 1 < len(self.batches):
            self.batch.setCurrentIndex(self.batch_index + 1)

    def revert(self):
        if self.document and self.document.dirty and self.confirm_discard():
            self.document.revert()
            self.rebuild_images()
            self.describe_source()
            self.feedback.setText("Unsaved edits discarded.")

    def approve(self):
        if not self.document:
            return
        if QMessageBox.question(self, "Approve quest?", "Record your editorial approval for this sequence?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes:
            self.save(approved=True)

    def save(self, *, approved=False):
        if not self.document:
            return
        try:
            self.document.save(self.store.state / "backups", approve=approved)
            self.store.refresh(self.quest_id)
        except (OSError, ValueError) as error:
            self.feedback.setText(str(error))
            return
        self.quests.currentItem().setText(self.quest_label(self.quest_id))
        self.update_progress()
        self.rebuild_images(max(0, self.sequence.currentRow()))
        self.describe_source()
        self.feedback.setText(f"Saved | {editorial_status(self.document.data)}")

    def preview(self, images, title):
        if images:
            dialog = GuideDialog(title, list(images), self.images, self)
            dialog.exec()
        else:
            self.feedback.setText("This source has no playable images for the selected quest.")

    def preview_checkout(self):
        if self.document:
            self.preview(self.document.player_images(), "Editorial draft")

    def preview_effective(self):
        if self.document:
            self.preview(self.catalog.lookup({"id": self.quest_id}).images, self.catalog.source()[0])

    def closeEvent(self, event):
        if not self.can_leave():
            event.ignore()
            return
        if self.gallery:
            self.gallery.cancel_pending()
        self.generation += 1
        super().closeEvent(event)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=user_data_root() / "profile",
                        help="Read source preferences/catalogs from this profile without modifying it.")
    parser.add_argument("--wiki-report", type=Path, default=ROOT / "test-output" / "wiki-captions" / "all.json")
    args = parser.parse_args(argv)
    try:
        wiki_report = json.loads(args.wiki_report.read_text(encoding="utf-8"))
    except FileNotFoundError:
        wiki_report = None
    app = QApplication(sys.argv[:1])
    store = ReviewStore(GUIDES_DIR, ROOT / "test-output" / "editorial-review", task_index(ROOT / "cache"))
    window = EditorialReview(store, effective_catalog(args.profile), wiki_report=wiki_report)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
