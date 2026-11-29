"""Portable, versioned snapshots of the player's progress."""

import hashlib
import hmac
import json
import math
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QIODevice, QSaveFile

from app.branding import APP_NAME
from app.models.game_modes import LEGACY_MODES, is_seasonal, stored_season, valid_profile_mode
from app.models.pmc_item_inventory import MAX_ITEM_COUNT
from app.models.pmc_main_goals import ENDING_IDS, MAIN_GOAL_IDS
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.story_catalog import STORY_PROGRESS_FIELD, load_progress
from app.models.pmc_visibility import TOUR_STAGES
from app.models.quest_status import STATUS_LABELS
from app.services.pmc_onboarding import finish_onboarding, require_pending
from app.services.pmc_profile_settings import is_profile_key, profile_snapshot, store_profile
from app.services.progress_manager import ProgressManager


FORMAT = "tarkov-wiki-lite-progress"
VERSION = 3
MAX_BYTES = 32 * 1024 * 1024
# Fixed order and primary key length are part of format v1.
TABLES = {
    "quest_progress": ("mode quest_id status pinned updated_at", 2),
    "objective_progress": ("mode quest_id objective_id progress updated_at", 3),
    "hideout_station_progress": ("mode station_id level", 2),
    "pmc_item_inventory": ("mode item_id owned fir", 2),
    "pmc_tracked_goals": ("mode goal_id", 2),
    "pmc_goal_observations": ("mode expanded_pockets fence_reputation target_ending achieved_ending", 1),
}


class TransferError(ValueError):
    """The progress package cannot be processed."""


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _unique_object(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise TransferError("The file contains duplicate JSON fields.")
    return values


def _integer(value, minimum=0, maximum=2**63 - 1):
    return type(value) is int and minimum <= value <= maximum


def _text(value):
    return isinstance(value, str) and bool(value) and "\x00" not in value


def _nullable(value, validator):
    return value is None or validator(value)


def _date(value):
    return value is None or isinstance(value, str)


def _row_valid(table, row):
    values = row[1:]
    if table == "quest_progress":
        quest, status, pinned, stamp = values
        return _text(quest) and isinstance(status, str) and status in STATUS_LABELS and _integer(pinned, 0, 1) and _date(stamp)
    if table == "objective_progress":
        quest, objective, count, stamp = values
        return _text(quest) and _text(objective) and _integer(count) and _date(stamp)
    if table == "hideout_station_progress":
        station, level = values
        return _text(station) and _integer(level)
    if table == "pmc_item_inventory":
        item, owned, fir = values
        return (isinstance(item, str) and len(item) == 24 and all(c in "0123456789abcdef" for c in item)
                and _integer(owned, 0, MAX_ITEM_COUNT) and _nullable(fir, lambda n: _integer(n, 0, owned)))
    if table == "pmc_tracked_goals":
        return values[0] in MAIN_GOAL_IDS
    pockets, reputation, target, achieved = values
    return (_nullable(pockets, lambda n: _integer(n, 0, 1))
            and _nullable(reputation, lambda n: type(n) in (int, float) and math.isfinite(n))
            and (target is None or target in ENDING_IDS) and (achieved is None or achieved in ENDING_IDS))


def _profile_value_valid(key, value):
    field = key.split("/", 2)[2]
    if field == "name":
        return isinstance(value, str) and len(value) <= 48
    if field == "faction":
        return value in ("USEC", "BEAR")
    if field in ("visible_quests", "hidden_quests"):
        if not isinstance(value, str):
            return False
        entries = json.loads(value)
        return isinstance(entries, list) and all(_text(entry) for entry in entries)
    if field == STORY_PROGRESS_FIELD:
        if not isinstance(value, str):
            return False
        load_progress(value)
        return True
    if field == f"story/{BOREAS_C1_HANDOFF}":
        return type(value) is bool or str(value).strip().lower() in ("true", "false", "yes", "no", "1", "0")
    if isinstance(value, str) and len(value) <= 4:
        value = int(value)
    if field == "level":
        return _integer(value, 1, 79)
    if field == "tour_stage":
        return _integer(value, 0, len(TOUR_STAGES) - 1)
    if field == "ll_semantics_version":
        return _integer(value, 1, 2)
    return _integer(value, -1, 4)


def _local_profile_values(profile):
    """Export the same effective values My PMC reads from legacy installations."""
    values = {}
    adjusted = []
    for key, value in profile.items():
        if not is_profile_key(key):
            raise TransferError(f"Unsupported local My PMC field: {key}.")
        try:
            if _profile_value_valid(key, value):
                values[key] = value
                continue
        except (ValueError, TypeError, RecursionError):
            pass
        field = key.split("/", 2)[2]
        if field == "name":
            normalized = str(value)[:48]
        elif field == "faction":
            normalized = "USEC"
        elif field == STORY_PROGRESS_FIELD:
            normalized = '{"done":[],"choices":{}}'
        elif field.startswith("story/"):
            normalized = str(value).strip().lower() in ("true", "1", "yes")
        elif field in ("visible_quests", "hidden_quests"):
            try:
                items = json.loads(str(value))
            except (ValueError, RecursionError):
                items = []
            normalized = json.dumps([item for item in items if _text(item)] if isinstance(items, list) else [])
        else:
            try:
                number = int(value)
            except (ValueError, TypeError, OverflowError):
                number = None
            if field == "level":
                normalized = min(79, max(1, number if number is not None else 1))
            elif field == "tour_stage":
                normalized = number if number is not None and 0 <= number < len(TOUR_STAGES) else 0
            elif field == "ll_semantics_version":
                normalized = 1 if str(value) in ("", "1") else 2
            else:
                normalized = number if number is not None and -1 <= number <= 4 else -1
        values[key] = normalized
        adjusted.append(key)
    return values, tuple(adjusted)


def _validate_payload(payload, *, version=None):
    fields = {"tables", "pmc_profile"}
    if not isinstance(payload, dict):
        raise TransferError("The progress payload is incomplete.")
    if version in (2, VERSION) or (version is None and "legacy_hideout_modes" in payload):
        fields.add("legacy_hideout_modes")
        modes = payload.get("legacy_hideout_modes")
        if (not isinstance(modes, list) or any(mode not in ProgressManager.VALID_MODES for mode in modes)
                or len(modes) != len(set(modes))):
            raise TransferError("Invalid legacy Hideout modes.")
    if version == VERSION or (version is None and "seasonal_profiles" in payload):
        fields.add("seasonal_profiles")
        profiles = payload.get("seasonal_profiles")
        if (not isinstance(profiles, list) or not all(is_seasonal(mode) for mode in profiles)
                or len(profiles) != len(set(profiles))):
            raise TransferError("Invalid Seasonal profile list.")
    supported = (*LEGACY_MODES, *payload.get("seasonal_profiles", ())) if "seasonal_profiles" in fields else LEGACY_MODES
    if set(payload) != fields:
        raise TransferError("The progress payload is incomplete.")
    tables = payload["tables"]
    if not isinstance(tables, dict) or set(tables) != set(TABLES):
        raise TransferError("The progress file is missing required tables or contains unsupported tables.")
    for table, (columns, key_size) in TABLES.items():
        rows = tables[table]
        if not isinstance(rows, list):
            raise TransferError(f"Invalid records for {table}.")
        keys = set()
        for row in rows:
            if (not isinstance(row, list) or len(row) != len(columns.split())
                    or row[0] not in supported or not _row_valid(table, row)):
                raise TransferError(f"Invalid record in {table}.")
            key = tuple(row[:key_size])
            if key in keys:
                raise TransferError(f"Duplicate record in {table}.")
            keys.add(key)
    profile = payload["pmc_profile"]
    if not isinstance(profile, dict):
        raise TransferError("Invalid My PMC profile.")
    for key, value in profile.items():
        if not is_profile_key(key) or key.split("/", 2)[1] not in supported or not _profile_value_valid(key, value):
            raise TransferError(f"Invalid My PMC field: {key[:120]}.")
    return payload


def _check_sqlite(connection):
    if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise TransferError("The local progress database did not pass the SQLite integrity check.")


class ProgressTransfer:
    def __init__(self, progress, settings, backup_directory):
        self.progress = progress
        self.settings = settings
        self.backup_directory = Path(backup_directory)
        self.normalized_fields = ()

    def _snapshot(self, connection):
        _check_sqlite(connection)
        tables = {
            table: [list(row) for row in connection.execute(
                f"SELECT {', '.join(columns.split())} FROM {table} ORDER BY {', '.join(columns.split()[:key_size])}"
            )]
            for table, (columns, key_size) in TABLES.items()
        }
        profile, self.normalized_fields = _local_profile_values(profile_snapshot(connection, self.settings))
        modes = [mode for (mode,) in connection.execute("SELECT mode FROM hideout_legacy_mode ORDER BY mode")]
        seasonal = {row[0] for rows in tables.values() for row in rows if is_seasonal(row[0])}
        seasonal.update(key.split("/", 2)[1] for key in profile if is_seasonal(key.split("/", 2)[1]))
        return {"tables": tables, "pmc_profile": profile, "legacy_hideout_modes": modes,
                "seasonal_profiles": sorted(seasonal)}

    def normalization_notice(self):
        if not self.normalized_fields:
            return ""
        return " The backup uses effective values for legacy settings: " + ", ".join(self.normalized_fields) + "."

    @staticmethod
    def _write(path, payload):
        content = _json_bytes({
            "format": FORMAT, "version": VERSION, "created_at": datetime.now(timezone.utc).isoformat(),
            "sha256": hashlib.sha256(_json_bytes(payload)).hexdigest(), "payload": payload,
        })
        if len(content) > MAX_BYTES:
            raise TransferError("The progress file exceeds the supported size.")
        output = QSaveFile(str(path))
        output.setDirectWriteFallback(False)
        if not output.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(output.errorString())
        if output.write(content) != len(content):
            output.cancelWriting()
            raise OSError(output.errorString())
        if not output.commit():
            raise OSError(output.errorString())

    def export(self, path):
        path = Path(path)
        protected = [self.progress.database_path, Path(self.settings.fileName())]
        if path.suffix.lower() != ".json" or any(path.resolve() == p.resolve() for p in protected):
            raise TransferError("Choose a JSON file outside the active profile files.")
        with closing(self.progress._connect()) as connection, connection:
            connection.execute("BEGIN")
            payload = self._snapshot(connection)
        _validate_payload(payload)
        self._write(path, payload)

    def _backup(self, payload):
        self.backup_directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = self.backup_directory / f"progress-{timestamp}-{uuid4().hex}.json"
        if path.exists():
            raise FileExistsError("A backup already exists at the generated path.")
        self._write(path, payload)
        return path

    def create_backup(self):
        with closing(self.progress._connect()) as connection, connection:
            connection.execute("BEGIN")
            payload = self._snapshot(connection)
        _validate_payload(payload)
        return self._backup(payload)

    @staticmethod
    def read(path):
        try:
            if not Path(path).is_file():
                raise OSError("The selected progress file does not exist.")
            with open(path, "rb") as source:
                data = source.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise TransferError("The progress file exceeds the supported size.")
            envelope = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object)
            if not isinstance(envelope, dict) or envelope.get("format") != FORMAT:
                raise TransferError(f"This file is not an {APP_NAME} progress package.")
            version = envelope.get("version")
            if type(version) is not int or version not in (1, 2, VERSION):
                raise TransferError("This progress package version is not supported.")
            if set(envelope) != {"format", "version", "created_at", "sha256", "payload"}:
                raise TransferError("The progress package metadata is incomplete.")
            datetime.fromisoformat(envelope["created_at"])
            payload = envelope["payload"]
            checksum = envelope["sha256"]
            if not isinstance(checksum, str) or not checksum.isascii() or not hmac.compare_digest(
                checksum, hashlib.sha256(_json_bytes(payload)).hexdigest(),
            ):
                raise TransferError("The progress package checksum does not match.")
            return _validate_payload(payload, version=version)
        except TransferError:
            raise
        except (ValueError, TypeError, RecursionError, OverflowError) as error:
            raise TransferError("The progress package is corrupt or contains invalid data.") from error

    @contextmanager
    def _backed_up_transaction(self):
        with closing(self.progress._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            before = self._snapshot(connection)
            _validate_payload(before)
            backup = self._backup(before)
            if self.read(backup) != before:
                raise TransferError("The safety backup does not match current progress.")
            yield connection, before, backup
            _check_sqlite(connection)

    def replace(self, payload, *, setup_mode=None):
        """Replace only personal data in one transaction."""
        _validate_payload(payload)
        with self._backed_up_transaction() as (connection, before, backup):
            if setup_mode is not None:
                require_pending(connection, self.settings)
            replaced_modes = (*LEGACY_MODES, *payload.get("seasonal_profiles", ()))
            mode_slots = ", ".join("?" for _ in replaced_modes)
            for table, (columns, _) in TABLES.items():
                fields = columns.split()
                connection.execute(f"DELETE FROM {table} WHERE mode IN ({mode_slots})", replaced_modes)
                connection.executemany(
                    f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({', '.join('?' for _ in fields)})",
                    payload["tables"][table],
                )
            connection.execute("DELETE FROM hideout_legacy_mode")
            modes = payload.get("legacy_hideout_modes", ProgressManager.VALID_MODES)
            connection.executemany("INSERT INTO hideout_legacy_mode VALUES (?)", ((mode,) for mode in modes))
            retained = {key: value for key, value in before["pmc_profile"].items()
                        if key.split("/", 2)[1] not in replaced_modes}
            store_profile(connection, retained | payload["pmc_profile"])
            if setup_mode is not None:
                finish_onboarding(connection, setup_mode)
        return backup

    def convert_hideout_levels(self, mode, station_ids):
        """Back up progress before recording missing catalog stations as unbuilt."""
        if (mode not in ProgressManager.VALID_MODES or not station_ids
                or any(not isinstance(station_id, str) or not station_id.strip() for station_id in station_ids)):
            raise TransferError("A game mode and its station catalog are required.")
        with self._backed_up_transaction() as (connection, before, backup):
            if mode not in before["legacy_hideout_modes"]:
                raise TransferError("This Hideout has already been converted.")
            self.progress._insert_missing_hideout_levels(connection, mode, station_ids)
            connection.execute("DELETE FROM hideout_legacy_mode WHERE mode = ?", (mode,))
        return backup

    def reset_mode(self, mode):
        """Clear one character's progress after writing a verified backup."""
        if not valid_profile_mode(mode):
            raise TransferError("Select a valid PMC profile before resetting progress.")
        if is_seasonal(mode):
            season = stored_season(self.settings)
            if season is None or not season.active or season.profile_key != mode:
                raise TransferError("Identify the current season before resetting its Seasonal PvP profile.")
        with self._backed_up_transaction() as (connection, before, backup):
            connection.execute("DELETE FROM hideout_legacy_mode WHERE mode = ?", (mode,))
            for table in TABLES:
                if table != "pmc_tracked_goals":
                    connection.execute(f"DELETE FROM {table} WHERE mode = ?", (mode,))
            target = next((row[3] for row in before["tables"]["pmc_goal_observations"] if row[0] == mode), None)
            if target is not None:
                connection.execute(
                    "INSERT INTO pmc_goal_observations (mode, target_ending) VALUES (?, ?)", (mode, target),
                )
            prefix = f"pmc/{mode}/"
            values = {
                key: value for key, value in before["pmc_profile"].items()
                if not key.startswith(prefix) or key in (prefix + "name", prefix + "faction")
            }
            store_profile(connection, values)
        return backup
