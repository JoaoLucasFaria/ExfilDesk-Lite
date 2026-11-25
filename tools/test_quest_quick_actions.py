"""Exercise quest actions through the shared desktop UI and isolated profiles."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from app.models.quest_status import ACTIVE, COMPLETED, NOT_STARTED
from app.ui.main_window import TarkovWikiLite


FIRST = "1" * 24
SECOND = "2" * 24
OBJECTIVE = "3" * 24


class QuestQuickActionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.profile = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        self.window = self.open_window()
        for mode in ("regular", "pve"):
            self.window.cache.save_tasks(mode, [
                {"id": FIRST, "name": "First Quest", "minPlayerLevel": 1, "objectives": [
                    {"id": OBJECTIVE, "description": "Deliver items", "count": 5},
                ]},
                {"id": SECOND, "name": "Second Quest", "minPlayerLevel": 1},
            ])
        self.window.open_page("quests")
        self.window.quest_list.setCurrentRow(0)
        self.window.progress.set_quest_status("regular", FIRST, ACTIVE)
        self.window.progress.set_objective_progress("regular", FIRST, OBJECTIVE, 2)
        self.window.open_page("my_pmc")
        self.pmc = self.window.pmc_page
        active = self.pmc._tables["Active"]
        self.pmc.tabs.setCurrentWidget(active)
        active.selectRow(0)
        self.assertEqual(self.pmc._selected_quest_id, FIRST)

    def open_window(self):
        window = TarkovWikiLite(sandbox_root=self.profile)
        self.addCleanup(window.close)
        return window

    def home_action(self, text, quest_id=FIRST):
        panel = self.window.home_card_panels[quest_id]
        return next(button for button in panel.findChildren(QPushButton) if button.text() == text)

    def companion_text(self):
        companion = self.window.companion_window
        return " ".join(label.text() for label in companion.scroll.widget().findChildren(QLabel))

    def test_quests_pin_and_home_unpin_update_tasks_without_rebuilding_the_list(self):
        item = self.pmc._tables["Active"].item(0, 0)
        self.window.pin_button.click()
        self.assertEqual(self.pmc.task_pin_button.text(), "Unpin Quest")
        self.window.open_page("home")
        self.window.home_card_buttons[FIRST][0].click()
        self.home_action("Unpin").click()
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertIsNone(self.window.home_expanded_quest_id)
        self.assertFalse(self.window.pin_button.isChecked())
        self.assertEqual(self.pmc.task_pin_button.text(), "Pin Quest")
        self.assertIs(self.pmc._tables["Active"].item(0, 0), item)
        self.assertEqual(self.window.progress.get_state("regular", FIRST)["status"], ACTIVE)

    def test_tasks_pin_unpin_updates_home_quests_and_open_companion(self):
        self.window.open_companion_mode()
        self.pmc.search.setText("First")
        self.pmc.task_pin_button.click()
        self.assertIn(FIRST, self.window.home_card_panels)
        self.assertTrue(self.window.pin_button.isChecked())
        self.assertIn("First Quest", self.companion_text())
        self.pmc.task_pin_button.click()
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertFalse(self.window.pin_button.isChecked())
        self.assertIn("No pinned quests", self.companion_text())
        self.assertEqual(self.pmc.search.text(), "First")
        self.assertEqual(self.window.progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

    def test_home_completion_moves_task_and_preserves_card_objectives_and_reversal(self):
        self.pmc.task_pin_button.click()
        self.window.open_page("home")
        self.window.open_companion_mode()
        self.window.home_card_buttons[FIRST][0].click()
        self.home_action("Mark Completed").click()
        self.assertEqual(self.window.home_expanded_quest_id, FIRST)
        self.assertFalse(self.window.home_card_panels[FIRST].isHidden())
        self.assertIn("[DONE]", self.window.home_card_buttons[FIRST][0].text())
        self.assertNotIn("Mark Completed", [
            button.text() for button in self.window.home_card_panels[FIRST].findChildren(QPushButton)
        ])
        self.assertEqual(self.pmc._tables["Active"].rowCount(), 0)
        self.assertEqual(self.pmc._tables["Completed"].item(0, 0).text(), "First Quest")
        self.assertIn("QUEST COMPLETED", self.companion_text())
        self.assertEqual(self.window.completed_button.text(), "Mark Incomplete")

        reopened = self.open_window()
        reopened.open_page("home")
        self.assertEqual(reopened.progress.get_state("regular", FIRST)["status"], COMPLETED)
        self.assertIn(FIRST, reopened.home_card_panels)
        self.assertEqual(reopened.progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

        self.window.completed_button.click()
        self.assertEqual(self.window.progress.get_state("regular", FIRST)["status"], NOT_STARTED)
        self.assertEqual(self.pmc._tables["Completed"].rowCount(), 0)
        self.assertEqual(self.home_action("Mark Completed").text(), "Mark Completed")
        self.assertNotIn("QUEST COMPLETED", self.companion_text())
        self.assertEqual(self.window.progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

    def test_mode_switch_and_home_actions_leave_other_mode_pins_intact(self):
        self.pmc.task_pin_button.click()
        progress = self.window.progress
        progress.set_pinned("pve", FIRST, True)
        progress.set_pinned("pve", SECOND, True)
        self.window.open_companion_mode()
        self.window.open_page("home")
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.assertEqual(set(self.window.home_card_panels), {FIRST, SECOND})
        self.assertIn("Second Quest", self.companion_text())
        self.window.home_card_buttons[FIRST][0].click()
        self.home_action("Mark Completed").click()
        self.home_action("Unpin").click()
        self.assertEqual(set(self.window.home_card_panels), {SECOND})
        self.assertEqual(progress.get_state("pve", FIRST)["status"], COMPLETED)
        self.assertEqual(progress.get_state("regular", FIRST)["status"], ACTIVE)
        self.assertEqual(progress.get_pinned_quests("regular"), [FIRST])
        self.window.mode.setCurrentIndex(self.window.mode.findData("regular"))
        self.assertEqual(set(self.window.home_card_panels), {FIRST})
        self.assertNotIn("Second Quest", self.companion_text())

    def test_open_overlay_updates_pinned_cards_in_place(self):
        self.window.companion_preferences.save({"display_mode": "overlay"})
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.show_objectives()
        self.pmc.task_pin_button.click()
        self.assertIn(FIRST, [
            button.property("quest_id")
            for button in overlay.scroll.widget().findChildren(QPushButton)
        ])
        self.window.open_page("home")
        self.window.home_card_buttons[FIRST][0].click()
        self.home_action("Unpin").click()
        self.assertIn("No pinned quests", " ".join(
            label.text() for label in overlay.scroll.widget().findChildren(QLabel)
        ))
