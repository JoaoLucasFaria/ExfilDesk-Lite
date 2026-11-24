"""Persistent paths, legacy snapshots and lock behavior on temporary profiles."""

import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from app.models.quest_status import ACTIVE, COMPLETED
from app.services.pmc_profile_settings import PMCProfileSettings
from app.services.profile_storage import ProfileConflict, ProfileError, ProfileSession
from app.services.progress_manager import ProgressManager
from app.services.progress_transfer import ProgressTransfer
from app.ui.main_window import TarkovWikiLite


class _ProfileFixture:

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.legacy = self.root / "old installation"
        self.persistent = self.root / "local app data"
        self.database = self.legacy / "data" / "progress.db"
        self.ini = self.legacy / "config" / "preferences.ini"

    def legacy_profile(self):
        manager = ProgressManager(self.database)
        manager.set_quest_status("regular", "pvp", COMPLETED)
        manager.set_quest_status("pve", "pve", ACTIVE)
        manager.set_objective_progress("pve", "pve", "delivery", 4)
        prefs = QSettings(str(self.ini), QSettings.Format.IniFormat)
        prefs.setValue("pmc/regular/level", 999)
        prefs.setValue("pmc/pve/level", 17)
        prefs.setValue("companion/preferences/panel_width", 530)
        prefs.setValue("companion/preferences/overlay/position", "right")
        prefs.sync()
        return manager

    def session(self, legacy=None, **kwargs):
        session = ProfileSession(self.persistent, legacy or self.legacy, **kwargs)
        self.addCleanup(session.close)
        return session

class ProfileStorageTests(_ProfileFixture, TestCase):
    def test_migrates_wal_and_preferences_then_reopens_after_update(self):
        old = self.legacy_profile()
        with closing(old._connect()) as writer:
            self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
            writer.execute("INSERT INTO quest_progress(mode,quest_id,status) VALUES ('pve','wal','completed')")
            writer.commit()
            wal = self.database.with_name("progress.db-wal")
            originals = {path: path.read_bytes() for path in (self.database, self.ini, wal)}
            session = self.session()
            moved = ProgressManager(session.paths.database)
            self.assertEqual(moved.get_quest_statuses("pve"), {"pve": ACTIVE, "wal": COMPLETED})
            self.assertEqual(moved.get_quest_statuses("regular"), {"pvp": COMPLETED})
            self.assertEqual(moved.get_objective_progress("pve", "pve", "delivery"), 4)
            self.assertEqual(session.paths.preferences.read_bytes(), originals[self.ini])
            recovery, = session.paths.backups.glob("legacy-profile-*")
            self.assertEqual(ProgressManager(recovery / "data/progress.db").get_quest_statuses("pve"),
                             {"pve": ACTIVE, "wal": COMPLETED})
            self.assertTrue(all(path.read_bytes() == data for path, data in originals.items()))
            session.close()
            repeated = self.session()
            self.assertEqual(list(repeated.paths.backups.glob("legacy-profile-*")), [recovery])
            repeated.close()
        updated = self.session(self.root / "extracted update")
        self.assertEqual(updated.paths.database, session.paths.database)
        self.assertEqual(ProgressManager(updated.paths.database).get_quest_statuses("pve"),
                         {"pve": ACTIVE, "wal": COMPLETED})

    def test_interruption_preserves_source_and_publishes_only_complete_profile(self):
        self.legacy_profile()
        originals = {path: path.read_bytes() for path in (self.database, self.ini)}
        rename = Path.rename

        def interrupt(path, target):
            if path.name == "ready":
                raise OSError("simulated interruption")
            return rename(path, target)

        with patch.object(Path, "rename", interrupt), self.assertRaisesRegex(OSError, "interruption"):
            self.session()
        self.assertFalse((self.persistent / "profile" / "data/progress.db").exists())
        self.assertTrue(all(path.read_bytes() == data for path, data in originals.items()))
        self.assertEqual(len(list((self.persistent / "backups").glob("legacy-profile-*"))), 1)
        resumed = self.session()
        self.assertEqual(ProgressManager(resumed.paths.database).get_quest_statuses("regular"), {"pvp": COMPLETED})

    def test_conflict_requires_an_explicit_choice_and_archives_both_sources_safely(self):
        initial = self.session()
        persistent = ProgressManager(initial.paths.database)
        persistent.set_quest_status("regular", "new", ACTIVE)
        initial.close()
        self.legacy_profile()
        before = initial.paths.database.read_bytes(), self.database.read_bytes(), self.ini.read_bytes()
        with self.assertRaisesRegex(ProfileConflict, "Two profiles"):
            self.session()
        self.assertFalse(initial.paths.backups.exists())
        resolved = self.session(accept_conflict=True)
        self.assertEqual(persistent.get_quest_statuses("regular"), {"new": ACTIVE})
        self.assertEqual((initial.paths.database.read_bytes(), self.database.read_bytes(), self.ini.read_bytes()), before)
        recovery, = resolved.paths.backups.glob("legacy-profile-*")
        self.assertEqual(ProgressManager(recovery / "data/progress.db").get_quest_statuses("regular"),
                         {"pvp": COMPLETED})
        resolved.close()
        resumed = self.session()
        self.assertEqual(list(resumed.paths.backups.glob("legacy-profile-*")), [recovery])

    def test_invalid_legacy_database_stays_in_place(self):
        self.database.parent.mkdir(parents=True)
        self.database.write_bytes(b"not a sqlite database")
        with self.assertRaises(sqlite3.DatabaseError):
            self.session()
        self.assertEqual(self.database.read_bytes(), b"not a sqlite database")
        self.assertFalse((self.persistent / "profile").exists())

    def test_legacy_values_do_not_block_backup_restore_or_seasonal_reset(self):
        self.legacy_profile()
        active = self.session()
        prefs = QSettings(str(active.paths.preferences), QSettings.Format.IniFormat)
        manager = ProgressManager(active.paths.database)
        transfer = ProgressTransfer(manager, prefs, active.paths.backups)
        pre_reset = transfer.reset_mode("regular")
        self.assertIn("pmc/regular/level", transfer.normalization_notice())
        self.assertEqual(transfer.read(pre_reset)["pmc_profile"]["pmc/regular/level"], 79)
        self.assertEqual(prefs.value("pmc/regular/level", type=int), 999)
        self.assertEqual(manager.get_quest_statuses("regular"), {})
        self.assertEqual(manager.get_quest_statuses("pve"), {"pve": ACTIVE})
        portable = self.root / "portable.json"
        transfer.export(portable)
        self.assertTrue(portable.is_file())
        transfer.replace(transfer.read(pre_reset))
        current = PMCProfileSettings(manager, prefs)
        self.assertEqual(current.value("pmc/regular/level"), 79)
        self.assertEqual(current.value("pmc/pve/level"), prefs.value("pmc/pve/level"))
        self.assertEqual(int(current.value("pmc/pve/level")), 17)
        self.assertEqual(prefs.value("companion/preferences/panel_width", type=int), 530)
        self.assertEqual(prefs.value("companion/preferences/overlay/position"), "right")
        self.assertEqual(ProgressManager(self.database).get_quest_statuses("regular"), {"pvp": COMPLETED})

    def test_stale_lock_from_an_exited_process_is_recovered(self):
        self.persistent.mkdir()
        lock_path = self.persistent / "profile.lock"
        code = (
            "import os, sys; from PySide6.QtCore import QLockFile; "
            "lock = QLockFile(sys.argv[1]); assert lock.tryLock(0); os._exit(0)"
        )
        subprocess.run([sys.executable, "-c", code, str(lock_path)], check=True, timeout=15)
        self.assertTrue(lock_path.is_file())
        session = self.session()
        session.close()
        self.assertFalse(lock_path.exists())


class PersistentWindowTests(_ProfileFixture, TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_read_only_installation_and_second_window_cannot_write_during_reset(self):
        self.legacy_profile()
        mkdir = Path.mkdir

        def write_outside_installation(path, *args, **kwargs):
            if path.is_relative_to(self.legacy):
                raise PermissionError("installation is read-only")
            return mkdir(path, *args, **kwargs)

        with (
            patch("app.ui.main_window.APP_DIR", self.legacy),
            patch("app.ui.main_window.CACHE_DIR", self.legacy / "cache"),
            patch("app.ui.main_window.user_data_root", return_value=self.persistent),
            patch("app.ui.main_window.TarkovApi.get_json"),
            patch.object(Path, "mkdir", write_outside_installation),
        ):
            first = TarkovWikiLite()
            sandbox = None
            try:
                paths = first.profile_session.paths
                self.assertEqual(first.progress.database_path, paths.database)
                self.assertEqual(Path(first.settings.fileName()), paths.preferences)
                self.assertEqual(first.cache.cache_dir, paths.cache)
                self.assertEqual(first.guide_images.cache_dir.parent, paths.cache)
                self.assertEqual(first.items_page.spawn_locations.cache_directory.parent, paths.cache)
                self.assertEqual(first.settings_page.transfer.backup_directory, paths.backups)
                self.assertFalse(hasattr(first, "onboarding_page"))
                first.open_companion_mode()
                self.assertEqual(first.companion_window.guide_images.cache_dir.parent, paths.cache)
                with self.assertRaisesRegex(ProfileError, "already has this profile open"):
                    TarkovWikiLite()
                first.settings_page.transfer.reset_mode("regular")
                first._reload_transferred_progress()
                self.assertEqual(first.pmc_page.level_spin.value(), 1)
                with self.assertRaisesRegex(ProfileError, "already has this profile open"):
                    TarkovWikiLite()
                sandbox = TarkovWikiLite(sandbox_root=self.root / "sandbox", legacy_root=self.legacy)
                self.assertEqual(sandbox.progress.get_quest_statuses("regular"), {"pvp": COMPLETED})
                self.assertFalse(sandbox.cache.cache_dir.is_relative_to(self.persistent))
                self.assertEqual(first.progress.get_quest_statuses("regular"), {})
            finally:
                if sandbox:
                    sandbox.close()
                    sandbox.deleteLater()
                if hasattr(first, "companion_window"):
                    first.companion_window.close()
                    first.companion_window.deleteLater()
                first.close()
                first.deleteLater()
            second = TarkovWikiLite()
            try:
                self.assertEqual(second.pmc_page.level_spin.value(), 1)
                self.assertEqual(second.progress.get_quest_statuses("pve"), {"pve": ACTIVE})
            finally:
                second.close()
                second.deleteLater()
