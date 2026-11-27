"""Read-only map assets shared by the app and the Windows packager."""

from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlsplit

RESOURCE_DEST = "app/resources/builtin_maps"
RESOURCE_DIR = Path(__file__).resolve().parents[1] / "resources" / "builtin_maps"


@dataclass(frozen=True)
class BuiltinMap:
    id: str
    location: str
    edition_id: str
    title: str
    path: Path
    author: str
    source_url: str
    license_name: str
    license_url: str
    license_file: Path
    default: bool


def _file(root, name, extensions):
    relative = PurePosixPath(name)
    if (relative.is_absolute() or ".." in relative.parts or "\\" in name or ":" in name
            or relative.suffix.lower() not in extensions):
        raise ValueError(f"Invalid bundled map resource path: {name}")
    path = root.joinpath(*relative.parts)
    if not path.resolve().is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"Missing or invalid bundled map resource: {name}")
    return path


def read_builtin_maps(root: Path) -> tuple[BuiltinMap, ...]:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("version") != 1 or not isinstance(manifest.get("maps"), list):
        raise ValueError("Invalid built-in maps manifest")
    entries = []
    ids = set()
    defaults = set()
    for row in manifest["maps"]:
        fields = ("id", "location", "edition_id", "title", "image", "author",
                  "source_url", "license_name", "license_url", "license_file")
        if not isinstance(row, dict) or any(
                not isinstance(row.get(key), str) or not row[key].strip() for key in fields):
            raise ValueError("Incomplete built-in map entry")
        key = row["id"]
        default = row.get("default", False)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", key) or key in ids or type(default) is not bool:
            raise ValueError(f"Invalid or duplicate built-in map ID: {key}")
        if default and row["location"] in defaults:
            raise ValueError(f"Multiple default maps for {row['location']}")
        for field in ("source_url", "license_url"):
            url = urlsplit(row[field])
            if url.scheme != "https" or not url.hostname:
                raise ValueError(f"Invalid {field} for {key}")
        image = _file(root, row["image"], {".png", ".jpg", ".jpeg", ".webp"})
        license_file = _file(root, row["license_file"], {".txt", ".md"})
        if not license_file.read_text(encoding="utf-8").strip():
            raise ValueError(f"Missing license text for {key}")
        ids.add(key)
        if default:
            defaults.add(row["location"])
        entries.append(BuiltinMap(key, row["location"], row["edition_id"], row["title"],
                                  image, row["author"], row["source_url"], row["license_name"],
                                  row["license_url"], license_file, default))
    return tuple(entries)
