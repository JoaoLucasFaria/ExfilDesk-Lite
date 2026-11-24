"""Regression tests for out-of-order quest catalog responses."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from app.ui.main_window import TarkovWikiLite


FIRST = "1" * 24
SECOND = "2" * 24


class QuestRequestTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        profile = self.enterContext(TemporaryDirectory())
        self.requests = []

        def get_json(_api, url, callback):
            if url.rsplit("/", 1)[-1] in {"tasks", "tasks_en"}:
                self.requests.append((url, callback))

        self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json", get_json))
        with patch('app.ui.main_window.seed_catalogs'):
            self.window = TarkovWikiLite(sandbox_root=Path(profile))
        self.addCleanup(self.window.close)

    def base(self, index, *quests):
        url, callback = self.requests[index]
        self.assertTrue(url.endswith("/tasks"), url)
        callback({"data": [{"id": key, "name": name} for key, name in quests]}, None)

    def english(self, index, error=None):
        url, callback = self.requests[index]
        self.assertTrue(url.endswith("/tasks_en"), url)
        callback({"data": {"unused_key": "English translation"}}, error)

    def assert_catalog(self, name, mode="regular"):
        self.assertEqual(self.window.tasks[0]["name"], name)
        self.assertEqual(self.window.cache.load_tasks(mode)[0]["name"], name)
        self.assertEqual(self.window.status.text(), "Downloaded 1 quests")

    def test_older_translation_success_does_not_replace_newer_catalog(self):
        self.window.load_tasks(force=True)
        self.base(0, (FIRST, "Old"))
        self.window.load_tasks(force=True)
        self.base(2, (FIRST, "New"))
        self.english(3)

        self.english(1)

        self.assert_catalog("New")

    def test_older_error_does_not_replace_newer_success_status(self):
        self.window.load_tasks(force=True)
        self.window.load_tasks(force=True)
        self.base(1, (FIRST, "New"))
        self.english(2)

        self.requests[0][1](None, "Old network failure")

        self.assert_catalog("New")

    def test_switching_away_and_back_invalidates_previous_mode_requests(self):
        self.window.load_tasks(force=True)
        self.base(0, (FIRST, "Old PvP"))
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.base(2, (SECOND, "PvE"))
        self.english(3)
        self.assert_catalog("PvE", "pve")
        self.window.mode.setCurrentIndex(self.window.mode.findData("regular"))
        self.english(1)
        self.assertIsNone(self.window.cache.load_tasks("regular"))
        self.assertIn("Downloading", self.window.status.text())

        self.base(4, (FIRST, "New PvP"))
        self.english(5)

        self.assert_catalog("New PvP")
        self.assertEqual(self.window.cache.load_tasks("pve")[0]["name"], "PvE")

    def test_refresh_preserves_selection_filter_and_recorded_progress(self):
        rows = [{"id": FIRST, "name": "Quest A"}, {"id": SECOND, "name": "Quest B"}]
        self.window.set_tasks(rows)
        self.window.search.setText("Quest")
        self.window.quest_list.setCurrentRow(1)
        self.window.progress.set_pinned("regular", SECOND, True)
        self.window.progress.set_completed("regular", SECOND, True)

        self.window.load_tasks(force=True)
        self.base(0, (FIRST, "Quest A refreshed"), (SECOND, "Quest B refreshed"))
        self.english(1)

        self.assertEqual(self.window.search.text(), "Quest")
        self.assertEqual(self.window.get_selected_quest()["id"], SECOND)
        state = self.window.progress.get_state("regular", SECOND)
        self.assertTrue(state["pinned"])
        self.assertTrue(state["completed"])
        self.assertEqual(len(self.window.cache.load_tasks("regular")), 2)
