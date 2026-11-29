"""Season-qualified profile isolation and the Seasonal selector."""

import hashlib
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QPushButton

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
        self.assertIn("Could not check season", window.season_message.text())
        self.assertEqual(window.mode.currentData(), "regular")
        self.assertEqual(window.mode.findData(FIRST), -1)

        window.identify_season()
        self.api.call_args.args[1](metadata(), None)
        self.assertEqual(window.mode.currentData(), "regular")
        window.mode.setCurrentIndex(window.mode.findData(FIRST))
        self.assertEqual(window.mode.currentData(), FIRST)
        self.assertEqual(window.pmc_page.active_mode_label.text(), "Seasonal PvP")
        self.assertEqual(window.items_page.mode, FIRST)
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
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            self.api.call_args.args[1](metadata(SECOND), None)
        self.assertEqual(reopened.mode.findData(SECOND), -1)
        self.assertIn("pending", reopened.season_message.text())
        reopened.season_lookup.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.api.call_args.args[1](metadata(SECOND), None)
        self.assertEqual(reopened.mode.currentData(), "regular")
        reopened.mode.setCurrentIndex(reopened.mode.findData(SECOND))
        self.assertEqual(reopened.mode.currentData(), SECOND)
        self.assertEqual(reopened.progress.get_pinned_quests(SECOND), [])
        self.assertEqual(reopened.progress.get_item_inventory(SECOND), {})
        self.assertEqual(reopened.progress.get_pinned_quests(FIRST), ["old-season"])
        self.assertEqual(reopened.progress.get_item_inventory(FIRST), {ITEM: ItemInventory(3, 1)})

    def test_sidebar_mode_persists_and_reloads_each_pmc_view_and_companion(self):
        window = self.open_window()
        self.addCleanup(lambda: getattr(window, "companion_window", window).close())
        window.resize(window.minimumSize())
        window.show()
        self.app.processEvents()
        self.assertTrue(window.mode.isVisible())
        self.assertTrue(window.season_lookup.isVisible())
        sidebar = window.mode.parentWidget().parentWidget()
        self.assertEqual(sidebar.layout().indexOf(window.nav_buttons["settings"]),
                         sidebar.layout().indexOf(window.mode.parentWidget()) + 1)
        window.season_lookup.click()
        self.api.call_args.args[1](metadata(), None)
        fixture = {"regular": "Regular fixture", "pve": "PvE fixture", FIRST: "Seasonal fixture"}
        for index, (mode, name) in enumerate(fixture.items(), 1):
            quest = "quest-" + str(index)
            item = str(index) * 24
            window.cache.save_tasks(mode, [{"id": quest, "name": name}])
            window.progress.set_pinned(mode, quest, True)
            window.companion_items.set_pinned(mode, item, name, True)
        window.load_tasks()
        window.open_companion_mode()
        companion = window.companion_window
        frame = companion.geometry()
        for index, (mode, name) in enumerate(fixture.items(), 1):
            window.mode.setCurrentIndex(window.mode.findData(mode))
            self.assertEqual(window.tasks[0]["name"], name)
            self.assertEqual(window.items_page.mode, mode)
            self.assertEqual(window.flea_page.mode, mode)
            self.assertEqual(companion.mode, mode)
            self.assertEqual(companion.items_page.mode, mode)
            self.assertEqual(companion.geometry(), frame)
            self.assertEqual(window.companion_items.pins(mode), {str(index) * 24: name})
            pmc = window.pmc_page
            pmc.sections.setCurrentWidget(pmc.hideout)
            self.assertEqual(pmc.hideout.mode, mode)
            pmc.sections.setCurrentWidget(pmc.needed_items)
            self.assertEqual(pmc.needed_items.mode, mode)
            pmc.sections.setCurrentWidget(pmc.main_goals_tab)
            self.assertEqual(pmc.main_goals.mode, mode)
            self.assertIn(name, [label.text() for label in companion.scroll.widget().findChildren(QLabel)])
            self.assertEqual(pmc.profile_identity(), ("", "USEC", 1))
            pmc.name_edit.setText(name)
            pmc.level_spin.setValue(index + 10)
        window.mode.setCurrentIndex(window.mode.findData("pve"))
        companion.close()
        window.close()

        reopened = self.open_window()
        self.assertEqual(reopened.mode.currentData(), "pve")
        self.assertEqual(reopened.pmc_page.profile_identity(), ("PvE fixture", "USEC", 12))
        self.assertEqual(reopened.mode.findData(FIRST), 2)

    def test_expiry_falls_back_to_last_standard_mode_without_erasing_progress(self):
        window = self.open_window()
        window.mode.setCurrentIndex(window.mode.findData("pve"))
        window.season_lookup.click()
        payload = metadata()
        self.api.call_args.args[1](payload, None)
        window.mode.setCurrentIndex(window.mode.findData(FIRST))
        window.progress.set_pinned(FIRST, "keep", True)
        with patch("app.models.game_modes.time", return_value=payload["data"]["end"] / 1000 + 1):
            window._expire_season_if_needed()
        self.assertEqual(window.mode.currentData(), "pve")
        self.assertEqual(window.mode.findData(FIRST), -1)
        self.assertIn("expired", window.season_message.text())
        self.assertEqual(window.progress.get_pinned_quests(FIRST), ["keep"])

    def test_rollover_updates_expanded_and_collapsed_overlay_in_place(self):
        window = self.open_window()
        window.companion_preferences.save({
            "display_mode": "overlay", "overlay/panel_width": 360, "overlay/position": "left",
        })
        for mode, name in ((FIRST, "First season quest"), (SECOND, "Second season quest")):
            window.cache.save_tasks(mode, [{"id": "overlay-fixture", "name": name}])
            window.progress.set_pinned(mode, "overlay-fixture", True)
        window.season_lookup.click()
        self.api.call_args.args[1](metadata(), None)
        window.mode.setCurrentIndex(window.mode.findData(FIRST))
        window.open_companion_mode()
        overlay = window.overlay_window
        self.assertEqual(overlay.state, "collapsed")
        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertEqual(overlay.state, "collapsed")
        self.assertEqual(overlay.items_page.mode, "pve")
        window.mode.setCurrentIndex(window.mode.findData(FIRST))
        overlay.toggle()
        self.assertEqual(overlay.state, "expanded")
        self.assertIn("First season quest", [b.text()[2:] for b in overlay.scroll.widget().findChildren(QPushButton)])
        placement = overlay.options.copy()
        window.season_lookup.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            self.api.call_args.args[1](metadata(SECOND), None)
        self.assertEqual(overlay.mode, FIRST)
        self.assertEqual(window.mode.currentData(), FIRST)
        window.season_lookup.click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            self.api.call_args.args[1](metadata(SECOND), None)
        self.app.processEvents()
        self.assertEqual(window.mode.currentData(), SECOND)
        self.assertEqual(overlay.mode, SECOND)
        self.assertEqual(overlay.items_page.mode, SECOND)
        self.assertEqual(overlay.state, "expanded")
        self.assertEqual(overlay.options, placement)
        self.assertEqual(window.mode.findData(FIRST), -1)
        names = [b.text()[2:] for b in overlay.scroll.widget().findChildren(QPushButton)]
        self.assertIn("Second season quest", names)
        self.assertNotIn("First season quest", names)
        self.assertEqual(window.progress.get_pinned_quests(FIRST), ["overlay-fixture"])

    def test_seasonal_reset_requires_current_identity_confirmation_and_backup(self):
        window = self.open_window()
        settings = window.settings_page
        transfer = settings.transfer
        progress = window.progress
        modes = ("regular", "pve", FIRST, SECOND)
        for mode in modes:
            progress.set_pinned(mode, "fixture", True)
            progress.set_main_goal_tracked(mode, "bigger_pockets", True)
            progress.set_main_goal_observation(mode, "expanded_pockets", True)
        profile = PMCProfileSettings(progress, window.settings)
        profile.setValue(f"pmc/{FIRST}/name", "Seasonal character")
        profile.setValue(f"pmc/{FIRST}/faction", "BEAR")
        profile.setValue(f"pmc/{FIRST}/level", 42)
        profile.sync()
        existing = transfer.create_backup()
        original = existing.read_bytes()
        settings.reset_mode.setCurrentIndex(settings.reset_mode.findData("pvp-season"))
        self.assertFalse(settings.reset_button.isEnabled())
        self.assertIn("Identify the current season", settings.reset_message.text())
        with self.assertRaisesRegex(ValueError, "Identify"):
            transfer.reset_mode(FIRST)

        window.season_lookup.click()
        self.api.call_args.args[1](metadata(), None)
        self.assertTrue(settings.reset_button.isEnabled())
        self.assertIn("aaaaaaaa", settings.reset_message.text())
        with self.assertRaisesRegex(ValueError, "Identify"):
            transfer.reset_mode(SECOND)
        fixtures = set(existing.parent.glob("*.json"))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            settings.reset_button.click()
        self.assertEqual(set(existing.parent.glob("*.json")), fixtures)
        self.assertEqual(progress.get_pinned_quests(FIRST), ["fixture"])
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes) as confirm:
            settings.reset_button.click()
        self.assertIn("aaaaaaaa", confirm.call_args.args[2])
        self.assertIn("Seasonal character", confirm.call_args.args[2])
        self.assertEqual(progress.get_pinned_quests(FIRST), [])
        self.assertEqual(progress.get_main_goals_selection(FIRST).tracked, {"bigger_pockets"})
        self.assertIsNone(progress.get_main_goals_selection(FIRST).observations.expanded_pockets)
        for mode in ("regular", "pve", SECOND):
            self.assertEqual(progress.get_pinned_quests(mode), ["fixture"])
        profile.reload()
        self.assertEqual(profile.value(f"pmc/{FIRST}/name"), "Seasonal character")
        self.assertEqual(profile.value(f"pmc/{FIRST}/faction"), "BEAR")
        self.assertFalse(profile.contains(f"pmc/{FIRST}/level"))
        self.assertEqual(existing.read_bytes(), original)
        safety, = set(existing.parent.glob("*.json")) - fixtures
        package = transfer.read(safety)
        self.assertIn(FIRST, package["seasonal_profiles"])
        self.assertIn(SECOND, package["seasonal_profiles"])
        self.assertTrue(any(row[:2] == [FIRST, "fixture"] for row in package["tables"]["quest_progress"]))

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
