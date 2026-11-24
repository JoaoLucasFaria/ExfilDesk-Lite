"""Settings maintenance and seasonal reset with isolated profiles."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.pmc_item_inventory import ItemInventory
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.quest_status import COMPLETED
from app.services.cache_maintenance import clear_item_image_cache
from app.services.item_thumbnails import ItemThumbnails
from app.services.pmc_profile_settings import PMCProfileSettings
from app.services.progress_manager import ProgressManager
from app.services.progress_transfer import ProgressTransfer, TransferError
from app.ui.main_window import TarkovWikiLite


ITEM = "59faff1d86f7746c51718c9c"
COMPANION_KEY = "companion/preferences/panel_width"


class CacheMaintenanceTests(TestCase):
    def test_only_known_generated_images_are_removed(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            permitted = (
                cache / "item_thumbnails" / ("a" * 64 + ".png"),
                cache / "item_previews" / ("b" * 64 + ".png"),
            )
            preserved = (
                cache / "tasks_regular.json", cache / "pmc_requirements.json",
                cache / "items_regular.json", cache / "guide_images" / ("c" * 64 + ".img"),
                cache / "item_thumbnails" / "uncatalogued.png",
                cache / "item_thumbnails" / ("d" * 64 + ".part"),
                cache / "item_previews" / "nested" / ("e" * 64 + ".png"),
                root / "progress.db", root / "preferences.ini", root / "backups" / "progress.json",
            )
            for path in (*permitted, *preserved):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            linked = cache / "item_previews" / ("f" * 64 + ".png")
            os.link(root / "progress.db", linked)
            result = clear_item_image_cache(cache)
            self.assertEqual(result.removed, len(permitted))
            self.assertTrue(all(not path.exists() for path in permitted))
            self.assertTrue(all(path.read_bytes() == b"fixture" for path in preserved))
            self.assertEqual(linked.read_bytes(), b"fixture")
            self.assertIn("linked", result.failed[0])

    def test_reports_locked_files_and_skips_a_redirected_directory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            thumbs = cache / "item_thumbnails"
            previews = cache / "item_previews"
            thumbs.mkdir(parents=True)
            previews.mkdir()
            locked = thumbs / ("a" * 64 + ".png")
            healthy = thumbs / ("b" * 64 + ".png")
            outside = previews / ("c" * 64 + ".png")
            for path in (locked, healthy, outside):
                path.touch()
            unlink = Path.unlink
            resolve = Path.resolve

            def try_unlink(path, *args, **kwargs):
                if path == locked:
                    raise PermissionError("file in use")
                return unlink(path, *args, **kwargs)

            def resolved(path, *args, **kwargs):
                return root / "outside" if path == previews else resolve(path, *args, **kwargs)

            with patch.object(Path, "unlink", try_unlink), patch.object(Path, "resolve", resolved):
                result = clear_item_image_cache(cache)
            self.assertEqual(result.removed, 1)
            self.assertTrue(locked.exists())
            self.assertTrue(outside.exists())
            self.assertTrue(any("file in use" in failure for failure in result.failed))
            self.assertTrue(any("invalid directory" in failure for failure in result.failed))

    def test_in_flight_thumbnail_cannot_repopulate_cleared_cache(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as directory:
            thumbs = ItemThumbnails(Path(directory), network=object())
            callbacks = []
            thumbs._download = lambda url, callback: callbacks.append(callback)
            thumbs.request(ITEM)
            self.assertEqual(len(callbacks), 1)
            thumbs.invalidate()
            with patch("app.services.thumbnail_cache.decode_item_pixmap") as decode:
                callbacks[0](b"old image data")
                decode.assert_not_called()
            self.assertTrue(thumbs.cached(ITEM).isNull())
            thumbs.request(ITEM)
            self.assertEqual(len(callbacks), 2)
        self.assertIsNotNone(app)


class SeasonalResetTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = QSettings(str(self.root / "prefs.ini"), QSettings.Format.IniFormat)
        self.progress = ProgressManager(self.root / "progress.db")
        self.transfer = ProgressTransfer(self.progress, self.settings, self.root / "backups")
        for mode, level, faction in (("regular", 47, "BEAR"), ("pve", 52, "USEC")):
            self.progress.set_quest_status(mode, "quest", COMPLETED)
            self.progress.set_pinned(mode, "quest", True)
            self.progress.set_objective_progress(mode, "quest", "delivery", 3)
            self.progress.set_hideout_level(mode, "workbench", 2)
            self.progress.set_item_inventory(mode, ITEM, ItemInventory(4, 3))
            self.progress.set_main_goal_tracked(mode, "bigger_pockets", True)
            for field, value in (
                ("expanded_pockets", True), ("fence_reputation", 3.5),
                ("target_ending", "survivor"), ("achieved_ending", "savior"),
            ):
                self.progress.set_main_goal_observation(mode, field, value)
            for key, value in (
                ("name", mode), ("faction", faction), ("level", level), ("tour_stage", 2),
                ("ll_semantics_version", 2), ("traders/Mechanic", 3), ("visible_quests", '["quest"]'),
                ("hidden_quests", '["other"]'), (f"story/{BOREAS_C1_HANDOFF}", True),
            ):
                self.settings.setValue(f"pmc/{mode}/{key}", value)
        self.settings.setValue(COMPANION_KEY, 600)
        self.settings.sync()

    def _snapshot(self):
        return self.transfer.read(self.transfer.create_backup())

    def test_resets_each_mode_without_changing_the_other_mode_or_preferences(self):
        ini = Path(self.settings.fileName()).read_bytes()
        for mode, other, faction in (("regular", "pve", "BEAR"), ("pve", "regular", "USEC")):
            with self.subTest(mode=mode):
                before = self._snapshot()
                safety = self.transfer.reset_mode(mode)
                self.assertEqual(self.transfer.read(safety), before)
                after = self._snapshot()
                for table, rows in before["tables"].items():
                    self.assertEqual([row for row in after["tables"][table] if row[0] == other],
                                     [row for row in rows if row[0] == other])
                self.assertEqual({key: value for key, value in after["pmc_profile"].items()
                                  if key.startswith(f"pmc/{other}/")},
                                 {key: value for key, value in before["pmc_profile"].items()
                                  if key.startswith(f"pmc/{other}/")})
                reopened = ProgressManager(self.progress.database_path)
                self.assertEqual(reopened.get_quest_statuses(mode), {})
                self.assertEqual(reopened.get_pinned_quests(mode), [])
                self.assertEqual(reopened.get_quest_objective_progress(mode, "quest"), {})
                self.assertEqual(reopened.get_hideout_levels(mode), {})
                self.assertEqual(reopened.get_item_inventory(mode), {})
                goals = reopened.get_main_goals_selection(mode)
                self.assertEqual(goals.tracked, {"bigger_pockets"})
                self.assertIsNone(goals.observations.expanded_pockets)
                self.assertIsNone(goals.observations.fence_reputation)
                self.assertIsNone(goals.observations.campaign.achieved_ending)
                self.assertEqual(goals.observations.campaign.target_ending, "survivor")
                profile = PMCProfileSettings(reopened, self.settings)
                self.assertEqual(profile.value(f"pmc/{mode}/name"), mode)
                self.assertEqual(profile.value(f"pmc/{mode}/faction"), faction)
                for key in ("level", "traders/Mechanic", "tour_stage", "visible_quests",
                            "hidden_quests", f"story/{BOREAS_C1_HANDOFF}"):
                    self.assertFalse(profile.contains(f"pmc/{mode}/{key}"))
                self.assertEqual(Path(self.settings.fileName()).read_bytes(), ini)
        self.assertEqual(self.settings.value("pmc/regular/level", type=int), 47)

    def test_backup_failure_corruption_and_sql_error_leave_original_intact(self):
        original = self._snapshot()
        with patch.object(self.transfer, "_backup", side_effect=PermissionError("read only")):
            with self.assertRaises(PermissionError):
                self.transfer.reset_mode("regular")
        corrupt = self.root / "corrupt.json"
        corrupt.write_bytes(b"broken")
        with patch.object(self.transfer, "_backup", return_value=corrupt):
            with self.assertRaises(TransferError):
                self.transfer.reset_mode("regular")
        with closing(self.progress._connect()) as connection, connection:
            connection.execute("""
                CREATE TRIGGER prevent_reset BEFORE DELETE ON hideout_station_progress
                BEGIN SELECT RAISE(ABORT, 'simulated reset failure'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated reset failure"):
            self.transfer.reset_mode("pve")
        self.assertEqual(self._snapshot(), original)
        with self.assertRaises(TransferError):
            self.transfer.reset_mode(None)


class MaintenanceUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_confirmations_and_restart_refresh_the_profile_and_derived_counts(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            thumb = cache / "item_thumbnails" / ("a" * 64 + ".png")
            thumb.parent.mkdir(parents=True)
            thumb.touch()
            quests = [{"id": "quest", "name": "Test quest", "minPlayerLevel": 6}]
            quests_file = cache / "tasks_regular.json"
            quests_file.write_text(json.dumps(quests), encoding="utf-8")
            with (
                patch("app.ui.main_window.CACHE_DIR", cache),
                patch("app.ui.main_window.TarkovApi.get_json"),
                patch("app.ui.my_pmc_page.load_requirements", return_value={"quest": {}}),
            ):
                first = TarkovWikiLite(sandbox_root=root)
                reopened = None
                try:
                    first.progress.set_quest_status("regular", "quest", COMPLETED)
                    first.progress.set_quest_status("pve", "quest", COMPLETED)
                    first.pmc_page.level_spin.setValue(45)
                    first.pmc_page.refresh()
                    self.assertEqual(first.pmc_page.count_labels["completed"].text(), "1")
                    first.nav_buttons["settings"].click()
                    page = first.settings_page
                    self.assertFalse(page.reset_button.isEnabled())
                    page.reset_mode.setCurrentIndex(page.reset_mode.findData("regular"))
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
                        page.clear_cache_button.click()
                        page.reset_button.click()
                    self.assertTrue(thumb.exists())
                    self.assertFalse((root / "backups").exists())
                    self.assertEqual(first.pmc_page.level_spin.value(), 45)
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                        page.clear_cache_button.click()
                        page.reset_button.click()
                    self.assertFalse(thumb.exists())
                    self.assertEqual(json.loads(quests_file.read_bytes()), quests)
                    self.assertEqual(first.pmc_page.count_labels["completed"].text(), "0")
                    self.assertEqual(first.pmc_page.level_spin.value(), 1)
                    self.assertEqual(first.pmc_page.evaluations["quest"].state, "upcoming")
                    self.assertEqual(first.pmc_page.trader_combos["Mechanic"].currentData(), -1)
                    self.assertIn("Safety backup", page.reset_message.text())
                    self.assertFalse(page.reset_button.isEnabled())
                    first.close()
                    reopened = TarkovWikiLite(sandbox_root=root)
                    self.assertEqual(reopened.pmc_page.level_spin.value(), 1)
                    self.assertEqual(reopened.pmc_page.count_labels["completed"].text(), "0")
                    self.assertEqual(reopened.progress.get_quest_statuses("pve"), {"quest": COMPLETED})
                    self.assertEqual(reopened.settings.value("pmc/regular/level", type=int), 45)
                finally:
                    for window in (first, reopened):
                        if window is not None:
                            window.close()
                            window.deleteLater()
