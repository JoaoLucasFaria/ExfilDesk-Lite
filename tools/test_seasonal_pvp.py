"""Season-qualified profile isolation and the Seasonal selector."""

import hashlib
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from app.models.game_modes import SEASON_URL, api_mode, parse_season
from app.models.pmc_item_inventory import ItemInventory
from app.services.cache_manager import CacheManager
from app.services.flea_market_prices import _refresh
from app.services.pmc_profile_settings import PMCProfileSettings
from app.services.progress_manager import ProgressManager
from app.ui.main_window import TarkovWikiLite


FIRST = "pvp-season-" + "a" * 24
SECOND = "pvp-season-" + "b" * 24
ITEM = "c" * 24


def metadata(mode=FIRST):
    now = int(time() * 1000)
    return {"data": {"id": mode.removeprefix("pvp-season-"), "start": now - 10000, "end": now + 600000}}


class SeasonalTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        self.api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))

    def open_window(self):
        window = TarkovWikiLite(sandbox_root=self.root)
        self.addCleanup(window.close)
        self.addCleanup(window.deleteLater)
        return window

    def test_selector_failure_then_verified_profile_and_companion_reopen(self):
        window = self.open_window()
        for mode in ("regular", "pve", FIRST):
            window.cache.save_tasks(mode, [{"id": "quest", "name": "Quest " + mode}])
        window.progress.set_completed("regular", "quest", True)
        window.identify_season()
        self.assertEqual(self.api.call_args.args[0], SEASON_URL)
        self.api.call_args.args[1](None, "offline")
        self.assertIn("season not identified", window.status.text())
        self.assertEqual(window.mode.currentData(), "regular")
        self.assertEqual(window.mode.findData(FIRST), -1)

        window.identify_season()
        self.api.call_args.args[1](metadata(), None)
        self.assertEqual(window.mode.currentData(), FIRST)
        self.assertEqual(window.pmc_page.mode_combo.currentData(), FIRST)
        self.assertEqual(window.items_page.mode_combo.currentData(), FIRST)
        self.assertEqual(window.flea_page.mode, FIRST)
        self.assertEqual(window.tasks[0]["name"], "Quest " + FIRST)
        self.assertEqual(window.progress.get_quest_statuses(FIRST), {})
        window.pmc_page.level_spin.setValue(14)
        window.progress.set_pinned(FIRST, "quest", True)
        window.companion_items.set_pinned(FIRST, ITEM, "Fixture", True)
        with patch.object(window.flea_page.prices, "ensure"):
            window.open_companion_mode()
        self.assertEqual(window.companion_window.mode, FIRST)
        self.assertEqual(window.companion_window.mode_label.text(), "Seasonal PvP")
        window.companion_window.close()
        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertFalse(window.progress.get_pinned_quests("pve"))
        self.assertEqual(window.companion_items.pins("pve"), {})
        window.mode.setCurrentIndex(window.mode.findData(FIRST))
        window.settings.sync()
        window.close()

        reopened = self.open_window()
        self.assertEqual(reopened.mode.currentData(), FIRST)
        self.assertEqual(reopened.pmc_page.level_spin.value(), 14)
        self.assertEqual(reopened.progress.get_pinned_quests(FIRST), ["quest"])
        self.assertEqual(reopened.companion_items.pins(FIRST), {ITEM: "Fixture"})
        self.assertTrue(reopened.progress.get_state("regular", "quest")["completed"])
        self.assertFalse(reopened.progress.get_state(SECOND, "quest")["pinned"])

    def test_identifying_a_new_season_preserves_the_prior_profile(self):
        window = self.open_window()
        window.progress.set_pinned(FIRST, "old-season", True)
        window.progress.set_item_inventory(FIRST, ITEM, ItemInventory(3, 1))
        window.cache.save_tasks(SECOND, [{"id": "new-quest", "name": "New quest"}])
        expired = metadata()
        expired["data"]["end"] = int(time() * 1000) - 1
        window.settings.setValue("seasonal/identity", json.dumps(expired))
        window.settings.setValue("seasonal/selected", FIRST)
        window.settings.sync()
        window.close()

        reopened = self.open_window()
        self.assertEqual(reopened.mode.findData(FIRST), -1)
        reopened.identify_season()
        self.assertEqual(self.api.call_args.args[0], SEASON_URL)
        self.api.call_args.args[1](metadata(SECOND), None)
        self.assertEqual(reopened.mode.currentData(), SECOND)
        self.assertEqual(reopened.progress.get_pinned_quests(SECOND), [])
        self.assertEqual(reopened.progress.get_item_inventory(SECOND), {})
        self.assertEqual(reopened.progress.get_pinned_quests(FIRST), ["old-season"])
        self.assertEqual(reopened.progress.get_item_inventory(FIRST), {ITEM: ItemInventory(3, 1)})

    def test_v1_v2_import_preserves_seasons_and_v3_replaces_only_listed_seasons(self):
        window = self.open_window()
        progress = window.progress
        transfer = window.settings_page.transfer
        old = transfer.create_backup()
        envelope = json.loads(old.read_text(encoding="utf8"))
        del envelope["payload"]["seasonal_profiles"]
        legacy_files = []
        for version in (2, 1):
            envelope["version"] = version
            if version == 1:
                del envelope["payload"]["legacy_hideout_modes"]
            encoded = json.dumps(envelope["payload"], ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":"), allow_nan=False).encode()
            envelope["sha256"] = hashlib.sha256(encoded).hexdigest()
            legacy = self.root / f"legacy-v{version}.json"
            legacy.write_text(json.dumps(envelope), encoding="utf8")
            legacy_files.append(legacy)

        progress.set_pinned(FIRST, "quest", True)
        progress.set_objective_progress(FIRST, "quest", "delivery", 2)
        progress.set_hideout_level(FIRST, "station", 1)
        progress.set_item_inventory(FIRST, ITEM, ItemInventory(4, 2))
        progress.set_main_goal_tracked(FIRST, "bigger_pockets", True)
        settings = PMCProfileSettings(progress, window.settings)
        settings.setValue(f"pmc/{FIRST}/name", "Seasonal fixture")
        settings.sync()
        saved = transfer.create_backup()
        progress.set_pinned(SECOND, "archive", True)

        for legacy in legacy_files:
            with self.subTest(backup=legacy.name):
                safety = transfer.replace(transfer.read(legacy))
                self.assertEqual(transfer.read(safety)["seasonal_profiles"], [FIRST, SECOND])
                self.assertEqual(progress.get_pinned_quests(FIRST), ["quest"])
                self.assertEqual(progress.get_pinned_quests(SECOND), ["archive"])
        progress.set_pinned(FIRST, "other", True)
        transfer.replace(transfer.read(saved))
        self.assertEqual(progress.get_pinned_quests(FIRST), ["quest"])
        self.assertEqual(progress.get_pinned_quests(SECOND), ["archive"])
        self.assertEqual(progress.get_objective_progress(FIRST, "quest", "delivery"), 2)
        self.assertEqual(progress.get_hideout_levels(FIRST), {"station": 1})
        self.assertEqual(progress.get_item_inventory(FIRST)[ITEM], ItemInventory(4, 2))
        self.assertIn("bigger_pockets", progress.get_main_goals_selection(FIRST).tracked)
        self.assertEqual(PMCProfileSettings(progress, window.settings).value(f"pmc/{FIRST}/name"), "Seasonal fixture")

    def test_migrate_legacy_inventory_and_guard_seasonal_catalog(self):
        from contextlib import closing
        path = self.root / "legacy.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE pmc_item_inventory (
                mode TEXT NOT NULL CHECK(mode IN ('regular', 'pve')),
                item_id TEXT NOT NULL, owned INTEGER NOT NULL,
                fir INTEGER, PRIMARY KEY(mode, item_id))""")
            db.execute("INSERT INTO pmc_item_inventory VALUES ('pve', ?, 5, 3)", (ITEM,))
        migrated = ProgressManager(path)
        self.assertEqual(migrated.get_item_inventory("pve")[ITEM], ItemInventory(5, 3))
        migrated.set_item_inventory(FIRST, ITEM, ItemInventory(2, 1))
        self.assertEqual(ProgressManager(path).get_item_inventory(FIRST)[ITEM], ItemInventory(2, 1))

        self.assertEqual(parse_season(metadata()).profile_key, FIRST)
        self.assertEqual(api_mode(FIRST), "pvp-season")
        self.assertIsNone(parse_season({"data": {"id": "../unknown", "start": 1, "end": 2}}))
        cache = CacheManager(self.root, bundle=object(), prefer_bundle=True)
        self.assertIsNone(cache.load_tasks(FIRST))
        cache.save_tasks(FIRST, [{"id": ITEM, "name": "Fixture"}])
        self.assertEqual(len(cache.load_tasks(FIRST)), 1)
        self.assertIsNone(cache.load_tasks(SECOND))

        cached = {"downloaded": 1, "names_at": int(time()), "items": {}}
        with patch("app.services.flea_market_prices._fetch_json", return_value=metadata(SECOND)) as fetch:
            events = []
            _refresh(FIRST, self.root / "market.json", cached, True, lambda *args: events.append(args))
            fetch.assert_called_once_with(SEASON_URL)
        self.assertIsNone(events[-1][1])
        self.assertIn("identity", events[-1][2])
        self.assertFalse((self.root / "market.json").exists())


    def test_market_rejects_rollover_and_reuses_same_season_disk_cache(self):
        from tools.test_flea_market_prices import payload

        events = []
        path = self.root / f"flea_market_{FIRST}.json"
        cached = {"downloaded": 1, "names_at": int(time()), "items": {}}
        with patch("app.services.flea_market_prices._fetch_json", side_effect=[
            metadata(), payload(24000), metadata(SECOND),
        ]):
            _refresh(FIRST, path, cached, True, lambda *args: events.append(args))
        self.assertIsNone(events[-1][1])
        self.assertFalse(path.exists())

        with patch("app.services.flea_market_prices._fetch_json", side_effect=[
            metadata(), payload(24000), metadata(),
        ]) as fetch:
            _refresh(FIRST, path, cached, True, lambda *args: events.append(args))
            self.assertIn("/pvp-season/items", fetch.call_args_list[1].args[0])
        self.assertEqual(events[-1][1]["mode"], FIRST)
        self.assertTrue(path.is_file())
        events.clear()
        with patch("app.services.flea_market_prices._fetch_json", side_effect=OSError("offline")):
            _refresh(FIRST, path, None, True, lambda *args: events.append(args))
        self.assertEqual(events[0][1]["mode"], FIRST)
        self.assertIn("offline", events[-1][2])
