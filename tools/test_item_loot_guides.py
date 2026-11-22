"""Run with: python -m tools.test_item_loot_guides"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.services.item_loot_guides import get_container_guide, validate_guide, _load_by_id

GAS_ANALYZER = "590a3efd86f77437d351a25b"
GAS_FILTER = "590c595c86f7747884343ad7"
DIR = Path(__file__).resolve().parents[1] / "data" / "item_loot_guides"


class ContainerGuideTests(unittest.TestCase):
    def test_gas_analyzer_has_known_container_types(self):
        guide = get_container_guide({"id": GAS_ANALYZER, "name": "Gas analyzer"})
        self.assertIsNotNone(guide)
        names = {row["name"] for row in guide["containers"]}
        self.assertIn("Sport bag", names)
        self.assertIn("Drawer", names)
        self.assertIn("Toolbox", names)
        self.assertIn("Jacket", names)
        self.assertEqual(9, len(names))

    def test_filter_has_known_containers(self):
        guide = get_container_guide({"id": GAS_FILTER, "name": "Gas mask air filter"})
        self.assertIsNotNone(guide)
        names = {row["name"] for row in guide["containers"]}
        self.assertIn("Sport bag", names)
        self.assertIn("Technical supply crate", names)
        self.assertEqual(7, len(names))

    def test_unknown_items_do_not_get_inferred_loot_tables(self):
        self.assertIsNone(get_container_guide({"id": "a" * 24, "name": "Other item"}))
        self.assertIsNone(get_container_guide({"id": "malformed", "name": "Gas analyzer"}))

    def test_wrong_id_never_attaches_guide(self):
        self.assertIsNone(get_container_guide({"id": GAS_ANALYZER, "name": "Gas mask air filter"}))
        self.assertIsNone(get_container_guide({"id": GAS_FILTER, "name": "Gas analyzer"}))

    def test_different_capitalization_allowed(self):
        self.assertIsNotNone(get_container_guide({"id": GAS_ANALYZER, "name": "GAS ANALYZER"}))

    def test_all_packaged_guides_validate(self):
        for path in sorted(DIR.glob("*.json")):
            guide = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsNotNone(validate_guide(guide, path.stem, guide["item_name"]))

    def test_invalid_status_and_url_rejected(self):
        guide = json.loads((DIR / f"{GAS_ANALYZER}.json").read_text(encoding="utf-8"))
        guide["review_status"] = "draft_auto"
        self.assertIsNone(validate_guide(guide, GAS_ANALYZER, "Gas analyzer"))
        guide["review_status"] = "curated"
        guide["source"] = "https://untrusted.example/"
        self.assertIsNone(validate_guide(guide, GAS_ANALYZER, "Gas analyzer"))

    def test_duplicate_containers_rejected(self):
        guide = json.loads((DIR / f"{GAS_ANALYZER}.json").read_text(encoding="utf-8"))
        guide["containers"].append({"name": "sport BAG"})
        self.assertIsNone(validate_guide(guide, GAS_ANALYZER, "Gas analyzer"))

    def test_wrong_folder_no_data_leak(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertIsNone(get_container_guide({"id": GAS_ANALYZER, "name": "Gas analyzer"}, Path(temp)))

    def test_invalid_json_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / f"{GAS_ANALYZER}.json").write_text("{invalid", encoding="utf-8")
            self.assertIsNone(get_container_guide({"id": GAS_ANALYZER, "name": "Gas analyzer"}, Path(temp)))

    def test_oversized_guide_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / f"{GAS_ANALYZER}.json").write_text("x" * 30000, encoding="utf-8")
            self.assertIsNone(get_container_guide({"id": GAS_ANALYZER, "name": "Gas analyzer"}, Path(temp)))

    def test_load_cache_safe(self):
        self.assertIsNone(_load_by_id("../file", str(DIR)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
