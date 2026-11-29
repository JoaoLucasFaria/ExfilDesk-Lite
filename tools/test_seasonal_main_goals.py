"""Seasonal Main Goals use the active season's data and recorded progress."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.pmc_main_goals import (
    COLLECTOR, KAPPA_ITEM, KORD_BREACH, OLD_PATTERNS, GoalState, MainGoalsEvaluator,
    MainGoalsObservations, MainGoalsSelection, tracked_goal_hand_ins,
)
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.models.quest_status import COMPLETED
from app.ui.main_window import TarkovWikiLite
from tools.test_seasonal_pvp import SECOND, metadata


PREREQUISITE = "1" * 24
ITEM = "2" * 24
KAPPA, POCKETS, ESCAPE = "kappa_container", "bigger_pockets", "escape_tarkov"


def quests():
    return [
        {"id": PREREQUISITE, "name": "Seasonal prerequisite"},
        {
            "id": COLLECTOR, "name": "Collector", "minPlayerLevel": 42,
            "taskRequirements": [{"task": PREREQUISITE, "status": ["complete"]}],
            "traderRequirements": [{"trader": "Fence", "requirementType": "reputation",
                                    "compareMethod": ">=", "value": 3}],
            "finishRewards": {"items": [{"item": KAPPA_ITEM}]},
            "objectives": [{"id": "fir", "type": "giveItem", "count": 1, "optional": False,
                            "items": [ITEM], "foundInRaid": True}],
        },
        {
            "id": OLD_PATTERNS, "name": "Old Patterns",
            "taskRequirements": [{"task": PREREQUISITE, "status": ["complete"]}],
            "objectives": [{"id": "btc", "type": "giveItem", "count": 15, "optional": False,
                            "items": [ITEM], "foundInRaid": False}],
        },
    ]


class SeasonalGoalsTests(TestCase):
    def test_published_data_required_and_missing_is_unknown(self):
        rows = quests()
        rows[1]["finishRewards"] = {"items": []}
        profile = NeededItemsProfile(SECOND, quest_statuses={COLLECTOR: COMPLETED, OLD_PATTERNS: COMPLETED})
        results = {row.id: row for row in MainGoalsEvaluator(SECOND, rows).evaluate(profile)}
        self.assertEqual(results[KAPPA].state, GoalState.UNKNOWN)
        self.assertTrue(results[KAPPA].status_only)
        self.assertEqual(results[POCKETS].state, GoalState.VERIFY)
        self.assertEqual(results[ESCAPE].state, GoalState.UNKNOWN)
        self.assertFalse(results[ESCAPE].ending_routes)
        with self.assertRaises(ValueError):
            MainGoalsEvaluator(KORD_BREACH, rows).evaluate(profile)

    def test_tracked_hand_ins_follow_seasonal_records(self):
        rows = quests()
        rows[-1]["objectives"][0]["count"] = 7
        rows[1]["finishRewards"] = {"items": []}
        report = calculate_needed_items(NeededItemsProfile(SECOND), rows)
        selection = MainGoalsSelection(frozenset((POCKETS, KAPPA)), MainGoalsObservations(SECOND))
        (name, hand_in), = tracked_goal_hand_ins(report, selection)
        self.assertEqual((name, hand_in.required, hand_in.found_in_raid), ("Bigger Pockets", 7, False))
        self.assertFalse(list(tracked_goal_hand_ins(report, MainGoalsSelection(
            selection.tracked, MainGoalsObservations(KORD_BREACH),
        ))))

    def test_same_season_online_cache_failure_and_reopen(self):
        app = QApplication.instance() or QApplication([])
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))

        def open_window(folder=root):
            window = TarkovWikiLite(sandbox_root=folder)
            self.addCleanup(window.close)
            self.addCleanup(window.deleteLater)
            window.pmc_page.sections.setCurrentWidget(window.pmc_page.main_goals_tab)
            return window

        window = open_window()
        page = window.pmc_page.main_goals
        with patch.object(window.api, "get_profile_json") as scoped:
            window.identify_season()
            api.call_args.args[1](metadata(KORD_BREACH), None)
            window.mode.setCurrentIndex(window.mode.findData(KORD_BREACH))
            page.select_goal(KAPPA)
            self.assertEqual(page.goals[KAPPA].state, GoalState.LOADING)
            self.assertTrue(page.detail.isHidden())
            self.assertTrue(page.goals[ESCAPE].stages)
            scoped.call_args.args[2](None, "offline")
            self.assertEqual(page.goals[KAPPA].state, GoalState.LOAD_ERROR)
            self.assertFalse(page.goals[KAPPA].stages)

            window.load_tasks(force=True)
            mode, url, callback = scoped.call_args.args
            self.assertEqual(mode, KORD_BREACH)
            self.assertTrue(url.endswith("/pvp-season/tasks"))
            callback({"data": {"tasks": quests()}}, None)
            scoped.call_args.args[2]({"data": {"unused": "translation"}}, None)
            self.assertTrue(window.cache.load_tasks(KORD_BREACH))
            self.assertFalse(page.detail.isHidden())
            self.assertEqual(page.goals[KAPPA].subtotals[0].total, 2)
            self.assertEqual(page.goals[POCKETS].hand_ins[0].required, 15)

            page.cards[KAPPA].track.setChecked(True)
            window.progress.set_quest_status(KORD_BREACH, PREREQUISITE, COMPLETED)
            window.progress.set_objective_progress(KORD_BREACH, COLLECTOR, "fir", 1)
            window.pmc_page.refresh()
            self.assertEqual(page.goals[KAPPA].subtotals[0].met, 1)
            self.assertEqual(page.goals[KAPPA].hand_ins[0].recorded_delivered, 1)
            window.progress.set_quest_status(KORD_BREACH, COLLECTOR, COMPLETED)
            window.progress.set_main_goal_observation(KORD_BREACH, "expanded_pockets", True)
            window.pmc_page.refresh()
            self.assertEqual(page.goals[KAPPA].state, GoalState.COMPLETED)
            self.assertEqual(page.goals[POCKETS].state, GoalState.COMPLETED)
            self.assertNotEqual(page.goals[ESCAPE].state, GoalState.COMPLETED)
            page.select_goal(ESCAPE)
            self.assertTrue(page._control_pages[ESCAPE].isHidden())

            window.load_tasks(force=True)
            scoped.call_args.args[2](None, "offline")
            self.assertEqual(page.goals[KAPPA].state, GoalState.COMPLETED)
            self.assertIn("existing catalog", window.status.text())

        window.settings.sync()
        window.close()
        app.processEvents()
        reopened = open_window()
        page = reopened.pmc_page.main_goals
        self.assertEqual(reopened.mode.currentData(), KORD_BREACH)
        self.assertEqual(page.goals[KAPPA].state, GoalState.COMPLETED)
        self.assertTrue(page.cards[KAPPA].track.isChecked())

        for mode in ("regular", "pve"):
            reopened.mode.setCurrentIndex(reopened.mode.findData(mode))
            self.assertFalse(page.cards[KAPPA].track.isChecked())
            self.assertTrue(page.endings)
        reopened.cache.save_tasks(SECOND, quests())
        reopened.identify_season()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            api.call_args.args[1](metadata(SECOND), None)
        reopened.mode.setCurrentIndex(reopened.mode.findData(SECOND))
        self.assertEqual(reopened.mode.currentData(), SECOND)
        self.assertFalse(page.cards[KAPPA].track.isChecked())
        self.assertNotEqual(page.goals[KAPPA].state, GoalState.COMPLETED)
        self.assertFalse(page.goals[ESCAPE].stages)
        self.assertIn(KAPPA, reopened.progress.get_main_goals_selection(KORD_BREACH).tracked)
        with TemporaryDirectory() as isolated:
            independent = open_window(Path(isolated))
            self.assertFalse(independent.progress.get_main_goals_selection(KORD_BREACH).tracked)
            independent.close()
