
"""Inspect quest requirements stored in the local cache."""

from pathlib import Path
from app.services.cache_manager import CacheManager

ROOT = Path(__file__).resolve().parents[1]

cache = CacheManager(ROOT / "cache")
tasks = cache.load_tasks("regular") or []

QUESTS = {
    "Capturing Outposts",
    "The Punisher - Part 1",
    "The Huntsman Path - Big Game",
    "Debut",
    "Shooting Cans",
}

FIELDS = (
    "id",
    "minPlayerLevel",
    "factionName",
    "taskRequirements",
    "traderRequirements",
    "otherRequirements",
    "availableDelaySecondsMin",
    "requiredPrestige",
    "lightkeeperRequired",
)

print("=== MY PMC / REQUIREMENTS INSPECTION ===")
print(f"Cached quests: {len(tasks)}")

found = set()

for task in tasks:
    name = task.get("name")

    if name not in QUESTS:
        continue

    found.add(name)

    print(f"\n--- {name} ---")

    for field in FIELDS:
        if field in task:
            print(f"{field}: {task[field]!r}")
        else:
            print(f"{field}: MISSING")

for name in sorted(QUESTS - found):
    print(f"\nNot found: {name}")
