"""Main Goals storage, mode isolation and offscreen My PMC integration."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox

from app.models.pmc_item_inventory import ItemInventory
from app.models.pmc_main_goals import GoalState, MainGoalsEvaluator
from app.models.quest_status import ACTIVE, COMPLETED, NOT_STARTED
from app.services.cache_manager import CacheManager
from app.services.progress_manager import ProgressManager
from app.ui.my_pmc_page import MyPMCPage
from tools.test_pmc_main_goals import (
    COLLECTOR, ESCAPE, KAPPA, POCKETS, POCKET_QUESTS, SHOOTER, collector_tasks, pockets_tasks,
)


def section(tree, key):
    return next(tree.topLevelItem(index) for index in range(tree.topLevelItemCount())
                if tree.topLevelItem(index).data(0, Qt.ItemDataRole.UserRole) == key)


class MainGoalsStorageTests(TestCase):
    def test_additive_schema_and_reopen_preserve_existing_progress(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "progress.db"
            progress = ProgressManager(path)
            item_id = "000000000000000000000001"
            progress.set_quest_status("regular", COLLECTOR, ACTIVE)
            progress.set_objective_progress("regular", COLLECTOR, "delivery", 1)
            progress.set_hideout_level("regular", "station", 2)
            progress.set_item_inventory("regular", item_id, ItemInventory(3, 2))
            with closing(progress._connect()) as connection, connection:
                connection.execute("DROP TABLE pmc_tracked_goals")
                connection.execute("DROP TABLE pmc_goal_observations")
            reopened = ProgressManager(path)
            self.assertEqual(reopened.get_main_goals_selection("regular").tracked, frozenset())
            self.assertEqual(reopened.get_quest_statuses("regular"), {COLLECTOR: ACTIVE})
            self.assertEqual(reopened.get_quest_objective_progress("regular", COLLECTOR), {"delivery": 1})
            self.assertEqual(reopened.get_hideout_levels("regular"), {"station": 2})
            self.assertEqual(reopened.get_item_inventory("regular"), {item_id: ItemInventory(3, 2)})

            reopened.set_main_goal_tracked("regular", POCKETS, True)
            reopened.set_main_goal_tracked("regular", KAPPA, True)
            reopened.set_main_goal_tracked("pve", ESCAPE, True)
            reopened.set_main_goal_observation("regular", "expanded_pockets", False)
            reopened.set_main_goal_observation("regular", "fence_reputation", -0.25)
            reopened.set_main_goal_observation("regular", "target_ending", "savior")
            reopened.set_main_goal_observation("regular", "achieved_ending", "survivor")
            reopened.set_main_goal_observation("pve", "expanded_pockets", True)
            final = ProgressManager(path)
            regular = final.get_main_goals_selection("regular")
            pve = final.get_main_goals_selection("pve")
            self.assertEqual(regular.tracked, {POCKETS, KAPPA})
            self.assertEqual(pve.tracked, {ESCAPE})
            self.assertIs(regular.observations.expanded_pockets, False)
            self.assertIs(pve.observations.expanded_pockets, True)
            self.assertEqual(regular.observations.fence_reputation, -0.25)
            self.assertEqual(regular.observations.campaign.target_ending, "savior")
            self.assertEqual(regular.observations.campaign.achieved_ending, "survivor")
            self.assertIsNone(pve.observations.campaign.achieved_ending)
            final.set_main_goal_observation("regular", "achieved_ending", None)
            final.set_main_goal_observation("regular", "expanded_pockets", None)
            cleared = final.get_main_goals_selection("regular")
            self.assertIsNone(cleared.observations.campaign.achieved_ending)
            self.assertIsNone(cleared.observations.expanded_pockets)
            self.assertEqual(cleared.observations.campaign.target_ending, "savior")
            self.assertEqual(cleared.tracked, {POCKETS, KAPPA})
            self.assertEqual(final.get_main_goals_selection("pve"), pve)

    def test_validation_keeps_unknown_fields_and_derived_states_out_of_storage(self):
        with TemporaryDirectory() as folder:
            progress = ProgressManager(Path(folder) / "progress.db")
            for field, value in (("state", "Completed"), ("expanded_pockets", 1),
                                 ("fence_reputation", float("inf")), ("achieved_ending", "Unknown ending")):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    progress.set_main_goal_observation("regular", field, value)
            with self.assertRaises(ValueError):
                progress.set_main_goal_tracked("regular", "custom", True)
            with closing(progress._connect()) as connection:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM pmc_goal_observations").fetchone(), (0,))


class MainGoalsUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.progress = ProgressManager(self.root / "progress.db")
        self.cache = CacheManager(self.root / "cache")
        self.rows = pockets_tasks() + collector_tasks()
        self.requirements = {row["id"]: {} for row in self.rows}
        def requirements(cache_file):
            self.assertEqual(cache_file, self.cache.cache_dir / "pmc_requirements.json")
            return self.requirements

        self.patch = patch("app.ui.my_pmc_page.load_requirements", side_effect=requirements)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def open_page(self, *, cache=True, mode="regular"):
        if cache:
            for supported in ("regular", "pve"):
                self.cache.save_tasks(supported, self.rows)
        combo = QComboBox()
        combo.addItem("PvP", "regular")
        combo.addItem("PvE", "pve")
        combo.setCurrentIndex(combo.findData(mode))
        settings = QSettings(str(self.root / "preferences.ini"), QSettings.Format.IniFormat)
        page = MyPMCPage(ProgressManager(self.progress.database_path), self.cache, combo, settings=settings)
        self.addCleanup(combo.deleteLater)
        self.addCleanup(page.deleteLater)
        self.addCleanup(page.close)
        page.resize(1140, 740)
        page.show()
        self.app.processEvents()
        return page

    def visible_goals(self, page):
        return {key for key, (widget, *_rest) in page.goals_overview.rows.items() if not widget.isHidden()}

    def show_goal(self, page, goal_id):
        page.sections.setCurrentWidget(page.main_goals)
        page.main_goals.cards[goal_id].title.click()
        self.app.processEvents()
        return page.main_goals

    def test_overview_invitation_and_only_selected_rows_with_direct_open(self):
        page = self.open_page()
        self.assertEqual(self.visible_goals(page), set())
        self.assertTrue(page.goals_overview.invite.isVisible())
        self.assertTrue(page.needed_overview.isVisible())
        page.goals_overview.invite.click()
        self.assertIs(page.sections.currentWidget(), page.main_goals)
        for key in (POCKETS, ESCAPE, KAPPA):
            page.main_goals.cards[key].track.click()
        page.main_goals.cards[KAPPA].track.click()
        page.sections.setCurrentWidget(page.overview)
        self.assertEqual(self.visible_goals(page), {POCKETS, ESCAPE})
        self.assertFalse(page.goals_overview.invite.isVisible())
        self.assertTrue(page.needed_overview.isVisible())
        page.goals_overview.rows[ESCAPE][1].click()
        self.assertIs(page.sections.currentWidget(), page.main_goals)
        self.assertEqual(page.main_goals.selected_id, ESCAPE)

    def test_mode_changes_and_restart_keep_independent_tracking_and_facts(self):
        page = self.open_page()
        goals = self.show_goal(page, POCKETS)
        goals.cards[POCKETS].track.click()
        goals.pocket_choice.setCurrentIndex(1)
        page.global_mode_combo.setCurrentIndex(1)
        self.assertEqual(goals.selected_id, POCKETS)
        self.assertFalse(goals.cards[POCKETS].track.isChecked())
        self.assertEqual(goals.pocket_choice.currentText(), "Not recorded")
        goals.cards[ESCAPE].track.click()
        page.close()
        reopened = self.open_page(mode="pve")
        self.assertEqual(self.visible_goals(reopened), {ESCAPE})
        reopened.global_mode_combo.setCurrentIndex(0)
        self.assertEqual(self.visible_goals(reopened), {POCKETS})
        self.assertEqual(reopened.main_goals.goals[POCKETS].state, GoalState.COMPLETED)

    def test_pockets_confirmation_and_negative_can_be_cleared_without_edits_to_quests(self):
        self.progress.set_completed("regular", POCKET_QUESTS[-1], True)
        page = self.open_page()
        goals = self.show_goal(page, POCKETS)
        self.assertEqual(goals.goals[POCKETS].state, GoalState.VERIFY)
        self.assertEqual(goals.pocket_choice.currentText(), "Not recorded")
        hand_in = section(goals.detail, "hand_ins").child(0)
        self.assertEqual(hand_in.text(0), "bitcoin-hand-in")
        self.assertIn("15", hand_in.child(0).text(0))
        self.assertIn("FIR not required", hand_in.child(0).text(0))
        goals.pocket_choice.setCurrentIndex(1)
        self.assertEqual(goals.detail_state.text(), "Completed")
        goals.pocket_choice.setCurrentIndex(2)
        self.assertIs(self.progress.get_main_goals_selection("regular").observations.expanded_pockets, False)
        goals.pocket_choice.setCurrentIndex(0)
        self.assertEqual(goals.detail_state.text(), "Verify")
        self.assertIsNone(self.progress.get_main_goals_selection("regular").observations.expanded_pockets)
        self.assertEqual(self.progress.get_quest_statuses("regular"), {POCKET_QUESTS[-1]: COMPLETED})

    def test_fir_hand_ins_counts_and_completion_refresh_separately(self):
        item_id = self.rows[5]["objectives"][0]["items"][0]
        self.progress.set_quest_status("regular", COLLECTOR, ACTIVE)
        self.progress.set_item_inventory("regular", item_id, ItemInventory(2, 1))
        page = self.open_page()
        goals = self.show_goal(page, KAPPA)
        gallery = goals.collector_gallery
        gallery.heading.setChecked(True)
        self.assertEqual(len(gallery.cards), 44)
        card = gallery.cards[item_id]
        self.assertEqual(card.state, "Owned FIR")
        self.assertIn("Delivered Unknown", card.toolTip())
        self.assertIn("FIR Owned 1", card.toolTip())
        self.progress.set_objective_progress("regular", COLLECTOR, "collector-1", 1)
        page.invalidate_needed_items("regular")
        self.assertTrue(gallery.heading.isChecked())
        self.assertIs(gallery.cards[item_id], card)
        self.assertEqual(card.state, "Delivered")
        self.assertEqual(goals.goals[KAPPA].state, GoalState.IN_PROGRESS)
        self.progress.set_completed("regular", COLLECTOR, True)
        page.refresh()
        self.assertEqual(goals.detail_state.text(), "Completed")
        self.assertEqual(goals.goals[KAPPA].subtotals[-1].met, 1)

    def test_fence_saved_and_cleared_independently(self):
        page = self.open_page()
        goals = self.show_goal(page, KAPPA)
        goals.fence_value.setText("3.25")
        goals.fence_save.click()
        row = next(check for check in goals.goals[KAPPA].unlock_checks if check.id == "fence_reputation")
        self.assertEqual((row.state, row.observed), (GoalState.COMPLETED, 3.25))
        goals.fence_clear.click()
        row = next(check for check in goals.goals[KAPPA].unlock_checks if check.id == "fence_reputation")
        self.assertEqual((row.state, row.observed), (GoalState.UNKNOWN, None))

    def test_campaign_target_and_confirmed_outcome_are_editable_and_separate(self):
        page = self.open_page()
        goals = self.show_goal(page, ESCAPE)
        self.assertEqual(section(goals.detail, "stages").childCount(), 10)
        self.assertEqual(section(goals.detail, "endings").childCount(), 4)
        goals.target_ending.setCurrentIndex(goals.target_ending.findData("savior"))
        goals.achieved_ending.setCurrentIndex(goals.achieved_ending.findData("survivor"))
        self.assertIsNone(self.progress.get_main_goals_selection("regular").observations.campaign.achieved_ending)
        goals.confirm_ending.click()
        self.assertEqual(goals.detail_state.text(), "Completed")
        self.assertEqual(goals.target_ending.currentData(), "savior")
        self.assertEqual(goals.ending_record.text(), "Survivor")
        goals.clear_ending.click()
        self.assertEqual(goals.ending_record.text(), "Not recorded")
        self.assertEqual(goals.target_ending.currentData(), "savior")
        self.assertEqual(goals.detail_state.text(), "Verify")
        self.assertEqual(self.progress.get_quest_statuses("regular"), {})

    def test_navigation_opens_filtered_quest_in_current_mode_without_editing_it(self):
        page = self.open_page(mode="pve")
        page.level_spin.setValue(42)
        ragman = page.trader_combos["Ragman"]
        ragman.setCurrentIndex(ragman.findData(4))
        page.search.setText("hide the goal quest")
        goals = self.show_goal(page, POCKETS)
        first = section(goals.detail, "actions").child(0)
        self.assertEqual(first.text(1), "Available")
        goals.detail.scrollToItem(first)
        self.app.processEvents()
        QTest.mouseClick(goals.detail.viewport(), Qt.MouseButton.LeftButton,
                         pos=goals.detail.visualItemRect(first).center())
        self.assertEqual(page.sections.tabText(page.sections.currentIndex()), "Tasks")
        self.assertEqual(page._selected_quest_id, POCKET_QUESTS[0])
        self.assertEqual(page._mode(), "pve")
        self.assertEqual(self.progress.get_state("pve", POCKET_QUESTS[0])["status"], NOT_STARTED)
        self.assertEqual(self.progress.get_quest_statuses("regular"), {})
        self.show_goal(page, POCKETS).cards[POCKETS].track.click()
        page.sections.setCurrentWidget(page.overview)
        summary = page.goals_overview.rows[POCKETS][3]
        self.assertIn(f'href="{POCKET_QUESTS[0]}"', summary.text())
        summary.linkActivated.emit(POCKET_QUESTS[0])
        self.assertEqual(page.sections.tabText(page.sections.currentIndex()), "Tasks")
        self.assertEqual(page._selected_quest_id, POCKET_QUESTS[0])

    def test_quest_preview_uses_catalog_text_and_keeps_status_edits_outside_the_preview(self):
        self.rows[0]["description"] = "Published quest description\nSecond line."
        self.rows[0]["map"] = "5714dbc024597771384a510d"
        item_id = "000000000000000000000001"
        self.rows[0]["objectives"] = [{
            "id": "read-only-objective", "description": "Hand over the published item.",
            "type": "giveItem", "count": 3, "foundInRaid": True, "items": [{"id": item_id, "name": "Fixture item"}],
            "maps": ["56f40101d2720b2a4d8b45d6"],
        }]
        page = self.open_page(mode="pve")
        page.level_spin.setValue(42)
        ragman = page.trader_combos["Ragman"]
        ragman.setCurrentIndex(ragman.findData(4))
        page._open_main_goal_quest("pve", POCKET_QUESTS[0])
        text = page.details.toPlainText()
        for expected in ("Published quest description", "Second line.", "Ragman", "Hand over the published item.",
                         "Required count · 3", "Found in Raid required", "Fixture item", "Interchange", "Customs"):
            self.assertIn(expected, text)
        self.assertTrue(page.details.isReadOnly())
        self.assertEqual(page.details.toHtml().count("href="), 0)
        self.assertTrue(page.task_tracking_controls.isHidden())
        self.assertIs(page.status_buttons[ACTIVE].parentWidget(), page.quest_status_panel)
        with patch.object(page, "open_quest_from_items", create=True) as opener:
            page.open_quests_button.click()
            opener.assert_called_once_with(POCKET_QUESTS[0], "pve")
        self.assertEqual(self.progress.get_quest_statuses("pve"), {})
        self.assertEqual(self.progress.get_quest_objective_progress("pve", POCKET_QUESTS[0]), {})
        tab = page.tabs.currentWidget()
        with patch("app.ui.my_pmc_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            page.status_buttons[ACTIVE].click()
        self.assertIs(page.tabs.currentWidget(), tab)
        expected_selection = POCKET_QUESTS[0] if tab is page._tables["Available"] else None
        self.assertEqual(page._selected_quest_id, expected_selection)
        page._open_main_goal_quest("pve", POCKET_QUESTS[0])
        self.assertEqual(page._selected_quest_id, POCKET_QUESTS[0])
        self.assertEqual(page.tabs.tabText(page.tabs.currentIndex()), "Available")
        self.assertIn("Recorded Status | Active", page.quest_status_summary.text())

    def test_uncertain_prediction_allows_recording_and_reopening_tasks(self):
        quest_id = "fixture-unverified-unlock"
        self.rows.append({"id": quest_id, "name": "Delayed quest", "availableDelaySecondsMin": 60})
        self.requirements[quest_id] = {}
        page = self.open_page()
        page._open_main_goal_quest("regular", quest_id)
        self.assertEqual(page.tabs.tabText(page.tabs.currentIndex()), "Upcoming")
        self.assertIn("Predicted Availability | Verify", page.quest_status_summary.text())
        available_before = int(page.count_labels["potentially_available"].text())
        with patch.object(QMessageBox, "question") as confirm:
            page.status_buttons[ACTIVE].click()
            confirm.assert_not_called()
        self.assertEqual(page.tabs.tabText(page.tabs.currentIndex()), "Upcoming")
        self.assertIsNone(page._selected_quest_id)
        page._open_main_goal_quest("regular", quest_id)
        self.assertEqual(page.tabs.tabText(page.tabs.currentIndex()), "Available")
        self.assertIn("differs", page.quest_status_summary.text())
        self.assertEqual(int(page.count_labels["potentially_available"].text()), available_before + 1)
        page.close()

        reopened = self.open_page()
        reopened._open_main_goal_quest("regular", quest_id)
        self.assertEqual(reopened.tabs.tabText(reopened.tabs.currentIndex()), "Available")
        reopened.status_buttons[COMPLETED].click()
        self.assertEqual(reopened.tabs.tabText(reopened.tabs.currentIndex()), "Available")
        self.assertIsNone(reopened._selected_quest_id)
        reopened._open_main_goal_quest("regular", quest_id)
        self.assertEqual(reopened.tabs.tabText(reopened.tabs.currentIndex()), "Completed")
        self.assertIn("Predicted Availability | Verify", reopened.quest_status_summary.text())
        self.assertEqual(self.progress.get_quest_objective_progress("regular", quest_id), {})
        self.assertEqual(self.progress.get_quest_statuses("pve"), {})

    def test_no_cache_shows_unknown_and_preserves_recorded_completion_offline(self):
        page = self.open_page(cache=False)
        goals = self.show_goal(page, KAPPA)
        self.assertEqual(goals.detail_state.text(), "Unknown")
        self.assertEqual(goals.navigable, frozenset())
        goals.collector_gallery.heading.setChecked(True)
        self.assertIn("unavailable", goals.collector_gallery.empty.text())
        self.assertEqual(goals.collector_gallery.cards, {})
        self.progress.set_completed("regular", COLLECTOR, True)
        page.refresh()
        self.assertEqual(goals.detail_state.text(), "Completed")

    def test_missing_supplemental_data_keeps_quest_verify_and_known_navigation(self):
        self.requirements = {}
        page = self.open_page()
        page.level_spin.setValue(42)
        mechanic = page.trader_combos["Mechanic"]
        mechanic.setCurrentIndex(mechanic.findData(4))
        goals = self.show_goal(page, KAPPA)
        shooter = next(row for row in goals.goals[KAPPA].stages if row.id == SHOOTER)
        self.assertEqual(shooter.state, GoalState.VERIFY)
        self.assertIn(SHOOTER, goals.navigable)
        self.assertEqual(goals.navigable, frozenset(page.evaluations))
        self.assertIn("Verify", section(goals.detail, "actions").child(0).text(1))

    def test_splitter_selection_icons_and_snapshot_reuse(self):
        page = self.open_page()
        evaluate_snapshot = MainGoalsEvaluator.evaluate
        with patch.object(MainGoalsEvaluator, "evaluate", autospec=True, side_effect=evaluate_snapshot) as evaluate:
            goals = self.show_goal(page, KAPPA)
            shared = page._main_goal_results
            goals.cards[KAPPA].track.click()
            page.sections.setCurrentWidget(page.overview)
            page.sections.setCurrentWidget(goals)
            self.progress.set_objective_progress("regular", "unrelated-quest", "deliver", 1)
            page.invalidate_needed_items("regular")
            self.assertIs(page._main_goal_results, shared)
            self.assertEqual(evaluate.call_count, 1)
        self.assertFalse(goals.cards[KAPPA].title.icon().isNull())
        page.resize(750, 650)
        self.app.processEvents()
        self.assertEqual(goals.splitter.orientation(), Qt.Orientation.Vertical)
        page.resize(1050, 650)
        self.app.processEvents()
        self.assertEqual(goals.splitter.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(goals.selected_id, KAPPA)
        self.assertTrue(goals.cards[KAPPA].property("selected"))

    def test_full_local_catalogs_reuse_one_evaluation_per_mode_snapshot(self):
        local = CacheManager(Path(__file__).resolve().parents[1] / "cache")
        self.requirements = {}
        for mode in ("regular", "pve"):
            tasks = local.load_tasks(mode)
            if not tasks:
                self.skipTest(f"{mode} quest cache unavailable")
            self.cache.save_tasks(mode, tasks)
            self.requirements.update({row["id"]: {} for row in tasks})
        page = self.open_page(cache=False)
        evaluate_snapshot = MainGoalsEvaluator.evaluate
        with patch.object(MainGoalsEvaluator, "evaluate", autospec=True, side_effect=evaluate_snapshot) as evaluate:
            goals = self.show_goal(page, KAPPA)
            self.assertGreater(len(page.evaluations), 400)
            goals.cards[KAPPA].track.click()
            page.sections.setCurrentWidget(page.overview)
            page.sections.setCurrentWidget(goals)
            self.assertEqual(evaluate.call_count, 1)
            page.global_mode_combo.setCurrentIndex(1)
            self.assertGreater(len(page.evaluations), 400)
            self.assertEqual(evaluate.call_count, 2)
            self.assertEqual(goals.goals[KAPPA].mode, "pve")

    def test_track_goal_refreshes_needed_items_and_overview_without_restart(self):
        page = self.open_page()
        page.needed_items._refresh()
        item_id = self.rows[5]["objectives"][0]["items"][0]
        old = page.needed_items.rows[item_id].plan.priority
        self.assertNotEqual(old, 2)
        goals = self.show_goal(page, KAPPA)
        goals.cards[KAPPA].track.click()
        page.sections.setCurrentWidget(page.overview)
        self.app.processEvents()
        page.needed_items._refresh()
        self.assertEqual(page.needed_items.rows[item_id].plan.priority, 2)
        visible_p2 = [label.text() for button, label in page.needed_overview.preview[2][2]
                      if not button.isHidden()]
        self.assertTrue(any("Tracked Goal" in text for text in visible_p2))
        page.sections.setCurrentWidget(page.needed_items)
        page.needed_items._refresh()
        page.needed_items.open_item(item_id)
        self.assertEqual(page.needed_items.priority_reason.text(), "P2 — Tracked Goal: Kappa Container")
        self.assertIn("Tracked Goals · Future", page.needed_items.details.toPlainText())
        self.assertIn("Needed Now", page.needed_items.details.toPlainText())
        goals = self.show_goal(page, KAPPA)
        goals.cards[KAPPA].track.click()
        page.sections.setCurrentWidget(page.overview)
        self.app.processEvents()
        page.needed_items._refresh()
        self.assertEqual(page.needed_items.rows[item_id].plan.priority, old)
