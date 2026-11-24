"""Verified read-only catalog bundle for My PMC, independent of saves and caches."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from app.models.pmc_special_rules import resolve_variant_requirements
from app.models.quest import name_of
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


@dataclass(frozen=True)
class PmcCatalogBundle:
    snapshot: str
    files: dict[str, bytes]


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


def validate_catalogs(files):
    if set(files) != set(SOURCES):
        raise ValueError("Required PvP, PvE, supplemental or Hideout catalogs are missing.")
    counts = {}
    supplement = parse_requirements(json.loads(files["pmc_requirements.json"].decode("utf-8")))
    counts["pmc_requirements.json"] = len(supplement)
    for mode in MODES:
        name = f"tasks_{mode}.json"
        tasks = quest_records(files[name], minimum=MIN_QUESTS)
        counts[name] = len(tasks)
        resolved = resolve_variant_requirements(tasks, supplement)
        if sum(task["id"] in resolved for task in tasks) < 350:
            raise ValueError(f"Supplemental coverage is insufficient for {mode}.")
        name = f"item_hideout_requirements_{mode}.json"
        stations, metadata = _read(files[name], mode)
        if stations is None or len(stations) < 10 or metadata["version"] != CACHE_VERSION:
            raise ValueError(f"Hideout catalog is invalid, outdated or incomplete for {mode}.")
        counts[name] = len(stations)
    return counts


def load_bundle(directory):
    manifest = json.loads(read_resource(directory / "manifest.json", 32_768).decode("utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("format") != FORMAT
            or type(manifest.get("version")) is not int or manifest["version"] != VERSION):
        raise ValueError("Unsupported PMC catalog bundle format or version.")
    snapshot, entries = manifest.get("snapshot"), manifest.get("files")
    if (not isinstance(snapshot, str) or not snapshot.strip() or len(snapshot) > 80
            or not isinstance(entries, dict) or set(entries) != set(SOURCES)):
        raise ValueError("Incomplete PMC catalog manifest.")
    files = {}
    for name, metadata in entries.items():
        if not isinstance(metadata, dict) or metadata.get("source") != SOURCES[name]:
            raise ValueError(f"Invalid PMC catalog provenance: {name}")
        raw = read_resource(directory / name)
        if metadata.get("sha256") != sha256(raw).hexdigest():
            raise ValueError(f"PMC catalog checksum mismatch: {name}")
        files[name] = raw
    for name, count in validate_catalogs(files).items():
        if entries[name].get("records") != count:
            raise ValueError(f"PMC catalog record count mismatch: {name}")
    return PmcCatalogBundle(snapshot, files)
