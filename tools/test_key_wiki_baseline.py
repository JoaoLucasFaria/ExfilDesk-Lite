"""Regression coverage for key extraction and local baseline lookup."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from app.services.item_key_guides import KeyDetailsCatalog
from app.ui.items_page import ItemsPage
from app.ui.key_details_html import key_details_html
from tools.key_wiki_baseline import extract


ITEM = {"id": "5780cf7f2459777de4559322", "name": "Dorm room 314 marked key"}
PAGE = ("Dorm room 314 marked key", "123", "2026-10-13", """
==Key Location==
* In [[Jacket]]s
===[[Customs]]===
* On a shelf
==Lock Location==
The third floor of the [[Customs]] dorms.
<gallery>
File:Marked Room Door.png|Door to the room
</gallery>
[[File:Marked Room Room.png|thumb|Inside the room]]
==Behind the Lock==
* Weapons
==Quests==
* [[Example Quest]]
==Trading==
* Table content
""", None, None)


class TestKeyWikiBaseline(TestCase):
    def test_sections_links_and_image_order(self):
        guide = extract(PAGE)
        self.assertEqual(guide["loot_sources"], ["In Jackets", "Customs — On a shelf"])
        self.assertEqual(guide["wiki_lock_location"], ["The third floor of the Customs dorms."])
        self.assertEqual(guide["related_quests"], ["Example Quest"])
        self.assertEqual(guide["behind_lock"], ["Weapons"])
        self.assertEqual([image["description"] for image in guide["images"]],
                         ["Door to the room", "Inside the room"])
        self.assertTrue(guide["images"][0]["url"].endswith("/8/84/Marked_Room_Door.png/revision/latest"))

    def test_baseline_lookup_and_legacy_fallback(self):
        original = {"item_id": ITEM["id"], "item_name": ITEM["name"], "source": "",
                    "review_status": "draft_auto", "lock_location": "Not verified"}
        with TemporaryDirectory() as directory, patch(
            "app.services.item_key_guides.get_key_guide", return_value=original,
        ):
            root = Path(directory)
            baseline = root / "baseline.json"
            row = extract(PAGE)
            baseline.write_text(json.dumps({ITEM["id"]: row}), encoding="utf-8")
            catalog = KeyDetailsCatalog(baseline)
            guide = catalog.lookup(ITEM)
            self.assertNotIn("lock_location", guide)
            self.assertEqual(guide["wiki_lock_location"], row["wiki_lock_location"])
            text = "".join(key_details_html(ITEM, catalog, True))
            for label in ("Where to Find", "Lock Location", "Behind the Lock", "Reference Images (2)",
                          "Escape from Tarkov Wiki contributors", "Revision 123"):
                self.assertIn(label, text)

            for invalid in ("{}", "{invalid", json.dumps({"other-key": row})):
                baseline.write_text(invalid, encoding="utf-8")
                self.assertEqual(catalog.lookup(ITEM), original)
            baseline.unlink()
            self.assertEqual(catalog.lookup(ITEM), original)
            text = "".join(key_details_html(ITEM, catalog, True))
            self.assertIn("Not verified", text)
            self.assertNotIn("Reference Images", text)

    def test_reference_link_opens_guide_viewer_with_catalog_images(self):
        guide = {"item_name": ITEM["name"], **extract(PAGE)}
        page = SimpleNamespace(
            browser=SimpleNamespace(selected_item=ITEM),
            key_catalog=SimpleNamespace(lookup=lambda item: guide if item == ITEM else None),
            guide_images=object(),
        )
        with patch("app.ui.items_page.GuideDialog") as viewer:
            ItemsPage._key_details_action(page, "gallery")
        viewer.assert_called_once_with(ITEM["name"], guide["images"], page.guide_images, page)
        viewer.return_value.exec.assert_called_once()
