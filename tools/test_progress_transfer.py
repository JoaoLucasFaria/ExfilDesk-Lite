"""Portable progress, restore transactions and Settings integration."""

import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.pmc_item_inventory import ItemInventory
from app.models.quest_status import ACTIVE, COMPLETED, FAILED
from app.services.progress_manager import ProgressManager
from app.services.pmc_profile_settings import PMCProfileSettings
from app.services.progress_transfer import ProgressTransfer, TransferError, _json_bytes
from app.ui.main_window import TarkovWikiLite


ITEM = "59faff1d86f7746c51718c9c"
COMPANION_KEY = "companion/preferences/panel_width"


class ProgressTransferTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.install("source")
        self.target = self.install("target")
        self.package = self.root / "transfer.json"

    def install(self, name):
        root = self.root / name
        progress = ProgressManager(root / "progress.db")
        settings = QSettings(str(root / "preferences.ini"), QSettings.Format.IniFormat)
        return ProgressTransfer(progress, settings, root / "backups")

    def seed_source(self):
        for mode, status, count in (("regular", COMPLETED, 2), ("pve", ACTIVE, 5)):
            progress = self.source.progress
            progress.set_quest_status(mode, "quest", status)
            progress.set_pinned(mode, "quest", mode == "regular")
            progress.set_objective_progress(mode, "quest", "delivery", count)
            progress.set_hideout_level(mode, "workbench", count)
            progress.set_item_inventory(mode, ITEM, ItemInventory(count + 1, count - 1))
            progress.set_main_goal_tracked(mode, "bigger_pockets", True)
            progress.set_main_goal_observation(mode, "expanded_pockets", mode == "pve")
            progress.set_main_goal_observation(mode, "target_ending", "survivor")
            settings = self.source.settings
            settings.setValue(f"pmc/{mode}/name", f"PMC {mode}")
            settings.setValue(f"pmc/{mode}/level", 20 + count)
            settings.setValue(f"pmc/{mode}/traders/Mechanic", 2)
            settings.setValue(f"pmc/{mode}/tour_stage", 1)
        self.source.settings.setValue(COMPANION_KEY, 710)
        self.source.settings.sync()

    def test_roundtrip_all_data_and_safety_backup_preserve_visual_settings(self):
        self.seed_source()
        self.target.settings.setValue(COMPANION_KEY, 480)
        self.target.settings.setValue("pmc/regular/level", 9)
        self.target.settings.sync()
        original_target_ini = Path(self.target.settings.fileName()).read_bytes()
        self.target.progress.set_quest_status("regular", "target-only", FAILED)
        with closing(self.target.progress._connect()) as connection, connection:
            connection.execute("CREATE TABLE catalog_fixture (name TEXT)")
            connection.execute("INSERT INTO catalog_fixture VALUES ('global catalog')")
        source_before = self.source.progress.database_path.read_bytes()
        self.source.export(self.package)
        self.assertEqual(self.source.progress.database_path.read_bytes(), source_before)
        imported = self.source.read(self.package)
        self.assertNotIn(COMPANION_KEY, imported["pmc_profile"])
        backup = self.target.replace(imported)
        self.assertEqual(self.target.progress.get_quest_statuses("pve"), {"quest": ACTIVE})
        self.assertEqual(Path(self.target.settings.fileName()).read_bytes(), original_target_ini)
        current = self.target.create_backup()
        self.assertNotEqual(backup, current)
        self.assertEqual(self.target.read(current), imported)
        with closing(self.target.progress._connect()) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            self.assertEqual(connection.execute("SELECT name FROM catalog_fixture").fetchone(), ("global catalog",))
        safety = self.target.replace(self.target.read(backup))
        self.assertEqual(self.target.read(safety), imported)
        self.assertEqual(self.target.progress.get_quest_statuses("regular"), {"target-only": FAILED})
        self.assertEqual(self.target.read(self.target.create_backup())["pmc_profile"], {"pmc/regular/level": 9})
        self.assertEqual(Path(self.target.settings.fileName()).read_bytes(), original_target_ini)

    def test_import_version_one_keeps_unspecified_hideout_levels_unconfirmed(self):
        self.source.progress.set_hideout_level("regular", "workbench", 1)
        self.source.export(self.package)
        envelope = json.loads(self.package.read_bytes())
        envelope["version"] = 1
        del envelope["payload"]["legacy_hideout_modes"]
        del envelope["payload"]["seasonal_profiles"]
        envelope["sha256"] = hashlib.sha256(_json_bytes(envelope["payload"])).hexdigest()
        self.package.write_bytes(_json_bytes(envelope))

        self.target.replace(self.target.read(self.package))
        station_ids = ("workbench", "generator")
        self.assertEqual(
            self.target.progress.get_hideout_levels("regular", station_ids=station_ids), {"workbench": 1},
        )
        self.assertEqual(self.target.progress.get_hideout_levels("pve", station_ids=station_ids), {})
        self.target.reset_mode("regular")
        self.assertEqual(
            self.target.progress.get_hideout_levels("regular", station_ids=station_ids),
            {"workbench": 0, "generator": 0},
        )
        self.assertEqual(self.target.progress.get_hideout_levels("pve", station_ids=station_ids), {})

    def test_backup_and_restore_include_committed_wal_records(self):
        with closing(self.source.progress._connect()) as writer, closing(self.target.progress._connect()) as target:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            self.assertEqual(target.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            writer.execute("INSERT INTO quest_progress(mode, quest_id, status) VALUES ('pve', 'wal-quest', 'active')")
            writer.commit()
            self.assertTrue(Path(str(self.source.progress.database_path) + "-wal").stat().st_size)
            backup = self.source.create_backup()
            self.target.replace(self.target.read(backup))
            self.assertEqual(self.target.progress.get_quest_statuses("pve"), {"wal-quest": ACTIVE})
            self.assertEqual(target.execute("PRAGMA quick_check").fetchone(), ("ok",))

    def test_validation_rejects_corrupt_version_checksum_schema_and_modes(self):
        self.source.export(self.package)
        original = json.loads(self.package.read_bytes())
        self.package.write_bytes(b"invalid json")
        with self.assertRaises(TransferError):
            self.source.read(self.package)
        for case in ("version", "format", "checksum", "missing table", "mode", "duplicate", "foreign preference"):
            with self.subTest(case=case):
                envelope = json.loads(json.dumps(original))
                payload = envelope["payload"]
                if case == "version":
                    envelope["version"] += 1
                elif case == "format":
                    envelope["format"] = "other"
                elif case == "checksum":
                    payload["pmc_profile"]["pmc/regular/level"] = 20
                elif case == "missing table":
                    del payload["tables"]["pmc_tracked_goals"]
                elif case == "mode":
                    payload["tables"]["quest_progress"].append(["unknown", "quest", ACTIVE, 0, None])
                elif case == "duplicate":
                    payload["tables"]["quest_progress"] = [["pve", "quest", ACTIVE, 0, None]] * 2
                else:
                    payload["pmc_profile"][COMPANION_KEY] = 600
                if case != "checksum":
                    envelope["sha256"] = hashlib.sha256(_json_bytes(payload)).hexdigest()
                self.package.write_bytes(_json_bytes(envelope))
                with self.assertRaises(TransferError):
                    self.source.read(self.package)
        with self.assertRaises(OSError):
            self.source.read(self.root / "missing.json")

    def test_failure_to_save_safety_backup_or_insert_rolls_back_both_modes(self):
        self.seed_source()
        self.target.progress.set_quest_status("regular", "original-pvp", FAILED)
        self.target.progress.set_quest_status("pve", "original-pve", COMPLETED)
        self.source.export(self.package)
        payload = self.source.read(self.package)
        original = self.target.read(self.target.create_backup())
        with patch.object(self.target, "_write", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                self.target.replace(payload)
        self.assertEqual(self.target.read(self.target.create_backup()), original)
        with closing(self.target.progress._connect()) as connection, connection:
            connection.execute("""
                CREATE TRIGGER fail_restore BEFORE INSERT ON hideout_station_progress
                BEGIN SELECT RAISE(ABORT, 'simulated restore failure'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "simulated restore failure"):
            self.target.replace(payload)
        self.assertEqual(self.target.read(self.target.create_backup()), original)


class DataManagementUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_settings_actions_confirm_and_reload_live_progress(self):
        with TemporaryDirectory() as folder, patch("app.ui.main_window.TarkovApi.get_json"):
            root = Path(folder)
            with patch("app.ui.main_window.CACHE_DIR", root / "cache"):
                window = TarkovWikiLite(sandbox_root=root)
            try:
                window.nav_buttons["settings"].click()
                page = window.settings_page
                window.settings.setValue(COMPANION_KEY, 550)
                window.settings.setValue("pmc/regular/level", 38)
                window.progress.set_quest_status("regular", "quest", COMPLETED)
                package = root / "export.json"
                with patch("app.ui.settings_page.QFileDialog.getSaveFileName", return_value=(str(package), "")):
                    page.data_buttons["Export Progress"].click()
                self.assertTrue(package.is_file())
                self.assertIn("Exported", page.data_message.text())
                page.data_buttons["Create Backup"].click()
                backup = next((root / "backups").glob("*.json"))
                self.assertIn(str(backup), page.data_message.text())
                window.progress.set_quest_status("regular", "quest", ACTIVE)
                window.settings.setValue("pmc/regular/level", 7)
                with patch("app.ui.settings_page.QFileDialog.getOpenFileName", return_value=(str(package), "")):
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
                        page.data_buttons["Import Progress"].click()
                    self.assertEqual(window.progress.get_quest_statuses("regular"), {"quest": ACTIVE})
                    self.assertEqual(len(list((root / "backups").glob("*.json"))), 1)
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                        page.data_buttons["Import Progress"].click()
                self.assertEqual(window.pmc_page.level_spin.value(), 38)
                self.assertEqual(window.progress.get_quest_statuses("regular"), {"quest": COMPLETED})
                self.assertEqual(window.settings.value(COMPANION_KEY, type=int), 550)
                window.pmc_page.level_spin.setValue(40)
                self.assertEqual(window.settings.value("pmc/regular/level", type=int), 7)
                reopened = ProgressManager(window.progress.database_path)
                self.assertEqual(PMCProfileSettings(reopened, window.settings).value("pmc/regular/level"), 40)
                with patch("app.ui.settings_page.QFileDialog.getOpenFileName", return_value=(str(backup), "")):
                    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                        page.data_buttons["Restore Backup"].click()
                self.assertEqual(window.pmc_page.level_spin.value(), 38)
                self.assertIn("Safety backup", page.data_message.text())
            finally:
                window.close()
                window.deleteLater()
