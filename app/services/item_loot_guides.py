"""Curated, item-ID-specific raid container notes.

A map's container marker proves a container can be located there. It does
NOT prove which individual items it can hold. Consequently, only reviewed
item-specific sources are listed; there is deliberately no inferred mapping
based solely on item category or container placement.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

GUIDES_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "item_loot_guides"
_ITEM_ID = re.compile(r"^[0-9a-f]{24}$")
_SOURCE_HOSTS = {"escapefromtarkov.fandom.com"}
_MAX_GUIDE_BYTES = 24_000


def _safe_source(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 1200:
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in _SOURCE_HOSTS


def _valid_text(value: object, size: int = 180) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) <= size


def validate_guide(data: object, expected_id: str, item_name: str) -> dict | None:
    """Reject an incomplete or ID/name mismatched guide instead of mislabeling loot."""
    if not isinstance(data, dict) or data.get("review_status") != "curated":
        return None
    if data.get("item_id") != expected_id or not _ITEM_ID.fullmatch(expected_id):
        return None
    name = data.get("item_name")
    if not _valid_text(name) or name.casefold() != item_name.casefold():
        return None
    if not _safe_source(data.get("source")):
        return None
    containers = data.get("containers")
    if not isinstance(containers, list) or not (1 <= len(containers) <= 40):
        return None
    seen = set()
    for row in containers:
        if not isinstance(row, dict) or not _valid_text(row.get("name"), 100):
            return None
        title = row["name"].casefold()
        if title in seen:
            return None
        seen.add(title)
        alias = row.get("also_known_as")
        if alias is not None and not _valid_text(alias, 100):
            return None
    notes = data.get("map_notes", [])
    if not isinstance(notes, list) or len(notes) > 12:
        return None
    if not all(_valid_text(note, 220) for note in notes):
        return None
    return data


@lru_cache(maxsize=256)
def _load_by_id(item_id: str, directory: str) -> dict | None:
    if not _ITEM_ID.fullmatch(item_id):
        return None
    path = Path(directory) / f"{item_id}.json"
    try:
        if path.stat().st_size > _MAX_GUIDE_BYTES:
            return None
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def get_container_guide(item: dict, directory: Path | None = None) -> dict | None:
    """Only return a curated guide matching the item's *exact* game ID and name."""
    if not isinstance(item, dict):
        return None
    item_id = str(item.get("id") or "").lower()
    name = str(item.get("name") or "")
    if not _ITEM_ID.fullmatch(item_id) or not name:
        return None
    return validate_guide(_load_by_id(item_id, str(directory or GUIDES_DIRECTORY)), item_id, name)
