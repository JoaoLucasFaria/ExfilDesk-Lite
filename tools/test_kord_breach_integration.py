"""Seasonal availability and the shared Kord Breach quest surfaces."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QCheckBox

from app.models.pmc_availability import evaluate_quests, evaluate_seasonal_questline
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED
from app.models.seasonal_questline import KORD_BREACH, seasonal_quest_id, seasonal_questline, with_seasonal_questline
from app.models.story_catalog import read_story_progress
from app.ui.companion_window import pinned_tasks
from app.ui.main_window import TarkovWikiLite
from tools.test_seasonal_pvp import SECOND, metadata


def api_quest(qid, **fields):
    return dict({
        "id": qid, "name": qid, "minPlayerLevel": 1, "factionName": "Any",
        "trader": "Prapor", "taskRequirements": [], "traderRequirements": [],
    }, **fields)


def availability(tasks, statuses=None, levels=None, mode=KORD_BREACH):
    return evaluate_quests(
        tasks, None, 10, "USEC", {}, trader_levels=levels or {},
        mode=mode, quest_statuses=statuses or {},
    )


class SeasonalAvailabilityTests(TestCase):
    def test_catalog_requirements_and_published_unlock(self):
        start = api_quest("Opening", finishRewards={"traderUnlock": ["Jaeger"]})
        tasks = [
            start,
            api_quest("Later", minPlayerLevel=11),
            api_quest("Other", factionName="BEAR"),
            api_quest("Depends", taskRequirements=[{"task": "Opening", "status": ["complete"]}]),
            api_quest("Unknown", otherRequirements=[{"type": "dialogue"}]),
            api_quest("Missing", taskRequirements=None),
            api_quest("JaegerQuest", trader="Jaeger"),
            api_quest("Loyalty", traderRequirements=[
                {"trader": "Jaeger", "requirementType": "level", "compareMethod": ">=", "value": 2},
            ]),
        ]
        first = availability(tasks)
        expected = {
            "Opening": "potentially_available", "Later": "upcoming", "Other": "faction_locked",
            "Depends": "upcoming", "Unknown": "needs_review", "Missing": "needs_review",
            "JaegerQuest": "needs_review", "Loyalty": "needs_review",
        }
        self.assertEqual({qid: entry.state for qid, entry in first.items()}, expected)
        self.assertEqual(first["Depends"].missing_quests, ("Opening",))
        self.assertFalse(any(e.state == "potentially_available" for e in availability(tasks[1:]).values()))
        next_results = availability(tasks, {"Opening": COMPLETED})
        self.assertEqual(next_results["JaegerQuest"].state, "potentially_available")
        self.assertEqual(next_results["Depends"].state, "potentially_available")
        self.assertEqual(next_results["Loyalty"].state, "upcoming")
        self.assertEqual(availability(tasks, levels={"Jaeger": 2})["Loyalty"].state, "potentially_available")
        self.assertEqual(availability(tasks, levels={"Prapor": 0})["Opening"].state, "upcoming")
        for legacy in ("regular", "pve"):
            self.assertIn("Quest not found in supplemental source",
                          availability([start], mode=legacy)["Opening"].uncertainties)
        self.assertEqual(sum(r.state == "potentially_available" for r in
                             availability([api_quest(str(i)) for i in range(50)]).values()), 50)

    def test_laptop_choice_selects_relevant_branch(self):
        catalog = seasonal_questline(KORD_BREACH)
        q = catalog.quests
        done = {q["sheep"].completion_key, q["stretch"].acceptance_key}
        ids = lambda key: seasonal_quest_id(KORD_BREACH, key)

        def predictions(route):
            return evaluate_seasonal_questline(KORD_BREACH, done, {catalog.route_key: route}, 21, {})

        self.assertEqual(predictions("fence")[ids("stretch")].state, "potentially_available")
        self.assertEqual(predictions("fence")[ids("decisions")].state, "upcoming")
        self.assertEqual(predictions("mechanic")[ids("decisions")].state, "potentially_available")
        done.add(q["stretch"].completion_key)
        self.assertEqual(predictions("mechanic")[ids("assault")].state, "upcoming")
        done.add(q["decisions"].completion_key)
        self.assertEqual(predictions("mechanic")[ids("assault")].state, "potentially_available")


class KordBreachSurfaceTests(TestCase):
    def test_search_progress_pins_and_transfer_offline(self):
        app = QApplication.instance() or QApplication([])
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))

        def open_window():
            window = TarkovWikiLite(sandbox_root=root)
            self.addCleanup(window.close)
            self.addCleanup(window.deleteLater)
            return window

        window = open_window()
        window.identify_season()
        api.call_args.args[1](metadata(KORD_BREACH), None)
        window.mode.setCurrentIndex(window.mode.findData(KORD_BREACH))
        page = window.pmc_page
        first = seasonal_quest_id(KORD_BREACH, "guests-1")
        second = seasonal_quest_id(KORD_BREACH, "guests-2")
        window.open_page("quests")
        for title in ("Cast the Net", "Digital Puzzle"):
            window.search.setText(title)
            self.assertEqual([row["name"] for row in window.filtered_tasks], [title])
            page.search.setText(title)
            self.assertEqual(page._tables["Upcoming"].rowCount(), 1)
        window.search.setText("uninvited")
        self.assertEqual([row["id"] for row in window.filtered_tasks], [first, second])
        self.assertEqual(len(window.tasks), 21)
        self.assertEqual(sum(len(row["objectives"]) for row in window.tasks), 68)
        self.assertFalse(window.guide_button.isEnabled())
        self.assertIn("unavailable", window.guide_status.text())
        self.assertIsNone(window.cache.load_tasks(KORD_BREACH))
        for mode in ("regular", "pve", SECOND):
            self.assertEqual(with_seasonal_questline(mode, []), [])
        self.assertEqual(len(with_seasonal_questline(KORD_BREACH, window.tasks)), 21)

        page.search.setText("uninvited")
        self.assertEqual(page._tables["Upcoming"].rowCount(), 2)
        table = page._tables["Upcoming"]
        table.horizontalHeader().sectionClicked.emit(0)
        self.assertEqual({table.item(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(2)}, {first, second})
        page.trader_filter.setCurrentIndex(page.trader_filter.findData("Prapor"))
        self.assertEqual(table.rowCount(), 1)
        page.trader_filter.setCurrentIndex(0)
        page._focus_quest(first)
        page.force_available_button.click()
        self.assertEqual(page._lane(page.evaluations[first]), "Available")
        self.assertEqual(page.evaluations[first].predicted_state, "needs_review")
        page.clear_override_button.click()
        self.assertEqual(page._lane(page.evaluations[first]), "Upcoming")

        page.story_sections.setCurrentIndex(1)
        tracker = page.seasonal_tracker
        tracker.accept.click()
        self.assertEqual(page.evaluations[first].recorded_status, ACTIVE)
        self.assertFalse(tracker.confirm.isChecked())
        window.objectives_scroll.widget().findChild(QCheckBox).click()
        self.assertIn("1/1", tracker.objective_progress.text())
        self.assertEqual(window.progress.get_objective_progress(KORD_BREACH, first, "case"), 1)
        tracker.confirm.click()
        self.assertTrue(window.completed_button.isChecked())
        self.assertIn("1/1", window.quest_list.currentItem().toolTip())
        self.assertEqual(page.evaluations[first].state, COMPLETED)
        self.assertEqual(page._lane(page.evaluations[second]), "Available")
        self.assertEqual(page.evaluations[second].recorded_status, NOT_STARTED)
        window.completed_button.click()
        self.assertFalse(tracker.confirm.isChecked())
        self.assertEqual(page.evaluations[first].state, ACTIVE)
        self.assertEqual(page._lane(page.evaluations[second]), "Upcoming")

        page._focus_quest(first)
        page.status_buttons[FAILED].click()
        self.assertEqual(page.evaluations[first].state, FAILED)
        page._focus_quest(first)
        page.status_buttons[COMPLETED].click()
        self.assertTrue(tracker.confirm.isChecked())
        self.assertTrue(window.completed_button.isChecked())
        page.status_buttons[NOT_STARTED].click()
        self.assertFalse(tracker.confirm.isChecked())
        self.assertFalse(window.completed_button.isChecked())

        window.pin_button.click()
        self.assertIn(first, window.home_card_buttons)
        self.assertEqual(pinned_tasks(window.progress, window.cache, KORD_BREACH)[0][1]["id"], first)
        window.open_companion_mode()
        companion = window.companion_window
        self.assertTrue(any("Uninvited Guests" in label.text()
                            for label in companion.findChildren(type(window.quest_heading))))
        self.assertTrue(window.progress.complete_pinned_quest(KORD_BREACH, first))
        window._refresh_progress_views()
        self.assertTrue(tracker.confirm.isChecked())
        self.assertNotIn(first, window.home_card_buttons)
        with closing(window.progress._connect()) as connection:
            self.assertEqual(connection.execute(
                "SELECT status, pinned FROM quest_progress WHERE mode = ? AND quest_id = ?",
                (KORD_BREACH, first),
            ).fetchone(), (NOT_STARTED, 1))
            self.assertIsNone(connection.execute(
                "SELECT 1 FROM objective_progress WHERE mode = ? AND quest_id = ?",
                (KORD_BREACH, first),
            ).fetchone())
        transfer = window.settings_page.transfer
        saved = transfer.read(transfer.create_backup())
        window.close()
        app.processEvents()

        window = open_window()
        self.assertEqual(window.mode.currentData(), KORD_BREACH)
        self.assertTrue(window.progress.get_state(KORD_BREACH, first)["completed"])
        self.assertEqual(window.progress.get_objective_progress(KORD_BREACH, first, "case"), 1)
        before = read_story_progress(window.pmc_page._profile_settings, KORD_BREACH)
        for mode in ("regular", "pve", SECOND):
            self.assertEqual(window.progress.get_quest_statuses(mode), {})
        transfer = window.settings_page.transfer
        transfer.reset_mode(KORD_BREACH)
        window._reload_transferred_progress()
        self.assertEqual(window.progress.get_state(KORD_BREACH, first)["status"], NOT_STARTED)
        self.assertEqual(window.progress.get_pinned_quests(KORD_BREACH), [])
        transfer.replace(saved)
        window._reload_transferred_progress()
        self.assertEqual(read_story_progress(window.pmc_page._profile_settings, KORD_BREACH), before)
        self.assertTrue(window.progress.get_state(KORD_BREACH, first)["pinned"])
