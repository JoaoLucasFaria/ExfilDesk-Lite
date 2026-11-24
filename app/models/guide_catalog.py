"""Read local quest guide references. Image requests are handled separately."""

import json
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit


GUIDES_DIR = Path(__file__).resolve().parents[2] / "guides"
GUIDES_ENV = "EXFILDESK_GUIDES_DIR"
MAX_GUIDE_BYTES = 1024 * 1024


@dataclass(frozen=True)
class QuestGuide:
    images: tuple[dict, ...] = ()
    message: str = ""


@lru_cache(maxsize=512)
def _read_guide(path: Path, quest_id: str, fingerprint: tuple) -> QuestGuide:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_GUIDE_BYTES + 1)
        if len(raw) > MAX_GUIDE_BYTES:
            raise ValueError("Guide exceeds the size limit.")
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict) or data.get("quest_id") != quest_id:
            raise ValueError("Quest ID does not match the filename.")
        images = data.get("images")
        if not isinstance(images, list):
            raise ValueError("The images field must be a list.")
        for image in images:
            if not isinstance(image, dict) or any(
                not isinstance(image.get(field), str) or not image[field].strip()
                for field in ("title", "description", "url", "source")
            ):
                raise ValueError("Invalid image entry.")
            source = urlsplit(image["source"])
            if source.scheme not in ("https", "http") or not source.hostname:
                raise ValueError("Invalid image credit link.")
        if images:
            return QuestGuide(tuple(images))
        return QuestGuide(message="This guide has no image references yet.")
    except (OSError, ValueError, RecursionError):
        return QuestGuide(message="The quest guide file could not be read or is invalid.")


def lookup_quest_guide(task: dict) -> QuestGuide:
    quest_id = str(task.get("id") or "")
    if not re.fullmatch(r"[0-9a-f]{24}", quest_id):
        return QuestGuide(message="No visual guide is registered for this quest.")
    configured = os.environ.get(GUIDES_ENV)
    directory = Path(configured) if configured else GUIDES_DIR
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


def get_quest_guide(task: dict) -> list[dict]:
    """Return the images for consumers that only need the reference list."""
    return list(lookup_quest_guide(task).images)
