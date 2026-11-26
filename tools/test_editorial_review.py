"""Exercise the development-only editor without writing production guides or profiles."""

import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QModelIndex, QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.guide_catalog import GUIDES_DIR, GuideCatalog
from tools.editorial_review import EditorialReview
from tools.editorial_review_store import CUSTOMS, ReviewStore, editorial_status, json_bytes

FIRST, SECOND = CUSTOMS[:2]
EXAMPLE = {
    "url": "https://static.wikia.nocookie.net/test/guide.png",
    "source": "https://example.invalid/credit",
    "title": "First landmark", "description": "Look for the sign beside the door.",
    "order": 10, "visual_review": "verified", "credit": {"name": "Fixture author"},
}


class OfflineImages:
    def load(self, url, callback):
        callback(None, "Offline fixture")


class EditorialReviewTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.guides = self.root / "guides"
        self.guides.mkdir()
        self.state = self.root / "state"
        self.tasks = {q: {"id": q, "name": q} for q in (FIRST, SECOND, "a" * 24)}
        self.rows = [
            EXAMPLE,
            dict(EXAMPLE, url=EXAMPLE["url"] + "?second", title="Second landmark", order=20),
        ]
        for q in (FIRST, SECOND):
            (self.guides / f"{q}.json").write_bytes(json_bytes({
                "quest_id": q, "images": self.rows, "unknown": {"keep": True},
            }))
        self.store = ReviewStore(self.guides, self.state, self.tasks)

    def open_editor(self, catalog=None, store=None):
        window = EditorialReview(store or self.store, catalog or GuideCatalog(external=self.guides), OfflineImages())
        self.addCleanup(self.dispose, window)
        window.show()
        return window

    @staticmethod
    def dispose(window):
        with patch.object(window, "confirm_discard", return_value=True):
            window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)

    def test_drag_model_move_and_draft_round_trip_preserve_references(self):
        window = self.open_editor()
        model = window.sequence.model()
        self.assertTrue(model.moveRows(QModelIndex(), 0, 1, QModelIndex(), 2))
        self.assertEqual([i["url"] for i in window.document.images],
                         [i["url"] for i in reversed(self.rows)])
        window.title.selectAll()
        QTest.keyClicks(window.title, "New title")
        window.caption.setPlainText("Check the steps next to the gate.")
        self.assertEqual(window.gallery.title.text(), "New title")
        self.assertEqual(window.gallery.description.text(), "Check the steps next to the gate.")
        window.save()
        reread = self.store.open(FIRST)
        self.assertEqual(editorial_status(reread.data), "In Review")
        self.assertEqual([i["url"] for i in reread.player_images()], [i["url"] for i in reversed(self.rows)])
        self.assertEqual([i["order"] for i in reread.images], [10, 20])
        self.assertEqual(reread.data["unknown"], {"keep": True})
        self.assertEqual(reread.images[0]["credit"], EXAMPLE["credit"])
        self.assertEqual(reread.images[0]["source"], EXAMPLE["source"])
        self.assertTrue(list((self.state / "backups" / FIRST).glob("*.json")))

    def test_approval_is_explicit_and_guide_changes_make_it_stale(self):
        window = self.open_editor()
        self.assertEqual(editorial_status(window.document.data), "Prepared")
        window.review.setCurrentIndex(1)
        window.save(approved=True)
        self.assertIn("Reviewed", window.feedback.text())
        window.review.setCurrentIndex(2)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            window.approve()
        self.assertEqual(editorial_status(self.store.open(FIRST).data), "Prepared")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            window.approve()
        self.assertEqual(editorial_status(self.store.open(FIRST).data), "Approved")
        window.caption.setPlainText("New observation.")
        window.save()
        self.assertEqual(editorial_status(self.store.open(FIRST).data), "Needs Attention")

    def test_resume_and_discard_protection(self):
        window = self.open_editor()
        window.caption.setPlainText("Unsaved.")
        with patch.object(window, "confirm_discard", return_value=False):
            window.next_quest()
            window.revert()
            self.assertEqual(window.quests.currentRow(), 0)
            self.assertEqual(window.caption.toPlainText(), "Unsaved.")
            self.assertFalse(window.close())
        with patch.object(window, "confirm_discard", return_value=True):
            window.next_quest()
        restored = self.open_editor(store=ReviewStore(self.guides, self.state, self.tasks))
        self.assertEqual(restored.quest_id, SECOND)
        self.assertEqual(self.store.open(FIRST).images[0]["description"], EXAMPLE["description"])
        restored.batch.setCurrentIndex(len(restored.batches))
        self.assertIn("No guide", restored.quests.item(0).text())
        self.assertFalse(restored.editor.isEnabled())

    def test_wiki_batch_confirmation_creates_only_local_draft_and_rolls_back(self):
        quest = "b" * 24
        url = "https://static.wikia.nocookie.net/escapefromtarkov/images/a/ab/Map.png"
        image = dict(EXAMPLE, url=url, source="https://escapefromtarkov.fandom.com/wiki/File:Map.png",
                     description="Reference image.", visual_review="pending")
        original = json_bytes({"quest_id": quest, "images": [image]})
        path = self.guides / f"{quest}.json"
        path.write_bytes(original)
        store = ReviewStore(self.guides, self.state, self.tasks)
        window = self.open_editor(store=store)
        caption = "Find the staircase beside the gate."
        row = {"url": url, "file": "Map.png", "quality": "specific", "match": "Exact Match",
               "caption": caption, "original_wikitext": [caption], "suggested_description": caption,
               "current": image["description"], "revision": "1", "revision_url": "https://example.test/rev",
               "history_url": "https://example.test/history"}
        window.wiki_report = {"schema": 1, "local_review_only": True, "guides": {quest: {"rows": [row]}},
                              "rights": {"statement": "CC", "url": "https://example.test/license",
                                         "attribution": "Wiki contributors"}}
        window.batch.setCurrentIndex(1)
        window.prepare_wiki_batch()
        self.assertEqual(path.read_bytes(), original)
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Cancel):
            window.apply_wiki_batch()
        self.assertIsNone(store.wiki_draft(quest))
        with patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes):
            window.apply_wiki_batch()
        draft = store.open(quest)
        self.assertEqual(editorial_status(draft.data), "In Review")
        self.assertEqual(draft.images[0]["description"], caption)
        self.assertEqual(draft.images[0]["visual_review"], "pending")
        self.assertEqual(draft.images[0]["order"], image["order"])
        self.assertEqual(draft.images[0]["credit"], image["credit"])
        self.assertEqual(draft.images[0]["wiki_caption"]["distribution"], "local_review_only")
        self.assertEqual(path.read_bytes(), original)
        self.assertIn("Effective guide differs from the local Wiki draft", window.source.text())
        window.save(approved=True)
        self.assertEqual(editorial_status(store.open(quest).data), "In Review")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            window.rollback_wiki_batch()
        self.assertIsNone(store.wiki_draft(quest))
        self.assertEqual(store.open(quest).raw, original)

    def test_imported_precedence_and_unavailable_images(self):
        other = self.root / "import"
        other.mkdir()
        (other / f"{FIRST}.json").write_bytes(json_bytes({"quest_id": FIRST, "images": [
            dict(self.rows[1], order=10), dict(self.rows[0], order=20),
        ]}))
        catalog = GuideCatalog(self.root / "catalogs")
        catalog.import_personal(GuideCatalog.scan(other))
        window = self.open_editor(catalog)
        self.assertIn("Imported catalog", window.source.text())
        self.assertIn("imported copy", window.source.text())
        self.assertIn("Effective sequence: Second landmark > First landmark", window.source.text())
        self.assertIn("Offline fixture", window.gallery.status.text())
        self.assertIn("!", window.sequence.item(0).text())
        with patch.object(window, "preview") as preview:
            window.preview_checkout()
            self.assertEqual([i["url"] for i in preview.call_args.args[0]], [i["url"] for i in self.rows])
            window.preview_effective()
            self.assertEqual([i["url"] for i in preview.call_args.args[0]], [i["url"] for i in reversed(self.rows)])

    def test_wiki_decisions_are_local_and_protected_images_are_comparison_only(self):
        path = self.guides / f"{FIRST}.json"
        rows = [dict(self.rows[0], visual_review="pending"), self.rows[1]]
        raw = json_bytes({"quest_id": FIRST, "images": rows})
        path.write_bytes(raw)
        self.store.refresh(FIRST)
        window = self.open_editor()
        suggestions = [
            {"url": image["url"], "match": "Exact Match", "quality": "specific",
             "revision": "5", "current": image["description"],
             "suggested_description": "A possible Wiki suggestion.", "protected": False}
            for image in rows
        ]
        window.wiki_report = {"guides": {FIRST: {"rows": suggestions}}}

        def choose(dialog):
            button = next((b for b in dialog.buttons() if b.text() == "Accept for local review"), None)
            if button:
                button.click()
            return 0

        with patch.object(QMessageBox, "exec", choose):
            window.compare_wiki_caption()
            self.assertIn("Wiki Imported", window.caption_origin.text())
            window.sequence.setCurrentRow(1)
            window.compare_wiki_caption()
        decisions = json.loads((self.state / "wiki-decisions.json").read_bytes())
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["fields"]["description"], "A possible Wiki suggestion.")
        self.assertEqual(path.read_bytes(), raw)
        self.assertFalse(window.document.dirty)

    def test_conflicting_disk_edit_is_preserved(self):
        document = self.store.open(FIRST)
        external = json.loads(document.raw)
        external["name"] = "External edit"
        document.path.write_bytes(json_bytes(external))
        with self.assertRaisesRegex(ValueError, "changed on disk"):
            document.save(self.state / "backups")
        self.assertEqual(json.loads(document.path.read_bytes()), external)

    def test_customs_pilot_keeps_runtime_sequence_and_batches_stay_bounded(self):
        for q in CUSTOMS:
            shutil.copyfile(GUIDES_DIR / f"{q}.json", self.guides / f"{q}.json")
        for i in range(13):
            q = f"{i + 1:024x}"
            (self.guides / f"{q}.json").write_bytes(json_bytes({"quest_id": q, "images": self.rows}))
        store = ReviewStore(self.guides, self.state, self.tasks)
        self.assertEqual([len(batch) for _, batch in store.batches()], [8, 10, 3])
        catalog = GuideCatalog(external=self.guides)
        for q in CUSTOMS:
            document = store.open(q)
            self.assertEqual(document.player_images(), catalog.lookup({"id": q}).images)
            self.assertFalse(document.dirty)
