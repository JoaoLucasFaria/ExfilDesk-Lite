"""Exercise editorial metadata, compatible fallback and report classification."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from app.models.guide_catalog import _parse_guide
from app.services.item_key_guides import get_key_guide
from app.ui.guide_viewer import GuideGallery
from app.ui.key_details_html import key_details_html
from tools.audit_guide_editorial import audit


QUEST_ID = "1" * 24
IMAGE = {"url": "https://example.invalid/image.png", "source": "https://example.invalid/source"}
KEY = {"name": "Fixture key", "types": ["keys"]}


def quest_json(images):
    return json.dumps({"quest_id": QUEST_ID, "images": images})


class EditorialGuideTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_gallery_uses_order_title_caption_and_stage_through_navigation(self):
        images = [
            dict(IMAGE, order=20, image_type="item_spot",
                 description="Wiki location reference (Box) for the quest."),
            dict(IMAGE, order=10, image_type="route", title="Side entrance",
                 description="Follow the covered walkway.", objective_id="objective-1",
                 stage="Reach the entrance"),
        ]
        loaded = _parse_guide(quest_json(images).encode(), QUEST_ID).images
        self.assertEqual([image["order"] for image in loaded], [10, 20])
        self.assertEqual(loaded[0]["objective_id"], "objective-1")
        gallery = GuideGallery("Quest", loaded, Mock())
        self.addCleanup(gallery.close)
        self.assertEqual(gallery.title.text(), "Side entrance")
        self.assertEqual(gallery.description.text(), "Follow the covered walkway.")
        self.assertEqual(gallery.objective.text(), "Reach the entrance")
        gallery.show()
        self.app.processEvents()
        self.assertLess(gallery.description.geometry().bottom(), gallery.viewer.geometry().top())
        self.assertLess(gallery.viewer.geometry().bottom(), gallery.objective_section.geometry().top())
        gallery.next_button.click()
        self.assertEqual(gallery.title.text(), "Item spot")
        self.assertTrue(gallery.description.isHidden())
        self.assertTrue(gallery.objective_section.isHidden())
        gallery.previous_button.click()
        self.assertEqual(gallery.title.text(), "Side entrance")

    def test_legacy_and_ambiguous_quest_order_stays_as_authored(self):
        legacy = dict(IMAGE, title="Original", description="Look under the stairs.")
        for images in ([legacy, IMAGE], [dict(legacy, order=2), IMAGE],
                       [dict(legacy, order=2), dict(IMAGE, order=2)]):
            self.assertEqual(_parse_guide(quest_json(images).encode(), QUEST_ID).images, tuple(images))

    def test_key_details_new_fields_provisional_and_escaped_references(self):
        key = {
            "item_name": KEY["name"], "review_status": "provisional",
            "map": "Fixture map", "where_to_use": "Service wing",
            "lock_location": "Door opposite the stairs", "unlocks": "Service room",
            "relevance": ["task", "utility"], "related_quests": ["Fixture quest"],
            "editorial_notes": ["<pending>"],
            "visual_references": [{"title": "Door <photo>", "url": "https://example.invalid/door.png"}],
        }
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / "fixture-key.json"
            path.write_text(json.dumps(key), encoding="utf-8")
            loaded = get_key_guide(KEY, folder)
            self.assertEqual(loaded, key)
            with patch("app.ui.key_details_html.get_key_guide", return_value=loaded):
                text = "".join(key_details_html(KEY))
            for value in ("Provisional key guide", "Service wing", "Door opposite the stairs",
                          "Service room", "Fixture quest", "task, utility", "&lt;pending&gt;",
                          "Door &lt;photo&gt;", "https://example.invalid/door.png", "Not documented."):
                self.assertIn(value, text)
            key["visual_references"][0]["url"] = "file:///private.png"
            path.write_text(json.dumps(key), encoding="utf-8")
            self.assertIn("invalid_guide", audit(folder, "keys")["counts"])

    def test_audit_reports_missing_generic_duplicate_and_provisional_content(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / f"{QUEST_ID}.json"
            path.write_text(quest_json([
                dict(IMAGE, order=1, description="Reference image"),
                dict(IMAGE, order=1),
                dict(IMAGE, order=True),
                IMAGE,
            ]), encoding="utf-8")
            self.assertEqual(audit(root, "quests")["counts"], {
                "duplicate_order": 2, "generic_description": 1, "invalid_order": 1,
                "missing_description": 3, "missing_order": 1,
            })
            path.unlink()
            (root / "fixture-key.json").write_text(json.dumps({
                "item_name": KEY["name"], "review_status": "unverified",
                "map": "Not verified",
            }), encoding="utf-8")
            result = audit(root, "keys")
            for issue in ("provisional", "provisional_map", "missing_where_to_use",
                          "missing_behind_lock", "missing_visual_references"):
                self.assertEqual(result["counts"][issue], 1)

    def test_visual_review_is_independent_of_caption_quality(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / f"{QUEST_ID}.json"
            path.write_text(quest_json([
                dict(IMAGE, order=1, description="A blue barrel stands by the door.", visual_review="pending"),
                dict(IMAGE, order=2, visual_review="verified"),
                dict(IMAGE, order=3, description="Turn at the stairs."),
                dict(IMAGE, order=4, description="Find the open door.", visual_review=["verified"]),
            ]), encoding="utf-8")
            report = audit(root, "quests")
            self.assertEqual(report["visual_review_by_guide"][path.name], {
                "invalid": 1, "pending": 1, "unrecorded": 1, "verified": 1,
            })
            self.assertEqual([(row["image"], row["issue"]) for row in report["findings"]], [
                (1, "visual_review_pending"), (2, "missing_description"), (4, "visual_review_invalid"),
            ])
