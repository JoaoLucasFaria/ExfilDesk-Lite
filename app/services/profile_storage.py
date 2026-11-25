"""Persistent profile paths, legacy recovery, and a single-writer session."""

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from PySide6.QtCore import QLockFile, QSettings, QStandardPaths

from app.branding import APP_NAME
from app.services.progress_manager import ProgressManager


class ProfileError(RuntimeError):
    pass


class ProfileConflict(ProfileError):
    def __init__(self, legacy, active):
        super().__init__(
            f'Two profiles were found.\n\nLegacy: {legacy}\nPersistent: {active}\n\n'
            "Continuing keeps the persistent profile and saves a validated recovery copy of the legacy data."
        )


@dataclass(frozen=True)
class ProfilePaths:
    profile: Path
    cache: Path
    backups: Path

    @property
    def database(self):
        return self.profile / "data" / "progress.db"

    @property
    def preferences(self):
        return self.profile / "config" / "preferences.ini"


_PROFILE_FILES = (
    "data/progress.db", "data/progress.db-wal", "data/progress.db-journal", "config/preferences.ini",
)
_RECEIPT = "legacy-migration.json"


def _signature(root):
    result = {}
    for name in _PROFILE_FILES:
        path = root / name
        try:
            with path.open("rb") as handle:
                digest = hashlib.sha256()
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
        except FileNotFoundError:
            continue
        result[name] = digest.hexdigest()
    return result


def _receipt_matches(path, signature):
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("signature") == signature
    except (OSError, ValueError, AttributeError):
        return False


def _write_receipt(path, source, signature):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps({"source": str(source), "signature": signature}), encoding="utf-8")
    temporary.replace(path)


def _check_db(connection):
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ProfileError("The legacy database failed its integrity check.")


def _copy_legacy(source, signature, workspace):
    """Read stable source files and let SQLite recover and back up a private copy."""
    if "data/progress.db" not in signature and any(key.endswith(("-wal", "-journal")) for key in signature):
        raise ProfileError("Legacy SQLite sidecars exist without their database.")
    raw = workspace / "raw"
    snapshot = workspace / "snapshot"
    snapshot.mkdir()
    for name in signature:
        target = raw / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, target)
    if _signature(raw) != signature or _signature(source) != signature:
        raise ProfileError("The legacy profile changed during migration. Close older copies and try again.")

    db = raw / "data" / "progress.db"
    if db.exists():
        if db.stat().st_size == 0:
            raise ProfileError("The legacy database file is empty.")
        out = snapshot / "data" / "progress.db"
        out.parent.mkdir()
        with closing(sqlite3.connect(db)) as original, closing(sqlite3.connect(out)) as destination:
            _check_db(original)
            original.backup(destination, pages=-1)
            _check_db(destination)
    ini = raw / "config" / "preferences.ini"
    if ini.exists():
        temp_settings = QSettings(str(ini), QSettings.Format.IniFormat)
        temp_settings.setFallbacksEnabled(False)
        temp_settings.allKeys()
        if temp_settings.status() != QSettings.Status.NoError:
            raise ProfileError("The legacy preferences file could not be read.")
        out = snapshot / "config" / "preferences.ini"
        out.parent.mkdir()
        shutil.copyfile(ini, out)
    return snapshot


def prepare_profile(root, legacy, *, accept_conflict=False):
    """Prepare paths while the caller holds the per-user profile lock."""
    root, legacy = Path(root).resolve(), Path(legacy).resolve()
    paths = ProfilePaths(root / "profile", root / "cache", root / "backups")
    if paths.profile == legacy:
        return paths
    signature = _signature(legacy)
    if not signature:
        return paths

    receipt = paths.profile / _RECEIPT
    existing = paths.database.exists() or paths.preferences.exists()
    if existing and _receipt_matches(receipt, signature):
        return paths
    if existing and not accept_conflict:
        raise ProfileConflict(legacy, paths.profile)

    with TemporaryDirectory(prefix=".profile-stage-", dir=root) as directory:
        workspace = Path(directory)
        snapshot = _copy_legacy(legacy, signature, workspace)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        paths.backups.mkdir(exist_ok=True)
        archive = paths.backups / f"legacy-profile-{stamp}-{uuid4().hex}"
        _write_receipt(snapshot / _RECEIPT, legacy, signature)
        snapshot.rename(archive)

        if not existing:
            ready = workspace / "ready"
            shutil.copytree(archive, ready)
            migrated = ProgressManager(ready / "data" / "progress.db")
            with closing(migrated._connect()) as connection:
                _check_db(connection)
            if _signature(legacy) != signature:
                raise ProfileError("The legacy profile changed. A recovery copy was saved. Close older copies and retry.")
            if paths.profile.exists():
                # Reuse an empty directory left by an interrupted initial launch only.
                # Any files in it must be preserved for manual recovery.
                try:
                    paths.profile.rmdir()
                except OSError as error:
                    raise ProfileError(f"Profile directory is not empty: {paths.profile}") from error
            ready.rename(paths.profile)
        else:
            _write_receipt(receipt, legacy, signature)
    return paths


def user_data_root():
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    if not location:
        raise ProfileError("The operating system did not provide a local application data directory.")
    return Path(location) / "TarkovWikiLite"


def seed_catalogs(source, target):
    """Reuse small public snapshots when present. Cache files do not define a profile."""
    source, target = Path(source), Path(target)
    if source.resolve() == target.resolve():
        return
    names = {"pmc_requirements.json", "item_names_en.json", "items_search_index_en.json"}
    names.update(f"{kind}_{mode}.json" for mode in ProgressManager.VALID_MODES for kind in (
        "tasks", "item_hideout_requirements", "item_station_names", "item_crafts", "item_barters",
        "trader_sell_prices",
    ))
    for name in sorted(names):
        origin, destination = source / name, target / name
        if not origin.is_file() or destination.exists():
            continue
        temporary = target / f".{name}-{uuid4().hex}.tmp"
        try:
            if origin.stat().st_size > 32 * 1024 * 1024:
                continue
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origin, temporary)
            temporary.replace(destination)
        except OSError:
            # Missing cache data can be regenerated by the existing catalog flows.
            continue
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


class ProfileSession:
    def __init__(self, root, legacy, *, accept_conflict=False):
        if not root:
            raise ProfileError("Windows did not provide a local application data directory.")
        root = Path(root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        self.lock = QLockFile(str(root / "profile.lock"))
        self.lock.setStaleLockTime(0)
        if not self.lock.tryLock(0):
            if self.lock.error() == QLockFile.LockError.LockFailedError:
                raise ProfileError(f'{APP_NAME} already has this profile open.\n\n{root}')
            raise ProfileError(f'Could not lock the profile directory.\n\n{root}')
        try:
            self.paths = prepare_profile(root, legacy, accept_conflict=accept_conflict)
        except (OSError, ValueError, sqlite3.Error, ProfileError):
            self.close()
            raise

    def close(self):
        self.lock.unlock()
