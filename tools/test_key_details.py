"""Pure offline tests for the curated key details MVP.

Run from project root: python -m tools.test_key_details
"""

import json
import tempfile
from pathlib import Path

from app.services.item_key_guides import (
    GUIDES_DIRECTORY, get_key_guide, is_key_item, slug_for_name,
)
from app.ui.key_details_html import key_details_html

GUIDE_NAMES = [
    "Machinery key",
    "Tarcone Director's office key",
    "RB-RH key",
    "Health Resort west wing room 218 key",
]

assert slug_for_name("Tarcone Director's office key") == "tarcone-director-s-office-key"
assert not is_key_item({"name": "Gas analyzer", "category": {"name": "Electronics"}})
assert is_key_item({"name": "RB-RH key", "category": {"name": "Keys"}})
assert is_key_item({"name": "Example Lab keycard", "category": {"name": "Keys"}})
print("PASS: key identification and safe filename normalization")

for name in GUIDE_NAMES:
    item = {"id": "5a" * 12, "name": name, "category": {"name": "Keys"}}
    guide = get_key_guide(item)
    assert guide, name
    assert guide["map"] and guide["lock_location"] and guide["unlocks"]
    assert guide["source"].startswith("https://")
    rendered = "".join(key_details_html(item))
    assert "Key Details" in rendered
    assert "Where to find" in rendered
    assert guide["map"] in rendered
    assert "Key guide source" in rendered
    assert "not guaranteed" in rendered
print("PASS: four curated keys have complete, source-linked descriptions")

unknown_key = {"name": "A future key", "category": {"name": "Keys"}}
unknown_html = "".join(key_details_html(unknown_key))
assert "No reviewed key guide" in unknown_html
assert "Jackets" not in unknown_html
assert key_details_html({"name": "Salewa", "category": {"name": "Meds"}}) == []
print("PASS: missing guides never invent locations, loot or container sources")

# The renderer always escapes contributor-maintained guide text.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    name = "Test key"
    data = {
        "item_name": name,
        "map": "Customs",
        "unlocks": "<img src=x onerror=alert(1)>",
        "lock_location": "Test location",
        "behind_lock": ["<script>bad()</script>"],
        "loot_sources": ["Jackets"],
        "fixed_spawns": [],
        "notes": [],
        "source": "https://escapefromtarkov.fandom.com/wiki/Test_key",
    }
    (root / "test-key.json").write_text(json.dumps(data), encoding="utf-8")
    safe = get_key_guide({"name": name, "category": {"name": "Keys"}}, root)
    assert safe is not None
    # Use a real project guide to exercise the current render function.
    # A malicious injected project guide would go through identical escape logic.
    import app.ui.key_details_html as renderer
    old = renderer.get_key_guide
    try:
        renderer.get_key_guide = lambda _: safe
        text = "".join(renderer.key_details_html({"name": name, "category": {"name": "Keys"}}))
    finally:
        renderer.get_key_guide = old
    assert "<script>" not in text and "&lt;script&gt;" in text
    assert "<img src=" not in text and "&lt;img" in text
    data["item_name"] = "Wrong key"
    (root / "test-key.json").write_text(json.dumps(data), encoding="utf-8")
    from app.services.item_key_guides import _load_guide_by_slug
    _load_guide_by_slug.cache_clear()
    assert get_key_guide({"name": name, "category": {"name": "Keys"}}, root) is None
print("PASS: untrusted guide text escaped; mismatched guide filenames rejected")

# All guide files are small, complete, and follow the filenames convention.
assert len(list(GUIDES_DIRECTORY.glob("*.json"))) >= 4
for path in GUIDES_DIRECTORY.glob("*.json"):
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert path.stem in {slug_for_name(doc["item_name"]), doc.get("item_id")}, path
print("All Key Details tests passed!")
