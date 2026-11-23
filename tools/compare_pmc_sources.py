
"""Compare cached quest requirements against live API data."""

import json
from pathlib import Path
from urllib.request import Request, urlopen

from app.models.quest import extract_tasks
from app.services.cache_manager import CacheManager


ROOT = Path(__file__).resolve().parents[1]

SOURCES = {
    "Official": "https://json.tarkov.dev/regular/tasks",
    "Mirror": (
        "https://api.tarkov-stammtisch.de/"
        "api/v2/regular/tasks"
    ),
}

QUESTS = {
    "60e71b9bbd90872cb85440f3": "Capturing Outposts",
    "5936d90786f7742b1420ba5b": "Debut",
    "64e7b971f9d6fa49d6769b44": "Big Game",
    "59c512ad86f7741f0d09de9b": "The Punisher - Part 1",
}

FIELDS = (
    "minPlayerLevel",
    "taskRequirements",
    "traderRequirements",
    "otherRequirements",
    "factionName",
)


def inspect(label, tasks):
    by_id = {
        str(task["id"]): task
        for task in tasks
        if isinstance(task, dict) and task.get("id")
    }

    print(f"\n=== {label}: {len(tasks)} quests ===")

    for quest_id, name in QUESTS.items():
        print(f"\n{name}")

        task = by_id.get(quest_id)

        if task is None:
            print("  NOT FOUND")
            continue

        for field in FIELDS:
            value = task.get(field, "<MISSING>")
            print(f"  {field}: {value!r}")


cache = CacheManager(ROOT / "cache")
inspect("LOCAL CACHE", cache.load_tasks("regular") or [])

for label, url in SOURCES.items():
    try:
        request = Request(
            url,
            headers={"User-Agent": "TarkovWikiLite/0.3"}
        )

        with urlopen(request, timeout=25) as response:
            payload = json.load(response)

        tasks = extract_tasks(payload)
        inspect(label, tasks)

    except Exception as error:
        print(f"\n{label}: ERROR - {error}")
