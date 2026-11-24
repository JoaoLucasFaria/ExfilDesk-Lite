"""Isolate SQLite access for PMC diagnostics, benchmarks, and tests."""

import os
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from shutil import copyfileobj
from unittest.mock import patch

from app.services.progress_manager import ProgressManager


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SIDECARS = ("-wal", "-shm", "-journal")
_PROFILE_DATABASES = ("data/progress.db", "progress.db")


@contextmanager
def isolated_sqlite():
    """Allow SQLite only in a fresh per-run directory or in memory."""
    with tempfile.TemporaryDirectory(prefix="tarkov-isolated-sqlite-") as directory:
        root = Path(directory).resolve()
        connect = sqlite3.connect

        def guarded_connect(database, *args, **kwargs):
            name = os.fsdecode(database)
            if name == ":memory:":
                return connect(database, *args, **kwargs)
            if name.casefold().startswith("file:"):
                raise ValueError("Use a plain temporary SQLite path instead of a URI.")
            target = Path(name).resolve()
            if not target.is_relative_to(root) or target == root or target.is_relative_to(_PROJECT_ROOT):
                raise ValueError("SQLite access outside the isolated test profile is blocked.")
            if target.exists() and target.stat().st_nlink > 1:
                raise ValueError("Hard-linked SQLite files are blocked in the isolated profile.")
            return connect(target, *args, **kwargs)

        with patch.object(tempfile, "tempdir", str(root)), patch.object(sqlite3, "connect", guarded_connect):
            yield root


def _copy_standalone_snapshot(snapshot, target):
    source = Path(snapshot).resolve()
    if source in ((_PROJECT_ROOT / name).resolve() for name in _PROFILE_DATABASES):
        raise ValueError("Use a standalone copy of the profile database.")
    if any(source.with_name(source.name + suffix).exists() for suffix in _SIDECARS):
        raise ValueError("Use a standalone snapshot without SQLite sidecar files.")
    before = source.stat()
    if before.st_nlink > 1:
        raise ValueError("Use a standalone copy instead of a hard-linked snapshot.")
    with source.open("rb") as reader:
        header = reader.read(20)
        if header[:16] != b"SQLite format 3\x00" or header[18:20] != b"\x01\x01":
            raise ValueError("Use a standalone SQLite snapshot in rollback-journal format.")
        reader.seek(0)
        with target.open("xb") as writer:
            copyfileobj(reader, writer)
    after = source.stat()
    if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
            or target.stat().st_size != before.st_size
            or any(source.with_name(source.name + suffix).exists() for suffix in _SIDECARS)):
        raise ValueError("The snapshot changed during the copy.")


def completed_quest_ids(mode, snapshot=None):
    """Read explicit offline input via a temporary copy, or use a blank profile."""
    if snapshot is None:
        return set()
    with isolated_sqlite() as root:
        database = root / "progress.db"
        _copy_standalone_snapshot(snapshot, database)
        try:
            return ProgressManager(database).get_completed_quest_ids(mode)
        except sqlite3.DatabaseError as error:
            raise ValueError("The supplied SQLite snapshot could not be read.") from error


def open_audit_output(output):
    """Keep a mistyped audit output path from truncating profile files."""
    names = ("config/preferences.ini", *(db + ending for db in _PROFILE_DATABASES for ending in ("", *_SIDECARS)))
    target = Path(output).resolve()
    if target in ((_PROJECT_ROOT / name).resolve() for name in names):
        raise ValueError("Choose a report path outside the application profile files.")
    if target.exists() and target.stat().st_nlink > 1:
        raise ValueError("Choose a report path that is not hard-linked to another file.")
    return target.open("w", encoding="utf-8")
