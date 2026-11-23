
"""Cached supplemental requirements for My PMC."""

import json
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]

CACHE_FILE = ROOT / "cache" / "pmc_requirements.json"

SOURCE_URL = (
    "https://szepiz.github.io/tarkov-quest-data/"
    "api/quests/requirements.json"
)

MAX_BYTES = 2 * 1024 * 1024


def parse_requirements(data: object) -> dict[str, dict]:
    """Validate records and index them by quest ID."""

    if isinstance(data, dict):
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


def load_requirements() -> dict[str, dict]:
    """Load the most recently saved snapshot."""

    if not CACHE_FILE.exists():
        return {}

    data = json.loads(
        CACHE_FILE.read_text(encoding="utf-8")
    )

    return parse_requirements(data)


def update_requirements() -> int:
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

    indexed = parse_requirements(data)

    CACHE_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    temporary = CACHE_FILE.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )

    temporary.replace(CACHE_FILE)

    return len(indexed)


if __name__ == "__main__":
    count = update_requirements()
    print(f"Saved {count} supplemental quest records.")
    print(f"Cache: {CACHE_FILE}")

