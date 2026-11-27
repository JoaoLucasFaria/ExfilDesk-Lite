"""Exercise local guide metadata, image handling and quest selection."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtWidgets import QApplication

from app.models.guide_catalog import GUIDES_ENV, lookup_quest_guide
from app.services.cache_maintenance import clear_downloaded_image_cache
from app.services.guide_images import GuideImageCache
from app.models.quest_status import ACTIVE
from app.ui.main_window import TarkovWikiLite
from app.ui.quests_presentation import QUEST_ROW_DETAILS


TASK = {"id": "1" * 24, "name": "Synthetic guide quest"}
IMAGE = {
    "title": "Synthetic image",
    "description": "Synthetic description",
    "url": "https://static.wikia.nocookie.net/synthetic-test.png",
    "source": "https://example.invalid/source",
}


class Reply(QObject):
    readyRead = Signal()
    finished = Signal()

    def __init__(self, payload, error=QNetworkReply.NetworkError.NoError):
        super().__init__()
        self.payload = payload
        self.code = error

    def readAll(self):
        payload, self.payload = self.payload, b""
        return payload

    def error(self):
        return self.code

    def errorString(self):
        return "Offline fixture"


class QuestGuideTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_external_directory_reports_missing_empty_and_invalid(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp) / "Guias locais \u00e1"
            path = directory / f"{TASK['id']}.json"
            with patch.dict("os.environ", {GUIDES_ENV: str(directory)}):
                self.assertIn("unavailable", lookup_quest_guide(TASK).message)
                directory.mkdir()
                self.assertIn("registered", lookup_quest_guide(TASK).message)
                path.write_text("not JSON", encoding="utf-8")
                self.assertIn("invalid", lookup_quest_guide(TASK).message)
                path.write_text(json.dumps({"quest_id": TASK["id"], "images": []}), encoding="utf-8")
                self.assertIn("yet", lookup_quest_guide(TASK).message)
                path.write_text(json.dumps({"quest_id": TASK["id"], "images": [IMAGE, IMAGE]}), encoding="utf-8")
                self.assertEqual(len(lookup_quest_guide(TASK).images), 2)

    def test_selection_and_no_results_reset_guide_action(self):
        with TemporaryDirectory() as profile, TemporaryDirectory() as guides, patch.dict(
            "os.environ", {GUIDES_ENV: guides}
        ):
            Path(guides, f"{TASK['id']}.json").write_text(
                json.dumps({"quest_id": TASK["id"], "images": [IMAGE]}), encoding="utf-8"
            )
            with patch("app.services.item_hideout_requirements.ItemHideoutRequirements.ensure"):
                window = TarkovWikiLite(sandbox_root=Path(profile))
                try:
                    window.set_tasks([TASK, {"id": "2" * 24, "name": "Second quest"}])
                    self.assertIn(TASK["name"], window.details.toPlainText())
                    self.assertTrue(window.guide_button.isEnabled())
                    window.quest_list.setCurrentRow(1)
                    self.assertIn("Second quest", window.details.toPlainText())
                    self.assertIn("registered", window.guide_status.text())
                    window.quest_list.setCurrentRow(0)
                    window.search.setText("unmatched query")
                    self.assertIsNone(window.get_selected_quest())
                    self.assertFalse(window.guide_button.isEnabled())
                    self.assertEqual(window.guide_status.text(), "")
                finally:
                    window.close()
                    window.deleteLater()

    def test_result_metadata_updates_with_recorded_progress_and_pins(self):
        with TemporaryDirectory() as profile, patch("app.services.item_hideout_requirements.ItemHideoutRequirements.ensure"):
            window = TarkovWikiLite(sandbox_root=Path(profile))
            try:
                task = dict(TASK, trader={"name": "Prapor"},
                            objectives=[{"id": "sample", "description": "Collect supplies", "count": 2}])
                window.progress.set_quest_status("regular", task["id"], ACTIVE)
                window.set_tasks([task])
                item = window.quest_list.item(0)
                self.assertEqual(item.data(QUEST_ROW_DETAILS),
                                 ("Prapor", "Active", "0/1 objectives completed", False))
                window._save_objective_progress("regular", task["id"], "sample", 2)
                window.pin_button.click()
                self.assertEqual(item.data(QUEST_ROW_DETAILS),
                                 ("Prapor", "Active", "1/1 objectives completed", True))
                window.pin_button.click()
                self.assertFalse(item.data(QUEST_ROW_DETAILS)[3])
                self.assertEqual(window.progress.get_quest_statuses("pve"), {})
            finally:
                window.close()
                window.deleteLater()

    def test_first_download_offline_reuse_and_clear_scope(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            image_file = root / "synthetic.png"
            bitmap = QImage(4, 4, QImage.Format.Format_RGB32)
            bitmap.fill(0xff557799)
            self.assertTrue(bitmap.save(str(image_file)))
            url = IMAGE["url"]
            cache = GuideImageCache(root / "guide_images")
            reply = Reply(image_file.read_bytes())
            cache.network = Mock()
            cache.network.get.return_value = reply
            callback = Mock()
            cache.load(url, callback)
            callback.assert_not_called()
            reply.finished.emit()
            path = cache.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".img")
            callback.assert_called_once_with(path, None)
            cached = Mock()
            cache.load(url, cached)
            cached.assert_called_once_with(path, None)
            cache.network.get.assert_called_once()
            catalog = root / "tasks_regular.json"
            catalog.write_text("[]", encoding="utf-8")
            self.assertEqual(clear_downloaded_image_cache(root).removed, 1)
            self.assertTrue(catalog.exists())
            offline = Reply(b"", QNetworkReply.NetworkError.HostNotFoundError)
            cache.network.get.return_value = offline
            cache.load(url, callback)
            offline.finished.emit()
            callback.assert_called_with(None, "Network error: Offline fixture")
            self.assertFalse(path.exists())
            broken = Reply(b"not an image")
            cache.network.get.return_value = broken
            cache.load(url, callback)
            broken.finished.emit()
            callback.assert_called_with(None, "Image could not be loaded: invalid or unsupported format.")
