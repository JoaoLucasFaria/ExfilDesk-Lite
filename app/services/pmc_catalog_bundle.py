"""Verified read-only catalog bundle for My PMC, independent of saves and caches."""

import json
import os
import re
import stat
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from PySide6.QtCore import QLockFile

from app.models.pmc_special_rules import read_prerequisite_groups, resolve_variant_requirements
from app.models.quest import name_of
from app.models.quest_dependencies import get_quest_id
from app.services.item_hideout_requirements import CACHE_VERSION, _read
from app.services.pmc_enriched import SOURCE_URL, parse_requirements


BUNDLE_DIR = Path(__file__).resolve().parents[1] / "resources" / "pmc_catalogs"
FORMAT = "tarkov-wiki-lite-pmc"
VERSION = 1
MODES = ("regular", "pve")
QUEST_BASE = "https://api.tarkov-stammtisch.de/api/v2"
SOURCES = {"pmc_requirements.json": SOURCE_URL}
for _mode in MODES:
    SOURCES[f"tasks_{_mode}.json"] = f"{QUEST_BASE}/{_mode}/tasks"
    SOURCES[f"item_hideout_requirements_{_mode}.json"] = f"https://json.tarkov.dev/{_mode}/hideout"

MAX_RESOURCE_BYTES = 8 * 1024 * 1024
MIN_QUESTS = 400
APP_CATALOG_FORMAT = 1
MAX_CATALOG_RECORDS = 10_000


@dataclass(frozen=True)
class PmcCatalogBundle:
    snapshot: str
    files: dict[str, bytes]
    manifest: bytes
    revision: int | None = None
    origin: str = ""


def read_resource(path, max_bytes=MAX_RESOURCE_BYTES):
    with path.open("rb") as source:
        raw = source.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError(f"Catalog resource too large: {path.name}")
    return raw


def quest_records(raw, *, minimum=1):
    tasks = json.loads(raw.decode("utf-8"))
    if not isinstance(tasks, list) or len(tasks) < minimum:
        raise ValueError("Quest catalog is incomplete.")
    ids = set()
    for row in tasks:
        if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]
                or row["id"] in ids or not name_of(row.get("name")).strip()):
            raise ValueError("Quest catalog contains invalid or duplicate records.")
        ids.add(row["id"])
    return tasks


def validate_catalogs(files, *, check_references=False):
    if set(files) != set(SOURCES):
        raise ValueError("Required PvP, PvE, supplemental or Hideout catalogs are missing.")
    counts = {}
    supplement = parse_requirements(json.loads(files["pmc_requirements.json"].decode("utf-8")))
    counts["pmc_requirements.json"] = len(supplement)
    if len(supplement) > MAX_CATALOG_RECORDS:
        raise ValueError("Too many supplemental quest records.")
    for mode in MODES:
        name = f"tasks_{mode}.json"
        tasks = quest_records(files[name], minimum=MIN_QUESTS)
        if len(tasks) > MAX_CATALOG_RECORDS:
            raise ValueError(f"Too many quests in {mode}.")
        counts[name] = len(tasks)
        resolved = resolve_variant_requirements(tasks, supplement)
        if check_references:
            ids = {task["id"] for task in tasks}
            for task in tasks:
                requirements = task.get("taskRequirements", [])
                if not isinstance(requirements, list) or any(
                    not isinstance(edge, dict) or get_quest_id(edge.get("task")) not in ids
                    for edge in requirements
                ):
                    raise ValueError(f"Invalid quest prerequisite for {task['id']} in {mode}.")
                required, alternatives, warnings = read_prerequisite_groups(task, resolved.get(task["id"], {}))
                if (warnings or any(edge.quest_id not in ids for edge in required)
                        or alternatives and not any(edge.quest_id in ids for edge in alternatives)):
                    raise ValueError(f"Invalid essential prerequisite for {task['id']} in {mode}.")
        if sum(task["id"] in resolved for task in tasks) < 350:
            raise ValueError(f"Supplemental coverage is insufficient for {mode}.")
        name = f"item_hideout_requirements_{mode}.json"
        stations, metadata = _read(files[name], mode)
        if stations is None or len(stations) < 10 or metadata["version"] != CACHE_VERSION:
            raise ValueError(f"Hideout catalog is invalid, outdated or incomplete for {mode}.")
        counts[name] = len(stations)
    return counts


def _unique_fields(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f"Duplicate manifest field: {key}.")
        result[key] = value
    return result


def load_bundle(directory, *, installable=False):
    def read_file(name, limit=MAX_RESOURCE_BYTES):
        path = directory / name
        if installable:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode)
                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError(f"Snapshot component must be a regular file: {name}.")
        return read_resource(path, limit)

    raw_manifest = read_file("manifest.json", 32_768)
    manifest = json.loads(raw_manifest.decode("utf-8"), object_pairs_hook=_unique_fields)
    if (not isinstance(manifest, dict) or manifest.get("format") != FORMAT
            or type(manifest.get("version")) is not int or manifest["version"] != VERSION):
        raise ValueError("Unsupported PMC catalog bundle format or version.")
    snapshot, entries = manifest.get("snapshot"), manifest.get("files")
    if (not isinstance(snapshot, str) or not snapshot.strip() or len(snapshot) > 80
            or not isinstance(entries, dict) or set(entries) != set(SOURCES)):
        raise ValueError("Incomplete PMC catalog manifest.")
    revision, origin = manifest.get("revision"), manifest.get("origin", "")
    compatibility = manifest.get("app_catalog_format")
    if installable or any(key in manifest for key in ("revision", "origin", "app_catalog_format")):
        if type(compatibility) is not int or compatibility != APP_CATALOG_FORMAT:
            raise ValueError("Snapshot is incompatible with this application's catalog format.")
        if (type(revision) is not int or not 1 <= revision <= 2**53 - 1
                or not isinstance(origin, str) or not origin.strip() or len(origin) > 160):
            raise ValueError("Snapshot requires a positive revision and declared origin.")
    files = {}
    for name, metadata in entries.items():
        if not isinstance(metadata, dict) or metadata.get("source") != SOURCES[name]:
            raise ValueError(f"Invalid PMC catalog provenance: {name}")
        raw = read_file(name)
        if metadata.get("sha256") != sha256(raw).hexdigest():
            raise ValueError(f"PMC catalog checksum mismatch: {name}")
        files[name] = raw
    for name, count in validate_catalogs(files, check_references=installable).items():
        if entries[name].get("records") != count:
            raise ValueError(f"PMC catalog record count mismatch: {name}")
    return PmcCatalogBundle(snapshot, files, raw_manifest, revision, origin)

@dataclass(frozen=True)
class InstalledCatalog:
    bundle: PmcCatalogBundle | None = None
    integrity: str = "No local snapshot installed."


class PmcCatalogStore:
    """A local transaction over complete, immutable snapshots."""

    def __init__(self, root):
        self.root = Path(root)
        self.snapshots = self.root / "snapshots"
        self.pointer = self.root / "active.json"

    def _read_pointer(self):
        try:
            state = json.loads(read_resource(self.pointer, 4096), object_pairs_hook=_unique_fields)
        except FileNotFoundError:
            return None
        if (not isinstance(state, dict) or type(state.get("revision")) is not int
                or not 1 <= state["revision"] <= 2**53 - 1):
            raise ValueError("Invalid local catalog activation record.")
        for key in ("active", "previous"):
            value = state.get(key)
            if key == "previous" and value is None:
                continue
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError("Invalid local catalog activation record.")
        return state

    def _read_snapshot(self, key):
        bundle = load_bundle(self.snapshots / key, installable=True)
        if sha256(bundle.manifest).hexdigest() != key:
            raise ValueError("Installed catalog manifest identity changed.")
        return bundle

    def _recover(self, state):
        if state is None:
            return None, InstalledCatalog()
        for key in ("active", "previous"):
            identifier = state.get(key)
            if identifier is None:
                continue
            try:
                bundle = self._read_snapshot(identifier)
                if key == "active" and bundle.revision != state["revision"]:
                    raise ValueError("Active catalog revision mismatch.")
                if key == "previous" and bundle.revision >= state["revision"]:
                    raise ValueError("Recovery catalog revision mismatch.")
            except (OSError, ValueError, RecursionError):
                continue
            message = ("Verified (SHA-256)." if key == "active"
                       else "Active snapshot failed verification. Using the previous verified snapshot.")
            return identifier, InstalledCatalog(bundle, message)
        return None, InstalledCatalog(integrity="Installed snapshots failed verification.")

    def load(self):
        try:
            return self._recover(self._read_pointer())[1]
        except (OSError, ValueError, RecursionError):
            return InstalledCatalog(integrity="The catalog activation record could not be verified.")

    @staticmethod
    def _durable_write(stream, data):
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())

    def _activate(self, state):
        with NamedTemporaryFile(dir=self.root, prefix=".activate-", delete=False) as stream:
            path = Path(stream.name)
            try:
                self._durable_write(stream, json.dumps(state).encode("utf-8"))
                stream.close()
                path.replace(self.pointer)
            finally:
                path.unlink(missing_ok=True)

    def install(self, source):
        """Accept only an explicitly selected local bundle. No network trust is implied."""
        candidate = load_bundle(Path(source), installable=True)
        key = sha256(candidate.manifest).hexdigest()
        self.root.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.root / "install.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            raise OSError("Could not lock the local catalog store. Try again after the other operation finishes.")
        try:
            state = self._read_pointer()
            current_key, current = self._recover(state)
            if state is not None and candidate.revision <= state["revision"]:
                if candidate.revision == state["revision"] and key == current_key:
                    return current
                raise ValueError("Choose a newer snapshot revision. Downgrades and revision reuse are disabled.")

            self.snapshots.mkdir(exist_ok=True)
            target = self.snapshots / key
            if target.exists():
                # A prior attempt can have committed the directory without activating it.
                self._read_snapshot(key)
            else:
                with TemporaryDirectory(dir=self.root, prefix=".staging-") as directory:
                    staged = Path(directory) / "snapshot"
                    staged.mkdir()
                    for name, data in (candidate.files | {"manifest.json": candidate.manifest}).items():
                        with (staged / name).open("xb") as stream:
                            self._durable_write(stream, data)
                    load_bundle(staged, installable=True)
                    staged.rename(target)
            self._activate({"active": key, "previous": current_key, "revision": candidate.revision})
            return InstalledCatalog(candidate, "Verified (SHA-256).")
        finally:
            lock.unlock()
