"""Local, opt-in Key Details guides. No requests and no game integration.

Full-name slugs are retained for backward compatibility. Item ID files are
preferred where IDs are known, notably for distinct items sharing a name.
Draft guides are explicitly marked and must not be presented as verified facts.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

GUIDES_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "key_guides"
_SLUG = re.compile(r"[^a-z0-9]+")
_ITEM_ID = re.compile(r"^[0-9a-fA-F]{24}$")
_WIKI_PREFIX = "https://escapefromtarkov.fandom.com/wiki/"


def slug_for_name(name: str) -> str:
    if not isinstance(name, str):
        return ""
    return _SLUG.sub("-", name.lower()).strip("-")


def is_key_item(item: dict) -> bool:
    """Recognize the categories used by the item API for mechanical keys/cards."""
    if not isinstance(item, dict):
        return False
    category = item.get("category") or {}
    category_name = (
        str(category.get("name") or "").casefold()
        if isinstance(category, dict) else ""
    )
    tags = item.get("types") or []
    tags = {str(t).casefold() for t in tags} if isinstance(tags, list) else set()
    name = str(item.get("name") or "").casefold()
    return (
        bool(tags.intersection({"keys", "key", "keycard", "keycards"}))
        or category_name in {
            "keys", "keycards", "mechanical key", "mechanical keys",
            "electronic key", "electronic keys", "keycard", "access card",
            "access cards", "lab keycard", "lab keycards", "key card",
            "key cards",
        }
        or name.endswith((" key", " keycard", " access card", "access keycard"))
    )


def _valid_text(value: object, max_length: int = 250) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= max_length


def _validate(data: object, item_name: str) -> dict | None:
    if not isinstance(data, dict):
        return None
    if not _valid_text(data.get("item_name"), 160):
        return None
    if slug_for_name(data["item_name"]) != slug_for_name(item_name):
        return None
    iid = data.get("item_id")
    if iid is not None and (not isinstance(iid, str) or not _ITEM_ID.fullmatch(iid)):
        return None

    draft = data.get("review_status") == "draft_auto"
    if not draft and data.get("review_status") not in (None, "curated"):
        return None
    source = data.get("source")
    # Reviewed/curated records retain the original requirement: a wiki source.
    # Drafts may have no wiki link in the API, but must not invent one.
    if draft and source == "":
        pass
    elif not _valid_text(source, 1024) or not source.startswith(_WIKI_PREFIX):
        return None
    if not _valid_text(data.get("map"), 60):
        return None
    if not _valid_text(data.get("unlocks"), 400):
        return None
    if not _valid_text(data.get("lock_location"), 600):
        return None
    for field in ("behind_lock", "loot_sources", "fixed_spawns", "notes"):
        value = data.get(field)
        if not isinstance(value, list) or len(value) > 30:
            return None
        if not all(_valid_text(s, 350) for s in value):
            return None
    return data


@lru_cache(maxsize=320)
def _load_guide_by_slug(slug: str, directory: str) -> dict | None:
    if not slug or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        return None
    path = Path(directory) / f"{slug}.json"
    try:
        if path.stat().st_size > 20_000:
            return None
        contents = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(contents, dict):
        return None
    return contents if _validate(contents, contents.get("item_name", "")) else None


def get_key_guide(item: dict, directory: Path | None = None) -> dict | None:
    """Use the precise item ID first, then existing full-name guides.

    An ID-tagged guide will never attach to a *different* known item ID.
    """
    if not is_key_item(item):
        return None
    name = str(item.get("name") or "")
    name_slug = slug_for_name(name)
    if not name_slug:
        return None
    iid = str(item.get("id") or "").lower()
    valid_iid = bool(_ITEM_ID.fullmatch(iid))
    directory_key = str(directory or GUIDES_DIRECTORY)
    candidates = ([iid] if valid_iid else []) + [name_slug]
    for candidate in dict.fromkeys(candidates):
        guide = _load_guide_by_slug(candidate, directory_key)
        if not guide or not _validate(guide, name):
            continue
        declared_id = str(guide.get("item_id") or "").lower()
        if declared_id and (not valid_iid or declared_id != iid):
            # Do not attach ambiguous ID-bound guides to a name-only item.
            continue
        return guide
    return None
