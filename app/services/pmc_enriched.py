
"""Cached supplemental requirements for My PMC."""

import json
from tempfile import NamedTemporaryFile
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]

CACHE_FILE = ROOT / "cache" / "pmc_requirements.json"

SOURCE_URL = (
    "https://szepiz.github.io/tarkov-quest-data/"
    "api/quests/requirements.json"
)

SOURCE_MIRROR_URL = "https://raw.githubusercontent.com/szepiz/tarkov-quest-data/main/api/quests/requirements.json"
MAX_BYTES = 2 * 1024 * 1024


def parse_requirements(data: object) -> dict[str, dict]:
    """Validate records and index them by quest ID."""

    if isinstance(data, dict):
        if "schemaVersion" in data and (
            type(data["schemaVersion"]) is not int or data["schemaVersion"] != 2
        ):
            raise ValueError("Unsupported supplemental catalog schema.")
        data = data.get("quests", data.get("data", data))

    if isinstance(data, dict):
        data = list(data.values())

    if not isinstance(data, list):
        raise ValueError("Unexpected requirements format.")

    result = {}

    for row in data:
        if not isinstance(row, dict):
            continue

        quest_id = row.get("id")

        if isinstance(quest_id, str) and quest_id:
            result[quest_id] = row

    if len(result) < 400:
        raise ValueError(
            "Too few valid supplemental quest records."
        )

    return result


def load_requirements(cache_file=None) -> dict[str, dict]:
    """Load the most recently saved snapshot."""

    path = CACHE_FILE if cache_file is None else cache_file
    if not path.exists():
        return {}

    with path.open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Supplemental catalog exceeds the size limit.")
    data = json.loads(raw.decode("utf-8"))

    return parse_requirements(data)


def update_requirements(cache_file=CACHE_FILE) -> int:
    """Download and atomically save a validated snapshot."""

    request = Request(
        SOURCE_URL,
        headers={"User-Agent": "TarkovWikiLite/0.3"},
    )

    with urlopen(request, timeout=25) as response:
        raw = response.read(MAX_BYTES + 1)

    if len(raw) > MAX_BYTES:
        raise ValueError("Requirements download is too large.")

    data = json.loads(raw.decode("utf-8"))

    return save_requirements(data, cache_file)


def save_requirements(data, cache_file):
    indexed = parse_requirements(data)
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_BYTES:
        raise ValueError("Requirements download is too large.")
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=cache_file.parent, suffix=".tmp", delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(raw)
            output.close()
            temporary.replace(cache_file)
        finally:
            output.close()
            temporary.unlink(missing_ok=True)
    return len(indexed)


if __name__ == "__main__":
    from app.services.profile_storage import user_data_root

    cache_file = user_data_root() / "cache" / "pmc_requirements.json"
    count = update_requirements(cache_file)
    print(f"Saved {count} supplemental quest records.")
    print(f"Cache: {cache_file}")

