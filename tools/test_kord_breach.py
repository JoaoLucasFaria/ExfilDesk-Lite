"""Kord Breach catalog, recommendations and offline profile integration."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.pmc_main_goals import GoalState
from app.models.seasonal_questline import KORD_BREACH, seasonal_questline
from app.models.story_catalog import TOUR_COMPLETION, read_story_progress, write_story_progress
from app.ui.main_window import TarkovWikiLite
from tools.test_seasonal_pvp import SECOND, metadata


class KordBreachTests(TestCase):
    def test_catalog_gates_and_routes(self):
        catalog = seasonal_questline(KORD_BREACH)
        quests = catalog.quests
        self.assertEqual(len(quests), 21)
        self.assertEqual({quest.trader for quest in quests.values()},
                         {"Prapor", "BTR Driver", "Therapist", "Ragman", "Fence", "Mechanic", "Jaeger", "Lightkeeper"})
        for key in ("regular", "pve", SECOND):
            self.assertIsNone(seasonal_questline(key))
        self.assertEqual(len(quests["cast"].objectives), 4)
        self.assertEqual(len(quests["reverse"].objectives), 8)
        self.assertEqual(len(quests["wave"].objectives), 10)
        self.assertEqual(quests["prospects"].after, ("chosen",))
        keys = [quest.progress_key(step) for quest in quests.values() for step, _ in quest.objectives]
        self.assertEqual(len(set(keys)), len(keys))

        done = set()
        def next_key(choices=None, level=20):
            candidate = catalog.next_quest(done, choices or {}, level)
            return candidate.key if candidate else None

        for expected in ("guests-1", "guests-2", "cast", "enemy", "reverse"):
            self.assertEqual(next_key(), expected)
            done.add(quests[expected].completion_key)
        self.assertEqual(next_key(level=19), "calls")
        self.assertEqual(next_key(), "keys")
        for expected in ("keys", "bag", "knowledge", "sheep"):
            self.assertEqual(next_key(), expected)
            done.add(quests[expected].completion_key)
        self.assertEqual(next_key(), "calls")
        self.assertEqual(next_key({catalog.route_key: "mechanic"}), "calls")
        done.add(quests["stretch"].acceptance_key)
        for route, expected in (("fence", "stretch"), ("mechanic", "decisions")):
            choice = {catalog.route_key: route}
            self.assertEqual(next_key(choice), expected)
            done.add(quests[expected].completion_key)
            self.assertEqual(next_key(choice), "assault")
            done.remove(quests[expected].completion_key)

    def test_offline_progress_backup_reset_and_modes(self):
        app = QApplication.instance() or QApplication([])
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        catalog = seasonal_questline(KORD_BREACH)
        first = catalog.quests["guests-1"]

        def open_window():
            window = TarkovWikiLite(sandbox_root=root)
            self.addCleanup(window.close)
            self.addCleanup(window.deleteLater)
            return window

        def mode(window, key):
            window.mode.setCurrentIndex(window.mode.findData(key))

        def select(window):
            page = window.pmc_page
            page.story_sections.setCurrentIndex(1)
            return page, page.seasonal_tracker

        def escape(page):
            observations = page.progress.get_main_goals_selection(KORD_BREACH).observations
            return page._evaluate_main_goals(KORD_BREACH, observations)["escape_tarkov"].stages[0]

        initial = open_window()
        initial.identify_season()
        api.call_args.args[1](metadata(KORD_BREACH), None)
        mode(initial, KORD_BREACH)
        page, tracker = select(initial)
        self.assertEqual(tracker.quest.count(), 21)
        self.assertIn("Prapor", tracker.title.text())
        self.assertIn("Uninvited Guests - Part 1", page.next_seasonal_quest.text())
        self.assertIn("Ground Zero", page.next_steps_label.text())
        self.assertEqual(escape(page).state, GoalState.UNKNOWN)
        tracker._checks[first.progress_key("case")].click()
        self.assertIn("1/1", tracker.objective_progress.text())
        self.assertFalse(tracker.confirm.isChecked())
        self.assertIn("Part 1", page.next_seasonal_quest.text())
        tracker.confirm.click()
        self.assertIn("Part 2", page.next_seasonal_quest.text())
        self.assertEqual(escape(page).state, GoalState.UNKNOWN)
        tracker.route.setCurrentIndex(tracker.route.findData("mechanic"))

        # Edits made while alternating the two trackers must round-trip both sets.
        page.story_sections.setCurrentIndex(0)
        page.story_checklist.confirm_tour.click()
        self.assertEqual(escape(page).state, GoalState.COMPLETED)
        self.assertNotIn("Story / Tour", page.next_steps_label.text())
        self.assertIn("Part 2", page.next_seasonal_quest.text())
        page, tracker = select(initial)
        tracker.quest.setCurrentIndex(tracker.quest.findData("decisions"))
        self.assertIn("Accept Final Stretch", tracker.requirements.text())
        tracker.quest.setCurrentIndex(tracker.quest.findData("prospects"))
        self.assertIn("Peacekeeper LL4", tracker.offer.text())
        initial.close()
        app.processEvents()

        reopened = open_window()
        self.assertEqual(reopened.mode.currentData(), KORD_BREACH)
        page, tracker = select(reopened)
        self.assertTrue(tracker.confirm.isChecked())
        self.assertTrue(tracker._checks[first.progress_key("case")].isChecked())
        self.assertEqual(tracker.route.currentData(), "mechanic")
        self.assertIn("Part 2", page.next_seasonal_quest.text())
        self.assertEqual(escape(page).state, GoalState.COMPLETED)
        for key in ("regular", "pve"):
            mode(reopened, key)
            self.assertTrue(page.story_sections.isHidden())
            self.assertTrue(page.next_seasonal_quest.isHidden())
            self.assertEqual(read_story_progress(page._profile_settings, key), (set(), {}))
        mode(reopened, KORD_BREACH)

        # A row from another catalog revision must survive future edits and backups.
        done, choices = read_story_progress(page._profile_settings, KORD_BREACH)
        unknown = "kord-future/new-step"
        write_story_progress(page._profile_settings, KORD_BREACH, done | {unknown}, choices)
        page, tracker = select(reopened)
        tracker.route.setCurrentIndex(tracker.route.findData("fence"))
        self.assertIn(unknown, read_story_progress(page._profile_settings, KORD_BREACH)[0])

        transfer = reopened.settings_page.transfer
        backup = transfer.read(transfer.create_backup())
        transfer.reset_mode(KORD_BREACH)
        page.reload_progress_profile()
        page.refresh()
        self.assertFalse(tracker.confirm.isChecked())
        self.assertEqual(tracker.route.currentData(), "")
        self.assertIn("Part 1", page.next_seasonal_quest.text())
        self.assertEqual(escape(page).state, GoalState.UNKNOWN)
        transfer.replace(backup)
        page.reload_progress_profile()
        page.refresh()
        self.assertEqual(tracker.route.currentData(), "fence")
        self.assertTrue(tracker.confirm.isChecked())
        self.assertEqual(escape(page).state, GoalState.COMPLETED)

        reopened.identify_season()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            api.call_args.args[1](metadata(SECOND), None)
        self.assertEqual(reopened.mode.currentData(), SECOND)
        self.assertTrue(page.story_sections.isHidden())
        self.assertTrue(page.next_seasonal_quest.isHidden())
        self.assertEqual(read_story_progress(page._profile_settings, SECOND), (set(), {}))
        self.assertEqual(read_story_progress(page._profile_settings, KORD_BREACH)[0],
                         {first.progress_key("case"), first.completion_key, TOUR_COMPLETION, unknown})

    def test_catalog_can_have_no_verified_next_quest(self):
        catalog = seasonal_questline(KORD_BREACH)
        done = {quest.completion_key for quest in catalog.quests.values()
                if not quest.route and quest.key != "assault"}
        self.assertIsNone(catalog.next_quest(done, {}, 79))

    def test_progress_snapshot_preserves_unknown_catalog_data(self):
        from app.models.story_catalog import load_progress
        encoded = json.dumps({"done": ["kord-unlisted/objective"], "choices": {"kord/removed-route": "old"}})
        self.assertEqual(load_progress(encoded), ({"kord-unlisted/objective"}, {"kord/removed-route": "old"}))
