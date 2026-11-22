"""Tests for opt-in Where to Find lookup. Run: python -m tools.test_item_spawn_locations"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.services.item_spawn_locations import (
    ItemSpawnLocations,
    LOOT_URL,
    MAPS_URL,
    parse_loose_loot,
    parse_maps,
)

ITEM_A = "5c94bbff86f7747ee735c08f"
ITEM_B = "59faff1d86f7746c51718c9c"
MAPS = [
    {"name": "Customs", "normalizedName": "customs"},
    {"name": "Woods", "normalizedName": "woods"},
]


class FakeApi:
    def __init__(self):
        self.pending = []

    def get_json(self, url, callback):
        self.pending.append((url, callback))

    def respond(self, url, data=None, error=None):
        for i, (request_url, callback) in enumerate(self.pending):
            if request_url == url:
                self.pending.pop(i)
                callback(data, error)
                return
        raise AssertionError(f"No pending request for {url}")


class ParseTests(unittest.TestCase):
    def test_maps_list(self):
        self.assertEqual(parse_maps(MAPS), [("Customs", "customs"), ("Woods", "woods")])
        self.assertEqual(parse_maps({"data": MAPS}), parse_maps(MAPS))
        with self.assertRaises(ValueError):
            parse_maps([{"name": "Bad", "normalizedName": "../secret"}])

    def test_parser_handles_id_shapes_and_deduplicates(self):
        data = {"lootLoose": [
            {"items": [{"id": ITEM_A}, ITEM_B], "position": {"x": 10, "y": 2.5, "z": -4}},
            {"items": [ITEM_A], "position": {"x": 10, "y": 2.5, "z": -4}},
            {"itemIds": [ITEM_A], "position": {"x": 21, "y": 3, "z": 7}},
        ]}
        indexed = parse_loose_loot(data)
        self.assertEqual(indexed[ITEM_A], [[10., 2.5, -4.], [21., 3., 7.]])
        self.assertEqual(indexed[ITEM_B], [[10., 2.5, -4.]])

    def test_unknown_schema_is_error_not_empty_result(self):
        with self.assertRaises(ValueError):
            parse_loose_loot({"lootLoose": [{"weird": "format"}]})
        self.assertEqual(parse_loose_loot({"lootLoose": []}), {})
        with self.assertRaises(ValueError):
            parse_loose_loot({"unrelated": []})
        with self.assertRaisesRegex(ValueError, "no valid item IDs"):
            parse_loose_loot({"lootLoose": [
                {"position": {"x": 1, "y": 2, "z": 3}, "items": ["wrong-shape"]}
            ]})


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.api = FakeApi()
        self.events = []
        self.service = ItemSpawnLocations(self.api, self.folder)

    def _start(self):
        self.service.ensure(lambda: self.events.append(self.service.state))
        self.assertEqual([r[0] for r in self.api.pending], [MAPS_URL])
        self.api.respond(MAPS_URL, MAPS)

    def test_progress_and_final_matching(self):
        self._start()
        self.assertEqual(self.service.state, "loading")
        customs = f"{LOOT_URL}?name=customs"
        woods = f"{LOOT_URL}?name=woods"
        self.api.respond(customs, {"data": [{"position": {"x": 1, "y": 2, "z": 3}, "items": [ITEM_A]}]})
        self.assertEqual(self.service.checked_maps, 1)
        self.assertEqual(self.service.for_item(ITEM_A)[0]["slug"], "customs")
        self.api.respond(woods, {"lootLoose": [{"position": {"x": 4, "y": 5, "z": 6}, "items": [ITEM_B]}]})
        self.assertEqual(self.service.state, "ready")
        self.assertEqual(self.service.checked_maps, 2)
        self.assertEqual(len(self.service.for_item(ITEM_A)), 1)
        self.assertEqual(len(self.service.for_item(ITEM_B)), 1)
        self.assertEqual(self.service.indexed_coverage, (2, 2, 2))
        self.assertEqual(self.service.for_item("invalid"), [])
        self.assertTrue(self.events)

    def test_cached_results_and_force_refresh(self):
        self._start()
        self.api.respond(f"{LOOT_URL}?name=customs", {"lootLoose": [
            {"position": {"x": 1, "y": 2, "z": 3}, "items": [ITEM_A]}
        ]})
        self.api.respond(f"{LOOT_URL}?name=woods", {"lootLoose": []})
        fresh_api = FakeApi()
        fresh_service = ItemSpawnLocations(fresh_api, self.folder)
        fresh_service.ensure(lambda: None)
        fresh_api.respond(MAPS_URL, MAPS)
        self.assertEqual(fresh_service.state, "ready")
        self.assertFalse(fresh_api.pending)
        self.assertEqual(len(fresh_service.for_item(ITEM_A)), 1)
        self.assertEqual(fresh_service.indexed_coverage, (1, 1, 1))
        fresh_service.ensure(lambda: None, force=True)
        fresh_api.respond(MAPS_URL, MAPS)
        self.assertEqual(len(fresh_api.pending), 2)  # force bypasses fresh cache

    def test_partial_failure_stale_cache(self):
        self._start()
        self.api.respond(f"{LOOT_URL}?name=customs", {"lootLoose": []})
        self.api.respond(f"{LOOT_URL}?name=woods", error="Network offline")
        self.assertEqual(self.service.state, "partial")
        self.assertEqual(self.service.indexed_coverage, (0, 0, 0))
        self.assertEqual(self.service.checked_maps, 2)
        self.assertIn("woods", self.service.errors)
        self.assertEqual(self.service.for_item(ITEM_A), [])

    def test_unknown_item_identifier_shape_is_not_cached_as_empty(self):
        self._start()
        self.api.respond(f"{LOOT_URL}?name=customs", {"lootLoose": [
            {"position": {"x": 5, "y": 6, "z": 7}, "items": [{"otherId": ITEM_A}]}
        ]})
        self.api.respond(f"{LOOT_URL}?name=woods", {"lootLoose": []})
        self.assertEqual(self.service.state, "partial")
        self.assertIn("customs", self.service.errors)
        self.assertNotIn("customs", self.service.index)
        self.assertFalse((self.folder / "where_to_find_customs.json").exists())
        self.assertEqual(self.service.indexed_coverage, (0, 0, 0))

    def test_invalid_map_list_error(self):
        self.service.ensure(lambda: None)
        self.api.respond(MAPS_URL, {"unknown": "schema"})
        self.assertEqual(self.service.state, "error")
        self.assertIn("maps", self.service.errors)

    def test_stale_map_cache_on_failed_refresh(self):
        self._start()
        self.api.respond(f"{LOOT_URL}?name=customs", {"lootLoose": [
            {"position": {"x": 1, "y": 2, "z": 3}, "items": [ITEM_A]}
        ]})
        self.api.respond(f"{LOOT_URL}?name=woods", {"lootLoose": []})
        self.service.ensure(lambda: None, force=True)
        self.api.respond(MAPS_URL, MAPS)
        self.api.respond(f"{LOOT_URL}?name=customs", error="Timeout")
        self.api.respond(f"{LOOT_URL}?name=woods", {"lootLoose": []})
        self.assertEqual(self.service.state, "partial")
        self.assertIn("Using older cached data", self.service.errors["customs"])
        self.assertEqual(len(self.service.for_item(ITEM_A)), 1)

    def test_stale_generation_ignored(self):
        # Old replies are ignored; a forced refresh while loading is not
        # currently allowed by the UI, but callback generations still matter.
        self.service.ensure(lambda: None)
        self.assertEqual(self.service.state, "loading")
        self.service._on_maps(-1, MAPS, None)
        self.assertEqual(self.service.maps, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
