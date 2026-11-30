"""Read local quest guide references. Image requests are handled separately."""

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


GUIDES_DIR = Path(__file__).resolve().parents[2] / "guides"
GUIDES_ENV = "EXFILDESK_GUIDES_DIR"
MAX_GUIDE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class QuestGuide:
    images: tuple[dict, ...] = ()
    message: str = ""


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def image_order(image: dict) -> int | None:
    """Read a positive editorial position, treating absent or invalid ranks as unordered."""
    value = image.get("order")
    return value if type(value) is int and value > 0 else None


def is_generic_image_description(description: str) -> bool:
    text = description.strip().casefold()
    return text.rstrip(".") in {"image", "reference image", "visual reference", "quest image"} or text.startswith((
        "wiki map or location guide for ",
        "wiki map or overview showing locations relevant to ",
        "wiki map or instructional reference associated with ",
        "wiki location reference ",
        "wiki location reference:",
        "visual reference (",
    ))


def _parse_guide(raw, quest_id):
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    if not isinstance(data, dict) or data.get("quest_id") != quest_id:
        raise ValueError("Quest ID does not match the filename.")
    images = data.get("images")
    if not isinstance(images, list):
        raise ValueError("The images field must be a list.")
    for image in images:
        if not isinstance(image, dict) or any(
            not isinstance(image.get(field), str) or not image[field].strip()
            for field in ("url", "source")
        ):
            raise ValueError("Invalid image entry.")
        url = urlsplit(image["url"])
        if url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None:
            raise ValueError("Invalid image URL.")
        source = urlsplit(image["source"])
        if source.scheme not in ("https", "http") or not source.hostname:
            raise ValueError("Invalid image credit link.")
    if images:
        positions = [image_order(image) for image in images]
        if None not in positions and len(set(positions)) == len(images):
            images = sorted(images, key=image_order)
        return QuestGuide(tuple(images))
    return QuestGuide(message="This guide has no image references yet.")


@lru_cache(maxsize=512)
def _read_guide(path: Path, quest_id: str, fingerprint: tuple) -> QuestGuide:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_GUIDE_BYTES + 1)
        if len(raw) > MAX_GUIDE_BYTES:
            raise ValueError("Guide exceeds the size limit.")
        return _parse_guide(raw, quest_id)
    except (OSError, ValueError, RecursionError):
        return QuestGuide(message="The quest guide file could not be read or is invalid.")


def _lookup_in_directory(task: dict, directory: Path) -> QuestGuide:
    quest_id = str(task.get("id") or "")
    if not re.fullmatch(r"[0-9a-f]{24}", quest_id):
        return QuestGuide(message="No visual guide is registered for this quest.")
    path = directory / f"{quest_id}.json"
    try:
        if not directory.is_dir():
            return QuestGuide(message="Guide references are unavailable in this installation.")
        info = path.stat()
        if not path.is_file():
            return QuestGuide(message="The quest guide file is invalid.")
    except FileNotFoundError:
        return QuestGuide(message="No visual guide is registered for this quest.")
    except (OSError, ValueError):
        return QuestGuide(message="The quest guide file could not be read or is invalid.")
    result = _read_guide(path, quest_id, (info.st_mtime_ns, info.st_size, info.st_ino))
    return QuestGuide(tuple(dict(image) for image in result.images), result.message)


def lookup_quest_guide(task: dict) -> QuestGuide:
    """Default source lookup for standalone tools and widgets."""
    return GuideCatalog().lookup(task)


def get_quest_guide(task: dict) -> list[dict]:
    """Return the images for consumers that only need the reference list."""
    return list(lookup_quest_guide(task).images)

# Installed snapshots are independent of the image cache and installation directory.
_CATALOG_LIMIT = 16 * 1024 * 1024
_GUIDE_LIMIT = 4096
_MISSING = "No visual guide is registered for this quest."
_UNAVAILABLE = "Guide references are unavailable in this installation."


def _catalog_bytes(payload):
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()


def _read_regular(path, limit):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Expected an ordinary file.")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Guide catalog exceeds the size limit.")
    return raw


@dataclass(frozen=True)
class GuideImport:
    entries: dict
    rejected: int


class GuideCatalog:
    """Choose one reference source for all quest views."""

    def __init__(self, directory=None, *, external=None):
        self.directory = Path(directory) if directory is not None else None
        self.external = external
        self.personal = self._load("personal")
        self.versioned = self._load("versioned")
        from app.models.wiki_baseline import WikiBaseline
        self.wiki = WikiBaseline(self.directory, self._validate) if self.directory is not None else None

    def _load(self, name):
        if self.directory is None:
            return None
        try:
            document = json.loads(
                _read_regular(self.directory / f"{name}.json", _CATALOG_LIMIT),
                object_pairs_hook=_unique_keys,
            )
            checksum = document.pop("sha256")
            return self._validate(document, checksum)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            return None

    @staticmethod
    def _validate(payload, checksum):
        if (payload.get("format") != 1 or not isinstance(payload.get("version"), str)
                or not payload["version"].strip() or not isinstance(payload.get("origin"), str)
                or not payload["origin"].strip()):
            raise ValueError("Invalid guide catalog metadata.")
        raw = _catalog_bytes(payload)
        if len(raw) > _CATALOG_LIMIT or hashlib.sha256(raw).hexdigest() != checksum:
            raise ValueError("Guide catalog integrity check failed.")
        entries = payload.get("guides")
        if not isinstance(entries, dict) or not 0 < len(entries) <= _GUIDE_LIMIT:
            raise ValueError("Guide catalog must contain a valid set of quests.")
        guides = {}
        for quest_id, entry in entries.items():
            if not re.fullmatch(r"[0-9a-f]{24}", quest_id):
                raise ValueError("Invalid quest ID.")
            guide_bytes = _catalog_bytes(entry)
            if len(guide_bytes) > MAX_GUIDE_BYTES:
                raise ValueError("Individual guide exceeds the size limit.")
            guides[quest_id] = _parse_guide(guide_bytes, quest_id)
        return guides

    @staticmethod
    def scan(directory):
        """Validate a flat directory before asking to replace the current catalog."""
        folder = Path(directory)
        if not folder.is_absolute() or folder.resolve() != folder or not folder.is_dir():
            raise ValueError("Choose a local directory without linked path components.")
        grouped = {}
        count = 0
        for path in folder.iterdir():
            if path.suffix.lower() != ".json":
                continue
            grouped.setdefault(path.stem.lower(), []).append(path)
            count += 1
            if count > _GUIDE_LIMIT:
                raise ValueError("Too many guide files.")
        entries, rejected, total = {}, 0, 0
        for quest_id, paths in grouped.items():
            path = paths[0]
            if len(paths) != 1 or not re.fullmatch(r"[0-9a-f]{24}\.json", path.name):
                rejected += len(paths)
                continue
            try:
                raw = _read_regular(path, MAX_GUIDE_BYTES)
                guide = _parse_guide(raw, quest_id)
            except (OSError, ValueError, RecursionError):
                rejected += 1
                continue
            total += len(raw)
            if total > _CATALOG_LIMIT:
                raise ValueError("Guide catalog exceeds the size limit.")
            entries[quest_id] = {"quest_id": quest_id, "images": list(guide.images)}
        return GuideImport(entries, rejected)

    def _install(self, name, payload, checksum):
        if self.directory is None:
            raise ValueError("No local guide storage is configured.")
        guides = self._validate(payload, checksum)
        raw = _catalog_bytes(dict(payload, sha256=checksum))
        if len(raw) > _CATALOG_LIMIT:
            raise ValueError("Guide catalog exceeds the size limit.")
        self.directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.directory, delete=False, suffix=".tmp") as stream:
            candidate = Path(stream.name)
            try:
                stream.write(raw)
                stream.close()
                candidate.replace(self.directory / f"{name}.json")
            finally:
                candidate.unlink(missing_ok=True)
        return guides

    def import_personal(self, result):
        payload = {"format": 1, "version": "local-1", "origin": "user-supplied directory",
                   "guides": result.entries}
        self.personal = self._install("personal", payload, hashlib.sha256(_catalog_bytes(payload)).hexdigest())

    def install_versioned(self, payload, *, expected_sha256):
        """Install an already authorized snapshot using a trusted canonical payload digest."""
        self.versioned = self._install("versioned", payload, expected_sha256)

    def active_wiki(self):
        version = self.wiki.active() if self.wiki else None
        if version:
            try:
                return version, self.wiki.load(version)
            except (OSError, ValueError, KeyError, TypeError):
                pass
        return None, None

    def source(self):
        version, guides = self.active_wiki()
        return ("Wiki Baseline", guides) if version else self.original_source()

    def original_source(self):
        override = os.environ.get(GUIDES_ENV)
        if override:
            return "Development override", Path(override)
        if self.external:
            return "External folder", Path(self.external)
        if self.personal is not None:
            return "Imported catalog", self.personal
        if self.versioned is not None:
            return "Versioned catalog", self.versioned
        return ("Checkout guides" if GUIDES_DIR.is_dir() else "No catalog available"), GUIDES_DIR

    def lookup(self, task):
        if task.get("seasonalQuestline"):
            return QuestGuide(message="Image guide unavailable for this Seasonal quest.")
        quest = str(task.get("id") or "")
        version, guides = self.active_wiki()
        if version and quest in guides:
            return self.wiki.lookup(version, quest, guides[quest])
        _, source = self.original_source()
        if isinstance(source, Path):
            if not source.is_absolute():
                return QuestGuide(message=_UNAVAILABLE)
            return _lookup_in_directory(task, source)
        guide = source.get(quest, QuestGuide(message=_MISSING))
        return QuestGuide(tuple(dict(image) for image in guide.images), guide.message)
