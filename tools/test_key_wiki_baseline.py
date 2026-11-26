"""Regression coverage for key extraction and local baseline lookup."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QMessageBox, QPlainTextEdit

from app.services.cache_manager import CacheManager
from app.services.item_key_guides import KeyDetailsCatalog
from app.services.progress_manager import ProgressManager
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

    def test_personal_edits_survive_restart_and_restore_only_the_selected_key(self):
        other = {"id": "a" * 24, "name": "Other key"}
        originals = {
            item["id"]: {"item_id": item["id"], "item_name": item["name"], "source": "",
                         "review_status": "draft_auto", "lock_location": "Legacy location"}
            for item in (ITEM, other)
        }
        with TemporaryDirectory() as directory, patch(
            "app.services.item_key_guides.get_key_guide", side_effect=lambda item: originals[item["id"]],
        ):
            root = Path(directory)
            profile = root / "profile"
            baseline = root / "baseline.json"
            row = extract(PAGE)
            baseline.write_text(json.dumps({ITEM["id"]: row}), encoding="utf-8")
            catalog = KeyDetailsCatalog(baseline, profile=profile)
            expected = catalog.lookup(ITEM)
            catalog.apply(ITEM, expected, {"wiki_lock_location": ["<Corrected>"], "behind_lock": []})
            catalog.apply(other, catalog.lookup(other), {"notes": ["Other correction"]})
            with self.assertRaisesRegex(ValueError, "changed"):
                catalog.apply(ITEM, expected, {"notes": ["Stale edit"]})
            with self.assertRaisesRegex(ValueError, "changed"):
                catalog.restore(ITEM, expected)

            row["related_quests"] = ["Updated quest"]
            baseline.write_text(json.dumps({ITEM["id"]: row}), encoding="utf-8")
            baseline_bytes = baseline.read_bytes()
            reopened = KeyDetailsCatalog(baseline, profile=profile)
            guide = reopened.lookup(ITEM)
            self.assertEqual(guide["wiki_lock_location"], ["<Corrected>"])
            self.assertEqual(guide["related_quests"], ["Updated quest"])
            self.assertEqual(guide["behind_lock"], [])
            self.assertEqual(guide["personal_fields"], ("behind_lock", "wiki_lock_location"))
            html = "".join(key_details_html(ITEM, reopened, True))
            for value in ("Edit Key Details", "Restore Wiki Details", "Personal Edit", "&lt;Corrected&gt;",
                          "Behind the Lock <small>(Personal Edit)", "No entries.", "Wiki baseline text:"):
                self.assertIn(value, html)
            self.assertNotIn("Related Quests <small>(Personal Edit)", html)

            separate_profile = KeyDetailsCatalog(baseline, profile=root / "other-profile")
            self.assertNotIn("personal_fields", separate_profile.lookup(ITEM))
            lock = QLockFile(str(profile / "key-details" / f'{ITEM["id"]}.lock'))
            self.assertTrue(lock.tryLock(0))
            try:
                with self.assertRaisesRegex(ValueError, "another window"):
                    reopened.restore(ITEM, guide)
            finally:
                lock.unlock()
            with patch("app.models.wiki_baseline.atomic_json", side_effect=OSError("Disk error")):
                with self.assertRaises(OSError):
                    reopened.restore(ITEM, guide)
            self.assertEqual(reopened.lookup(ITEM), guide)
            reopened.restore(ITEM, guide)

            restored = KeyDetailsCatalog(baseline, profile=profile)
            self.assertEqual(restored.lookup(ITEM), separate_profile.lookup(ITEM))
            self.assertEqual(restored.lookup(other)["notes"], ["Other correction"])
            self.assertEqual(baseline.read_bytes(), baseline_bytes)
            html = "".join(key_details_html(ITEM, restored, True))
            self.assertIn("Edit Key Details", html)
            self.assertNotIn("Personal Edit", html)
            self.assertNotIn("Restore Wiki Details", html)

    def test_restore_confirmation_with_missing_baseline_restores_legacy_details(self):
        original = {"item_id": ITEM["id"], "item_name": ITEM["name"], "source": "",
                    "review_status": "draft_auto", "lock_location": "Legacy location"}
        with TemporaryDirectory() as directory, patch(
            "app.services.item_key_guides.get_key_guide", return_value=original,
        ):
            root = Path(directory)
            catalog = KeyDetailsCatalog(root / "missing.json", profile=root)
            catalog.apply(ITEM, catalog.lookup(ITEM), {"wiki_lock_location": ["My location"]})
            guide = catalog.lookup(ITEM)
            page = SimpleNamespace(key_catalog=catalog, _render_details=Mock())
            with patch("app.ui.items_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel):
                ItemsPage._restore_key_details(page, ITEM, guide)
            self.assertEqual(catalog.lookup(ITEM), guide)
            page._render_details.assert_not_called()
            with patch("app.ui.items_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes) as prompt:
                ItemsPage._restore_key_details(page, ITEM, guide)
                self.assertEqual(prompt.call_args.args[-1], QMessageBox.StandardButton.Cancel)
            page._render_details.assert_called_once()
            self.assertEqual(catalog.lookup(ITEM), original)

    def test_edit_action_uses_one_profile_in_both_modes_without_changing_quest_progress(self):
        app = QApplication.instance() or QApplication([])
        original = {"item_id": ITEM["id"], "item_name": ITEM["name"], "source": "",
                    "review_status": "draft_auto", "notes": ["Legacy note"]}
        with TemporaryDirectory() as directory, patch(
            "app.services.item_key_guides.get_key_guide", return_value=original,
        ):
            root = Path(directory)
            progress = ProgressManager(root / "profile" / "progress.db")
            progress.set_quest_status("regular", "quest", "active")
            progress.set_quest_status("pve", "quest", "completed")
            catalog = KeyDetailsCatalog(root / "missing.json", profile=root / "profile")
            page = ItemsPage(SimpleNamespace(), CacheManager(root / "cache"), key_catalog=catalog)
            page.browser.selected_item = ITEM

            def save_note(dialog):
                notes = next(editor for editor in dialog.findChildren(QPlainTextEdit)
                             if editor.toPlainText() == "Legacy note")
                notes.setPlainText("Personal note")
                apply = next(button for button in dialog.findChild(QDialogButtonBox).buttons()
                             if button.text() == "Apply Changes")
                apply.click()

            with patch.object(QDialog, "exec", new=save_note):
                page._key_details_action("edit")
            page.set_mode("pve")
            self.assertEqual(catalog.lookup(ITEM)["notes"], ["Personal note"])
            with patch("app.ui.items_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
                page._key_details_action("restore")
            page.set_mode("regular")
            self.assertEqual(catalog.lookup(ITEM), original)
            self.assertEqual(progress.get_quest_statuses("regular"), {"quest": "active"})
            self.assertEqual(progress.get_quest_statuses("pve"), {"quest": "completed"})
            page.close()
            app.processEvents()
