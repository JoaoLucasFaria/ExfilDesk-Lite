"""Tests for guide catalog validation, selection and private storage."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.guide_catalog import GUIDES_ENV, GuideCatalog, _catalog_bytes
from app.services.cache_maintenance import clear_downloaded_image_cache
from app.ui.main_window import TarkovWikiLite


ID = "1" * 24
TASK = {"id": ID, "name": "Synthetic quest"}


def entry(title):
    return {"quest_id": ID, "images": [{
        "title": title, "description": "Fixture",
        "url": "https://static.wikia.nocookie.net/synthetic.png", "source": "https://example.invalid/",
    }]}


class GuideCatalogTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.import_dir = root / "Guides with spaces \u00e1"
        self.import_dir.mkdir()
        self.installed = root / "guide_catalogs"
        self.path = self.import_dir / f"{ID}.json"
        self.enterContext(patch.dict("os.environ", {GUIDES_ENV: ""}))
        self.enterContext(patch("app.models.guide_catalog.GUIDES_DIR", root / "missing"))

    def test_first_run_has_no_catalog(self):
        catalog = GuideCatalog(self.installed)
        self.assertEqual(catalog.source()[0], "No catalog available")
        self.assertIn("unavailable", catalog.lookup(TASK).message)
        self.assertFalse(self.installed.exists())

    def test_partial_import_is_independent_of_original_files(self):
        self.path.write_text(json.dumps(entry("Imported")), encoding="utf-8")
        (self.import_dir / ("2" * 24 + ".json")).write_text("invalid", encoding="utf-8")
        (self.import_dir / ("3" * 24 + ".json")).write_text(json.dumps(entry("Wrong ID")), encoding="utf-8")
        catalog = GuideCatalog(self.installed)
        result = catalog.scan(self.import_dir)
        self.assertEqual((len(result.entries), result.rejected), (1, 2))
        catalog.import_personal(result)
        self.path.unlink()
        reopened = GuideCatalog(self.installed)
        self.assertEqual(reopened.source()[0], "Imported catalog")
        self.assertEqual(reopened.lookup(TASK).images[0]["title"], "Imported")
        cache = self.installed.parent / "cache" / "guide_images"
        cache.mkdir(parents=True)
        (cache / ("a" * 64 + ".img")).write_bytes(b"fixture")
        self.assertEqual(clear_downloaded_image_cache(cache.parent).removed, 1)
        self.assertEqual(GuideCatalog(self.installed).lookup(TASK).images[0]["title"], "Imported")

    def test_source_priority_and_integrity(self):
        catalog = GuideCatalog(self.installed)
        payload = {"format": 1, "version": "2026-11", "origin": "fixture", "guides": {ID: entry("Versioned")}}
        digest = hashlib.sha256(_catalog_bytes(payload)).hexdigest()
        catalog.install_versioned(payload, expected_sha256=digest)
        with self.assertRaises(ValueError):
            catalog.install_versioned(dict(payload, version="tampered"), expected_sha256=digest)
        self.assertEqual(GuideCatalog(self.installed).lookup(TASK).images[0]["title"], "Versioned")
        self.path.write_text(json.dumps(entry("Personal")), encoding="utf-8")
        catalog.import_personal(catalog.scan(self.import_dir))
        self.path.write_text(json.dumps(entry("External")), encoding="utf-8")
        self.assertEqual(catalog.lookup(TASK).images[0]["title"], "Personal")
        catalog.external = self.import_dir
        self.assertEqual(catalog.lookup(TASK).images[0]["title"], "External")
        with patch.dict("os.environ", {GUIDES_ENV: str(self.import_dir / "missing")}):
            self.assertEqual(catalog.source()[0], "Development override")
            self.assertIn("unavailable", catalog.lookup(TASK).message)
        path = self.installed / "personal.json"
        document = json.loads(path.read_bytes())
        document["origin"] = "tampered"
        path.write_text(json.dumps(document), encoding="utf-8")
        self.assertEqual(GuideCatalog(self.installed).lookup(TASK).images[0]["title"], "Versioned")

    def test_failed_atomic_replace_keeps_installed_catalog(self):
        self.path.write_text(json.dumps(entry("Original")), encoding="utf-8")
        catalog = GuideCatalog(self.installed)
        catalog.import_personal(catalog.scan(self.import_dir))
        self.path.write_text(json.dumps(entry("Replacement")), encoding="utf-8")
        with patch.object(Path, "replace", side_effect=OSError("locked")):
            with self.assertRaises(OSError):
                catalog.import_personal(catalog.scan(self.import_dir))
        self.assertEqual(catalog.lookup(TASK).images[0]["title"], "Original")
        self.assertEqual(GuideCatalog(self.installed).lookup(TASK).images[0]["title"], "Original")
        self.assertEqual(list(self.installed.glob("*.tmp")), [])

    def test_settings_confirmation_and_reopen(self):
        self.app = QApplication.instance() or QApplication([])
        root = self.installed.parent / "sandbox"
        self.path.write_text(json.dumps(entry("First")), encoding="utf-8")
        with (patch("app.ui.main_window.seed_catalogs"),
              patch("app.services.tarkov_api.TarkovApi.get_json"),
              patch("app.ui.settings_page.QFileDialog.getExistingDirectory", return_value=str(self.import_dir))):
            window = TarkovWikiLite(sandbox_root=root)
            self.addCleanup(window.close)
            window.set_tasks([TASK])
            self.assertFalse(window.guide_button.isEnabled())
            window.settings_page._import_guides()
            self.assertTrue(window.guide_button.isEnabled())
            self.assertIn("1 valid, 0 rejected", window.settings_page.guide_message.text())
            before = (root / "guide_catalogs" / "personal.json").read_bytes()
            self.path.write_text(json.dumps(entry("Second")), encoding="utf-8")
            with patch("app.ui.settings_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel):
                window.settings_page._import_guides()
            self.assertEqual((root / "guide_catalogs" / "personal.json").read_bytes(), before)
            self.path.write_text("invalid", encoding="utf-8")
            window.settings_page._import_guides()
            self.assertEqual((root / "guide_catalogs" / "personal.json").read_bytes(), before)
            window.close()
            reopened = TarkovWikiLite(sandbox_root=root)
            self.addCleanup(reopened.close)
            self.assertEqual(reopened.guide_catalog.lookup(TASK).images[0]["title"], "First")
