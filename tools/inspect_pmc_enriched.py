
"""Inspect enriched Tarkov quest requirements without modifying data."""

import json
from urllib.request import Request, urlopen

URL = (
    "https://szepiz.github.io/tarkov-quest-data/"
    "api/quests/requirements.json"
)

QUESTS = {
    "60e71b9bbd90872cb85440f3": "Capturing Outposts",
    "5936d90786f7742b1420ba5b": "Debut",
    "64e7b971f9d6fa49d6769b44": "Big Game",
    "59c512ad86f7741f0d09de9b": "The Punisher - Part 1",
}

FIELDS = (
    "minPlayerLevel",
    "requires",
    "traderRequirements",
    "loyalty",
    "requiresAnyOf",
    "failedBy",
)

request = Request(
    URL,
    headers={"User-Agent": "TarkovWikiLite/0.3"},
)

try:
    with urlopen(request, timeout=25) as response:
        data = json.load(response)

    if isinstance(data, dict):
        data = data.get("quests", data.get("data", []))

    if isinstance(data, dict):
        data = list(data.values())

    if not isinstance(data, list):
        raise ValueError("Unexpected enriched data format.")

    by_id = {
        str(row["id"]): row
        for row in data
        if isinstance(row, dict) and row.get("id")
    }

    print("=== ENRICHED QUEST REQUIREMENTS ===")
    print(f"Records: {len(by_id)}")

    for quest_id, name in QUESTS.items():
        print(f"\n--- {name} ---")

        row = by_id.get(quest_id)

        if row is None:
            print("No supplemental record.")
            continue

        for field in FIELDS:
            if field in row:
                value = json.dumps(
                    row[field], ensure_ascii=False
                )
                print(f"{field}: {value}")

except Exception as error:
    print(f"Could not inspect source: {error}")

