"""Local, opt-in Key Details guides. No requests and no game integration.

Full-name slugs are retained for backward compatibility. Item ID files are
preferred where IDs are known, notably for distinct items sharing a name.
Draft guides are explicitly marked and must not be presented as verified facts.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

GUIDES_DIRECTORY = Path(__file__).resolve().parents[2] / "data" / "key_guides"
KEY_BASELINE = GUIDES_DIRECTORY.parent / "key_wiki_baseline.json"
KEY_FIELDS = {
    "loot_sources": "Where to Find", "fixed_spawns": "Fixed Spawns",
    "wiki_lock_location": "Lock Location", "behind_lock": "Behind the Lock",
    "related_quests": "Related Quests", "notes": "Notes",
}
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


def is_provisional_key_guide(guide: dict) -> bool:
    return guide.get("review_status") in ("draft_auto", "provisional", "unverified")


def is_visual_reference_url(value: object) -> bool:
    if not _valid_text(value, 2048) or any(char.isspace() for char in value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme == "https" and bool(url.hostname) and url.username is None
    except ValueError:
        return False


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

    review = data.get("review_status")
    if review not in (None, "curated", "draft_auto", "provisional", "unverified", "wiki_baseline"):
        return None
    source = data.get("source", "")
    provisional = is_provisional_key_guide(data)
    if not (provisional and source == ""):
        if not _valid_text(source, 1024) or not source.startswith(_WIKI_PREFIX):
            return None

    for field, limit in (
        ("map", 60), ("unlocks", 400), ("lock_location", 600), ("where_to_use", 600),
    ):
        if field in data and not _valid_text(data[field], limit):
            return None

    for field in (
        *KEY_FIELDS,
        "relevance", "related_quests", "editorial_notes",
    ):
        value = data.get(field, [])
        if not isinstance(value, list) or len(value) > 30:
            return None
        if not all(_valid_text(entry, 350) for entry in value):
            return None

    references = data.get("visual_references", [])
    if not isinstance(references, list) or len(references) > 30:
        return None
    if not all(isinstance(ref, dict) and _valid_text(ref.get("title"), 160)
               and is_visual_reference_url(ref.get("url")) for ref in references):
        return None
    images = data.get("images", [])
    if not isinstance(images, list) or len(images) > 30:
        return None
    for image in images:
        if not isinstance(image, dict):
            return None
        url, source = image.get("url"), image.get("source")
        if not (is_visual_reference_url(url) and is_visual_reference_url(source)):
            return None
        if urlsplit(url).hostname != "static.wikia.nocookie.net" or not source.startswith(_WIKI_PREFIX + "File:"):
            return None
    return data


@lru_cache(maxsize=4)
def _read_baseline(path, modified, size):
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


class KeyDetailsCatalog:
    """Resolve the local Wiki baseline over legacy key guides."""

    def __init__(self, baseline=KEY_BASELINE, *, profile=None):
        self.baseline = baseline
        self.profile = profile

    def lookup(self, item):
        guide = self._original(item)
        if guide is None or self.profile is None:
            return guide
        changes = self._saved_changes(self._correction_path(guide))
        if changes:
            merged = {**guide, **changes, "personal_fields": tuple(sorted(changes))}
            if _validate(merged, guide["item_name"]):
                return merged
        return guide

    def _original(self, item):
        original = get_key_guide(item)
        if not original:
            return original
        item_id = str(original.get("item_id") or slug_for_name(original["item_name"])).lower()
        guide = original
        try:
            stat = self.baseline.stat()
            edition = _read_baseline(self.baseline, stat.st_mtime_ns, stat.st_size)
        except OSError:
            edition = {}
        row = edition.get(item_id)
        if isinstance(row, dict):
            base = dict(original)
            if is_provisional_key_guide(original):
                base.pop("notes", None)
                if row.get("wiki_lock_location"):
                    for field in ("map", "lock_location", "where_to_use", "unlocks"):
                        base.pop(field, None)
            allowed = (*KEY_FIELDS, "images", "source", "wiki_revision", "wiki_timestamp", "wiki_rights")
            merged = {**base, **{field: row[field] for field in allowed if field in row},
                      "review_status": "wiki_baseline"}
            if _validate(merged, original["item_name"]):
                guide = merged
        return guide


    def _correction_path(self, guide):
        key = guide.get("item_id") or slug_for_name(guide["item_name"])
        return self.profile / "key-details" / f"{key}.json"

    @staticmethod
    def _saved_changes(path):
        try:
            data = json.loads(path.read_bytes())
        except (OSError, ValueError):
            return {}
        return {field: data[field] for field in KEY_FIELDS if field in data} if isinstance(data, dict) else {}

    @contextmanager
    def _edit_path(self, item, expected):
        from PySide6.QtCore import QLockFile

        guide = self._original(item)
        if guide is None or self.profile is None:
            raise ValueError("This key guide cannot be edited.")
        path = self._correction_path(guide)
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(path.with_suffix(".lock")))
        if not lock.tryLock(0):
            raise ValueError("This key guide is being edited in another window.")
        try:
            if self.lookup(item) != expected:
                raise ValueError("The key guide changed. Reopen the editor and try again.")
            yield path
        finally:
            lock.unlock()

    def apply(self, item, expected, changes):
        from app.models.wiki_baseline import atomic_json

        if set(changes) - KEY_FIELDS.keys():
            raise ValueError("Invalid key guide changes.")
        with self._edit_path(item, expected) as path:
            if not _validate({**expected, **changes}, expected["item_name"]):
                raise ValueError("Use up to 30 lines of 350 characters per field.")
            atomic_json(path, {**self._saved_changes(path), **changes})

    def restore(self, item, expected):
        from app.models.wiki_baseline import atomic_json

        with self._edit_path(item, expected) as path:
            if expected.get("personal_fields"):
                atomic_json(path, {})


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
