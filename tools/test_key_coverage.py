"""Offline tests: python -m tools.test_key_coverage"""
import json
import tempfile
from pathlib import Path

from app.services.item_key_guides import slug_for_name
from tools.key_coverage import (
    CoverageError, build_report, classify_key, compact_item,
    download_catalog, load_snapshot, quest_key_usage, save_snapshot,
)


def item(name, iid, types=None, category="Mechanical Key"):
    return {
        "id": iid, "name": name, "shortName": name[:5],
        "types": types if types is not None else ["keys"],
        "category": {"id": "", "name": category},
        "wikiLink": "https://escapefromtarkov.fandom.com/wiki/" + name.replace(" ", "_"),
    }


KEY_A = "a" * 24
KEY_B = "b" * 24
KEY_C = "c" * 24
OTHER = "d" * 24
items = [
    item("Machinery key", KEY_A),
    item("West wing room 218 key", KEY_B),
    item("Example lab keycard", KEY_C, types=[], category="Keycards"),
    item("Gas analyzer", OTHER, types=["barter"], category="Electronics"),
]
assert compact_item(items[0])["id"] == KEY_A
assert classify_key(compact_item(items[0])) == "confirmed"
assert classify_key(compact_item(items[2])) == "confirmed"
assert classify_key(compact_item(items[3])) is None
assert classify_key(compact_item(item("Odd access card", "e" * 24, [], "Electronics"))) == "review_candidate"
print("PASS: robust key classification; non-keys excluded")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    guides = root / "data" / "key_guides"
    guides.mkdir(parents=True)
    guide = {
        "item_name": "Machinery key", "map": "Customs", "unlocks": "Tanker truck",
        "lock_location": "Customs tanker", "behind_lock": ["Quest cabin"],
        "loot_sources": [], "fixed_spawns": [], "notes": [],
        "source": "https://escapefromtarkov.fandom.com/wiki/Machinery_key",
    }
    (guides / f"{slug_for_name('Machinery key')}.json").write_text(json.dumps(guide), encoding="utf-8")
    (guides / "obsolete-key.json").write_text(json.dumps({**guide, "item_name": "Obsolete key"}), encoding="utf-8")
    (guides / "west-wing-room-218-key.json").write_text("broken json", encoding="utf-8")
    (root / "cache").mkdir()
    tasks = [{"id": "task1", "name": "Test Quest", "objectives": [
        {"id": "1", "requiredKeys": [[KEY_A, KEY_B]]},
        {"id": "2", "requiredKeys": [[KEY_A]]},
    ]}]
    (root / "cache" / "tasks_regular.json").write_text(json.dumps(tasks), encoding="utf-8")
    usage = quest_key_usage(root)
    assert usage[KEY_A]["regular"] == {"Test Quest"}
    assert usage[KEY_B]["regular"] == {"Test Quest"}
    report, orphans, totals = build_report(items, guides, usage)
    assert totals["api_key_candidates"] == 3
    assert totals["covered"] == 1
    assert totals["invalid_or_mismatched"] == 1
    assert totals["missing"] == 1
    assert totals["unmatched_guide_files"] == 1
    assert len([row for row in report if row["priority_group"] == "QUEST LINKED"]) == 2
    assert orphans[0]["file"] == "obsolete-key.json"
    print("PASS: guide coverage, missing/invalid distinction, unmatched files, PvP quest link")

    cache_file = root / "cache" / "snapshot.json"
    save_snapshot([compact_item(r) for r in items], keys_only=False, target=cache_file)
    doc = load_snapshot(cache_file)
    assert doc["source"] == "all_items" and len(doc["items"]) == 4
    print("PASS: compact, readable disk snapshot")


def loader(offset, kind):
    assert kind is None
    if offset == 0:
        return items
    raise AssertionError("Unexpected extra API page")
assert len(download_catalog(page_loader=loader)) == 4
print("PASS: paginated API reading with mock response")
print("All Key Coverage tests passed!")
