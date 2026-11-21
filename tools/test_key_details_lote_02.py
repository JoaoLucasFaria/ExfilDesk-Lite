"""Offline checks for the second Key Details guide batch.

Run from project root: python -m tools.test_key_details_lote_02
"""

import json
from pathlib import Path

from app.services.item_key_guides import (
    GUIDES_DIRECTORY,
    get_key_guide,
    is_key_item,
    slug_for_name,
)
from app.ui.key_details_html import key_details_html


NAMES = (
    "Unknown key",
    "Dorm room 114 key",
    "Dorm room 206 key",
    "Dorm room 303 key",
    "Portable bunkhouse key",
    "Portable cabin key",
    "Factory emergency exit key",
    "Dorm guard desk key",
    "RB-ST key",
    "Health Resort east wing room 226 key",
)

for name in NAMES:
    item = {"name": name, "category": {"name": "Keys"}, "types": ["keys"]}
    assert is_key_item(item), name
    path = Path(GUIDES_DIRECTORY) / f"{slug_for_name(name)}.json"
    assert path.is_file(), f"Missing guide: {path}"
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["item_name"] == name
    assert content["map"] and content["unlocks"] and content["lock_location"]
    assert content["behind_lock"] and content["loot_sources"]
    assert content["source"].startswith("https://escapefromtarkov.fandom.com/wiki/")

    guide = get_key_guide(item)
    assert guide is not None, name
    html = "".join(key_details_html(item))
    assert "Key Details" in html
    assert "Where to find" in html
    assert "Key guide source (EFT Wiki)" in html
    assert "No reviewed key guide" not in html
    print(f"PASS: {name}")

# Check that the four existing guides are still available after installing this batch.
for name in (
    "Machinery key",
    "Tarcone Director's office key",
    "RB-RH key",
    "Health Resort west wing room 218 key",
):
    assert get_key_guide({"name": name, "category": {"name": "Keys"}}), name

assert get_key_guide({"name": "Unknown item not in catalog", "category": {"name": "Keys"}}) is None
print("PASS: four previous guides preserved; missing entries remain unclaimed")
print("All Key Details batch 2 tests passed!")
