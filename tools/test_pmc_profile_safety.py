"""Exercise profile isolation using synthetic files only."""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from tools import pmc_profile_safety
from tools.pmc_profile_safety import completed_quest_ids, isolated_sqlite, open_audit_output


class TemporarySQLiteTests(unittest.TestCase):
    def test_blocks_paths_outside_the_isolated_root_but_allows_own_files_and_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            outside = Path(directory).resolve() / "progress.db"
            with isolated_sqlite() as root:
                with self.assertRaisesRegex(ValueError, "outside the isolated test profile"):
                    sqlite3.connect(outside)
                with self.assertRaisesRegex(ValueError, "instead of a URI"):
                    sqlite3.connect(outside.as_uri(), uri=True)
                with tempfile.TemporaryDirectory() as nested:
                    inside = Path(nested) / "progress.db"
                    self.assertTrue(inside.resolve().is_relative_to(root))
                    with closing(sqlite3.connect(inside)) as connection:
                        connection.execute("CREATE TABLE fixture (id INTEGER)")
                    self.assertTrue(inside.is_file())
                with closing(sqlite3.connect(":memory:")) as connection:
                    self.assertEqual(connection.execute("SELECT 1").fetchone(), (1,))
            self.assertFalse(outside.exists())

    def test_rejects_hard_link_even_when_path_is_inside_isolation(self):
        with tempfile.TemporaryDirectory() as directory:
            outside = Path(directory) / "progress.db"
            outside.write_bytes(b"synthetic file")
            with isolated_sqlite() as root:
                alias = root / "progress.db"
                os.link(outside, alias)
                with self.assertRaisesRegex(ValueError, "Hard-linked SQLite files"):
                    sqlite3.connect(alias)
            self.assertEqual(outside.read_bytes(), b"synthetic file")


class DiagnosticSnapshotTests(unittest.TestCase):
    def test_default_blank_progress_opens_no_database(self):
        with patch.object(pmc_profile_safety, "ProgressManager") as manager:
            self.assertEqual(completed_quest_ids("regular"), set())
        manager.assert_not_called()

    def test_legacy_migration_runs_on_the_copy_and_respects_mode(self):
        with isolated_sqlite() as root:
            snapshot = root / "legacy.db"
            with closing(sqlite3.connect(snapshot)) as db, db:
                db.execute("""CREATE TABLE quest_progress (
                    mode TEXT NOT NULL, quest_id TEXT NOT NULL, completed INTEGER NOT NULL DEFAULT 0,
                    pinned INTEGER NOT NULL DEFAULT 0, updated_at TEXT, PRIMARY KEY (mode, quest_id)
                )""")
                db.executemany("INSERT INTO quest_progress (mode, quest_id, completed) VALUES (?, ?, ?)", [
                    ("regular", "quest-a", 1), ("regular", "quest-b", 0), ("pve", "quest-c", 1),
                ])
            original = snapshot.read_bytes()
            self.assertEqual(completed_quest_ids("regular", snapshot), {"quest-a"})
            self.assertEqual(completed_quest_ids("pve", snapshot), {"quest-c"})
            self.assertEqual(snapshot.read_bytes(), original)

    def test_rejects_production_input_and_snapshots_with_sidecars(self):
        with isolated_sqlite() as root:
            production_directory = root / "sample-project"
            source = production_directory / "data" / "progress.db"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"synthetic profile")
            with patch.object(pmc_profile_safety, "_PROJECT_ROOT", production_directory):
                with self.assertRaisesRegex(ValueError, "standalone copy of the profile"):
                    completed_quest_ids("regular", source)
            sidecar = source.with_name("progress.db-wal")
            sidecar.write_bytes(b"simulated pending data")
            with self.assertRaisesRegex(ValueError, "without SQLite sidecar files"):
                completed_quest_ids("regular", source)
            self.assertEqual(source.read_bytes(), b"synthetic profile")
            self.assertEqual(sidecar.read_bytes(), b"simulated pending data")


class AuditOutputTests(unittest.TestCase):
    def test_audit_cannot_truncate_protected_files_or_create_sidecars(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(
            pmc_profile_safety, "_PROJECT_ROOT", Path(directory),
        ):
            project = Path(directory)
            database = project / "data" / "progress.db"
            preferences = project / "config" / "preferences.ini"
            for path in (database, preferences):
                path.parent.mkdir()
                path.write_bytes(b"original fixture")
                with self.assertRaisesRegex(ValueError, "outside the application profile"):
                    open_audit_output(path)
                self.assertEqual(path.read_bytes(), b"original fixture")
            sidecar = database.with_name("progress.db-shm")
            with self.assertRaisesRegex(ValueError, "outside the application profile"):
                open_audit_output(sidecar)
            self.assertFalse(sidecar.exists())
            alias = project / "hardlink.jsonl"
            os.link(database, alias)
            with self.assertRaisesRegex(ValueError, "hard-linked"):
                open_audit_output(alias)
            self.assertEqual(database.read_bytes(), b"original fixture")
            output = project / "details.jsonl"
            with open_audit_output(output) as file:
                file.write("{}\n")
            self.assertEqual(output.read_text(encoding="utf-8"), "{}\n")
