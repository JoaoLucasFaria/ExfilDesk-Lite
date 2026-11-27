"""Exercise quest actions through the shared desktop UI and isolated profiles."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt, QTimerEvent
from PySide6.QtGui import QCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from app.models.pmc_availability import QuestEvaluation
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED
from app.ui.main_window import TarkovWikiLite
from app.ui.quest_completion_button import QuestCompletionButton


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
        active = self.pmc._tables["Available"]
        self.pmc.tabs.setCurrentWidget(active)
        active.selectRow(0)
        self.assertEqual(self.pmc._selected_quest_id, FIRST)

    def open_window(self):
        window = TarkovWikiLite(sandbox_root=self.profile)
        self.addCleanup(self.close_window, window)
        return window

    @staticmethod
    def close_window(window):
        companion = getattr(window, "companion_window", None)
        if companion is not None:
            companion.close()
        window.close()
        for widget in (companion, getattr(window, "overlay_window", None), window):
            if widget is not None:
                widget.deleteLater()
                QCoreApplication.sendPostedEvents(widget, QEvent.Type.DeferredDelete)

    def home_action(self, text, quest_id=FIRST):
        panel = self.window.home_card_panels[quest_id]
        return next(button for button in panel.findChildren(QPushButton) if button.text() == text)

    def companion_text(self):
        companion = self.window.companion_window
        return " ".join(label.text() for label in companion.scroll.widget().findChildren(QLabel))

    def test_quests_pin_and_home_unpin_update_tasks_without_rebuilding_the_list(self):
        item = self.pmc._tables["Available"].item(0, 0)
        self.window.pin_button.click()
        self.assertEqual(self.pmc.task_pin_button.text(), "Unpin Quest")
        self.window.open_page("home")
        self.window.home_card_buttons[FIRST][0].click()
        self.home_action("Unpin").click()
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertIsNone(self.window.home_expanded_quest_id)
        self.assertFalse(self.window.pin_button.isChecked())
        self.assertEqual(self.pmc.task_pin_button.text(), "Pin Quest")
        self.assertIs(self.pmc._tables["Available"].item(0, 0), item)
        self.assertEqual(self.window.progress.get_state("regular", FIRST)["status"], ACTIVE)

    def test_tasks_pin_unpin_updates_home_quests_and_open_companion(self):
        self.window.open_companion_mode()
        tab = self.pmc.tabs.currentWidget()
        self.pmc.search.setText("First")
        self.pmc.task_pin_button.click()
        self.assertIn(FIRST, self.window.home_card_panels)
        self.assertTrue(self.window.pin_button.isChecked())
        self.assertIn("First Quest", self.companion_text())
        self.pmc.task_pin_button.click()
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertFalse(self.window.pin_button.isChecked())
        self.assertIn("No pinned quests", self.companion_text())
        self.assertIs(self.pmc.tabs.currentWidget(), tab)
        self.assertEqual(self.pmc._selected_quest_id, FIRST)
        self.assertEqual(self.pmc.search.text(), "First")
        self.assertEqual(self.window.progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

    def test_home_completion_hides_pin_and_preserves_objectives_and_reversal(self):
        self.pmc.task_pin_button.click()
        self.window.open_page("home")
        self.window.open_companion_mode()
        self.window.home_card_buttons[FIRST][0].click()
        self.home_action("Mark Completed").click()
        self.assertIsNone(self.window.home_expanded_quest_id)
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertEqual(self.window.home_pins_info.text(), "0 pinned quests - PvP")
        self.assertTrue(self.window.pin_button.isChecked())
        self.assertEqual(self.pmc._tables["Available"].rowCount(), 0)
        self.assertEqual(self.pmc._tables["Completed"].item(0, 0).text(), "First Quest")
        self.assertNotIn("First Quest", self.companion_text())
        self.assertEqual(self.window.completed_button.text(), "Mark Incomplete")

        reopened = self.open_window()
        reopened.open_page("home")
        self.assertEqual(reopened.progress.get_state("regular", FIRST)["status"], COMPLETED)
        self.assertTrue(reopened.progress.get_state("regular", FIRST)["pinned"])
        self.assertNotIn(FIRST, reopened.home_card_panels)
        reopened.open_page("quests")
        reopened.quest_list.setCurrentRow(0)
        reopened.completed_button.click()
        self.assertIn(FIRST, reopened.home_card_panels)
        reopened.completed_button.click()
        self.assertEqual(reopened.progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

        self.window.completed_button.click()
        self.assertEqual(self.window.progress.get_state("regular", FIRST)["status"], NOT_STARTED)
        self.assertEqual(self.pmc._tables["Completed"].rowCount(), 0)
        self.assertEqual(self.home_action("Mark Completed").text(), "Mark Completed")
        self.assertIn("First Quest", self.companion_text())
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

    def open_display(self, display):
        self.window.companion_preferences.save({"display_mode": display})
        self.window.open_companion_mode()
        if display == "overlay":
            overlay = self.window.overlay_window
            overlay.show_objectives()
            title = next(button for button in overlay.scroll.widget().findChildren(QPushButton)
                         if button.property("quest_id") == FIRST)
            title.setChecked(True)
            return overlay
        return self.window.companion_window

    def completion_button(self, display):
        return display.scroll.widget().findChild(QuestCompletionButton)

    def click_deliberately(self, button, clock):
        clock.return_value += (self.app.doubleClickInterval() + 10) / 1000
        button.click()

    def assert_companion_completion(self, display):
        self.pmc.task_pin_button.click()
        companion = self.open_display(display)
        button = self.completion_button(companion)
        progress = self.window.progress
        with patch("app.ui.quest_completion_button.monotonic", return_value=100) as clock:
            with patch.object(progress, "complete_pinned_quest", wraps=progress.complete_pinned_quest) as save:
                button.click()
                self.assertEqual(button.text(), "Confirm Complete?")
                QTest.mouseDClick(button, Qt.MouseButton.LeftButton)
                button.click()
                self.assertEqual(progress.get_state("regular", FIRST)["status"], ACTIVE)
                save.assert_not_called()
                self.click_deliberately(button, clock)
                save.assert_called_once_with("regular", FIRST)
                self.assertEqual(progress.get_state("regular", FIRST)["status"], COMPLETED)
        self.assertTrue(progress.get_state("regular", FIRST)["pinned"])
        self.assertIsNone(self.completion_button(companion))
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertEqual(self.pmc._tables["Completed"].item(0, 0).text(), "First Quest")
        self.window.completed_button.click()
        self.assertIn(FIRST, self.window.home_card_panels)
        self.assertIsNotNone(self.completion_button(companion))
        self.assertEqual(progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

    def test_second_screen_two_step_completion(self):
        self.assert_companion_completion("window")

    def test_overlay_two_step_completion(self):
        self.assert_companion_completion("overlay")

    def test_confirmation_timeout_and_card_collapse_in_both_displays(self):
        self.pmc.task_pin_button.click()
        for display in ("window", "overlay"):
            with self.subTest(display=display), patch(
                "app.ui.quest_completion_button.monotonic", return_value=100,
            ) as clock:
                companion = self.open_display(display)
                button = self.completion_button(companion)
                button.click()
                self.assertEqual(button.text(), "Confirm Complete?")
                timer = button._timeout
                self.assertTrue(timer.isActive())
                self.assertTrue(timer.isSingleShot())
                self.assertEqual(timer.interval(), 6000)

                # Deliver the armed timer's Qt event without spinning a nested event loop.
                clock.return_value += 6
                QCoreApplication.sendEvent(timer, QTimerEvent(timer.timerId()))
                self.assertFalse(timer.isActive())
                self.assertEqual(button.text(), "Complete Task")

                # A late click must still cancel if the event loop has not delivered the timeout.
                button.click()
                clock.return_value += 6
                button.click()
                self.assertFalse(timer.isActive())
                self.assertEqual(button.text(), "Complete Task")

                button.click()
                if display == "overlay":
                    title = next(b for b in companion.scroll.widget().findChildren(QPushButton)
                                 if b.property("quest_id") == FIRST)
                else:
                    title = next(b for b in companion.scroll.widget().findChildren(QPushButton)
                                 if b.text().endswith("Hide"))
                title.click()
                self.assertFalse(button.isVisible())
                self.assertFalse(timer.isActive())
                self.assertEqual(button.text(), "Complete Task")
                title.click()
                button.click()
                companion.close()
                self.assertFalse(timer.isActive())
                reopened = self.open_display(display)
                self.assertEqual(self.completion_button(reopened).text(), "Complete Task")
        self.assertEqual(self.window.progress.get_state("regular", FIRST)["status"], ACTIVE)

    def test_overlay_auto_hide_mode_change_refresh_and_external_completion_cancel(self):
        self.pmc.task_pin_button.click()
        self.window.progress.set_pinned("pve", FIRST, True)
        overlay = self.open_display("overlay")
        button = self.completion_button(overlay)
        button.click()
        with patch.object(QCursor, "pos", return_value=overlay.geometry().bottomRight() + QPoint(100, 100)), patch(
            "app.ui.companion_overlay.monotonic", return_value=100,
        ) as clock:
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            clock.return_value += 1.1
            overlay._collapse_on_leave()
        self.assertEqual(overlay.state, "collapsed")
        self.assertEqual(button.text(), "Complete Task")

        overlay = self.open_display("overlay")
        button = self.completion_button(overlay)
        button.click()
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.assertEqual(self.completion_button(overlay).text(), "Complete Task")
        self.window.mode.setCurrentIndex(self.window.mode.findData("regular"))

        overlay = self.open_display("overlay")
        button = self.completion_button(overlay)
        button.click()
        overlay.refresh()
        self.assertEqual(self.completion_button(overlay).text(), "Complete Task")
        self.completion_button(overlay).click()
        self.window.completed_button.click()
        self.assertIsNone(self.completion_button(overlay))
        self.assertEqual(self.window.progress.get_state("pve", FIRST)["status"], NOT_STARTED)
        self.window.pin_button.click()
        self.window.completed_button.click()
        self.assertNotIn(FIRST, self.window.home_card_panels)
        self.assertIsNone(self.completion_button(overlay))

    def test_mypmc_status_updates_both_active_lists(self):
        self.pmc.task_pin_button.click()
        progress = self.window.progress
        for display in ("window", "overlay"):
            with self.subTest(display=display):
                companion = self.open_display(display)
                self.pmc._focus_quest(FIRST)
                self.pmc.status_buttons[COMPLETED].click()
                self.assertIs(self.pmc.tabs.currentWidget(), self.pmc._tables["Available"])
                self.assertIsNone(self.pmc._selected_quest_id)
                self.assertNotIn(FIRST, self.window.home_card_panels)
                self.assertIsNone(self.completion_button(companion))
                self.assertEqual(self.window.completed_button.text(), "Mark Incomplete")
                self.assertTrue(progress.get_state("regular", FIRST)["pinned"])
                self.assertEqual(progress.get_state("pve", FIRST)["status"], NOT_STARTED)
                self.pmc._focus_quest(FIRST)
                self.pmc.status_buttons[NOT_STARTED].click()
                self.assertIs(self.pmc.tabs.currentWidget(), self.pmc._tables["Completed"])
                self.assertEqual(self.pmc._tables["Completed"].rowCount(), 0)
                self.assertIsNone(self.pmc._selected_quest_id)
                self.assertIn(FIRST, self.window.home_card_panels)
                self.assertIsNotNone(self.completion_button(companion))
                progress.set_quest_status("regular", FIRST, ACTIVE)
                self.pmc.refresh()
        self.assertEqual(progress.get_objective_progress("regular", FIRST, OBJECTIVE), 2)

    def test_tasks_status_changes_preserve_available_filters_scroll_and_selection(self):
        self.pmc.sections.setCurrentIndex(1)
        self.window.show()
        progress = self.window.progress
        progress.set_quest_status("regular", FIRST, NOT_STARTED)
        tasks = self.window.cache.load_tasks("regular")
        tasks.extend({"id": f"{index:024x}", "name": f"Extra Quest {index}", "minPlayerLevel": 1}
                     for index in range(40, 90))
        tasks.append({"id": "nonmatching", "name": "Hidden by search", "minPlayerLevel": 1})
        tasks.append({"id": "different-trader", "name": "Filtered Quest", "minPlayerLevel": 1, "trader": "Prapor"})
        self.window.cache.save_tasks("regular", tasks)
        self.pmc._visible_ids.update(task["id"] for task in tasks)
        self.pmc.refresh()
        self.pmc.search.setText("Quest")
        self.pmc.trader_filter.setCurrentIndex(self.pmc.trader_filter.findData("__other__"))
        self.pmc.show_other_faction.setChecked(True)
        self.pmc.sort_combo.setCurrentIndex(self.pmc.sort_combo.findData("level"))
        table = self.pmc._tables["Available"]
        self.pmc.tabs.setCurrentWidget(table)
        self.app.processEvents()
        self.assertEqual(list(self.pmc._tables), ["Available", "Upcoming", "Completed", "Failed"])
        self.pmc._focus_quest(FIRST)
        row = table.currentRow()
        initial_label = table.item(row, 1).text()
        self.assertIn(initial_label, ("Likely", "Manual"))
        available_count = self.pmc.count_labels["potentially_available"].text()
        completed_count = self.pmc.count_labels["completed"].text()
        scrollbar = table.verticalScrollBar()
        scrollbar.setValue(5)
        self.pmc.status_buttons[ACTIVE].click()
        self.assertIs(self.pmc.tabs.currentWidget(), table)
        self.assertEqual(self.pmc._selected_quest_id, FIRST)
        self.assertEqual(table.currentRow(), row)
        self.assertEqual(table.item(row, 1).text(), "Active")
        self.assertEqual(scrollbar.value(), 5)
        self.assertEqual(self.pmc.count_labels["potentially_available"].text(), available_count)
        self.assertEqual(self.pmc.count_labels["completed"].text(), completed_count)
        self.assertEqual(progress.get_quest_statuses("regular"), {FIRST: ACTIVE})
        self.assertNotIn(FIRST, progress.get_completed_quest_ids("regular"))
        self.assertEqual(progress.get_quest_statuses("pve"), {})
        self.assertEqual(sum(
            entry.quest_id == FIRST for title in self.pmc._tables for entry in self.pmc._rows_for_tab(title)
        ), 1)
        for after, destination in ((COMPLETED, "Completed"), (FAILED, "Failed")):
            with self.subTest(status=after):
                progress.set_quest_status("regular", FIRST, NOT_STARTED)
                self.pmc.refresh()
                self.pmc._focus_quest(FIRST)
                self.assertIs(self.pmc.tabs.currentWidget(), table)
                original_rows = table.rowCount()
                self.assertEqual(original_rows, 52)
                scrollbar = table.verticalScrollBar()
                self.assertGreater(scrollbar.maximum(), 5)
                scrollbar.setValue(5)
                button = self.pmc.status_buttons[after]
                button.click()
                self.assertIs(self.pmc.tabs.currentWidget(), table)
                self.assertEqual(table.rowCount(), original_rows - 1)
                self.assertEqual(self.pmc._tables[destination].item(0, 0).text(), "First Quest")
                self.assertIsNone(self.pmc._selected_quest_id)
                self.assertFalse(table.selectedItems())
                self.assertIn("Select a quest", self.pmc.details.toPlainText())
                self.assertFalse(button.isEnabled())
                button.click()
                self.assertEqual(progress.get_quest_statuses("regular"), {FIRST: after})
                self.assertEqual(scrollbar.value(), 5)
        self.assertEqual(self.pmc.search.text(), "Quest")
        self.assertEqual(self.pmc.trader_filter.currentData(), "__other__")
        self.assertTrue(self.pmc.show_other_faction.isChecked())
        self.assertEqual(self.pmc.sort_combo.currentData(), "level")

    def test_task_header_sort_preserves_lanes_filters_selection_and_progress(self):
        pmc = self.pmc
        specs = (
            ("a", "alpha", "Prapor", "potentially_available", NOT_STARTED, "zulu note"),
            ("b", "Bravo", "Prapor", "potentially_available", NOT_STARTED, "alpha note"),
            ("c", "Charlie", "Therapist", "active", ACTIVE, ""),
            ("d", "delta", "Prapor", "active", ACTIVE, ""),
            ("e", "Echo", "Prapor", "potentially_available", NOT_STARTED, ""),
            ("f", "Foxtrot", None, "needs_review", NOT_STARTED, ""),
            ("g", "Golf", "Therapist", "upcoming", NOT_STARTED, ""),
            ("h", "Hotel", "Prapor", "completed", COMPLETED, ""),
            ("i", "India", "Prapor", "failed", FAILED, ""),
        )
        before = self.window.progress.get_quest_statuses("regular")
        for key, name, trader, state, recorded, note in specs:
            pmc.tasks_by_id[key] = {"id": key, "name": name, "trader": trader}
            pmc.evaluations[key] = QuestEvaluation(key, name, state, reasons=(note,) if note else (),
                                                  recorded_status=recorded)
        pmc.evaluations = {key: pmc.evaluations[key] for key, *_ in specs}
        pmc._visible_ids = {"e"}
        self.window.show()
        pmc.sections.setCurrentIndex(next(i for i in range(pmc.sections.count()) if pmc.sections.tabText(i) == "Tasks"))
        pmc._render_rows()
        self.app.processEvents()

        def displayed(table, column=0):
            return [table.item(row, column).text() for row in range(table.rowCount())]

        def click(table, column, direction):
            header = table.horizontalHeader()
            x = header.sectionViewportPosition(column) + header.sectionSize(column) // 2
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, header.height() // 2))
            self.assertEqual(header.sortIndicatorSection(), column)
            self.assertEqual(header.sortIndicatorOrder(), direction)

        table = pmc._tables["Available"]
        asc, desc = Qt.SortOrder.AscendingOrder, Qt.SortOrder.DescendingOrder
        table.setCurrentCell(1, 0)
        self.assertEqual(pmc._selected_quest_id, "b")
        click(table, 0, asc)
        self.assertEqual(displayed(table), ["alpha", "Bravo", "Charlie", "delta", "Echo"])
        click(table, 0, desc)
        self.assertEqual(displayed(table), ["Echo", "delta", "Charlie", "Bravo", "alpha"])
        self.assertEqual(pmc._selected_quest_id, "b")
        self.assertIn("Bravo", pmc.details.toPlainText())
        click(table, 1, asc)
        self.assertEqual(displayed(table, 1), ["Likely", "Likely", "Active", "Active", "Manual"])
        click(table, 1, desc)
        self.assertEqual(displayed(table), ["Charlie", "delta", "alpha", "Bravo", "Echo"])

        pmc.trader_filter.setCurrentIndex(pmc.trader_filter.findData("Prapor"))
        pmc.search.setText("a")
        click(table, 2, asc)
        self.assertEqual(displayed(table), ["delta", "Bravo", "alpha"])
        click(table, 2, desc)
        self.assertEqual(displayed(table), ["alpha", "Bravo", "delta"])
        pmc.search.clear()
        pmc.trader_filter.setCurrentIndex(0)
        click(table, 2, asc)
        self.assertEqual(displayed(table)[-1], "Charlie")
        for lane, labels in (("Upcoming", {"Verify", "Blocked"}), ("Completed", {"Completed"}), ("Failed", {"Failed"})):
            other = pmc._tables[lane]
            pmc.tabs.setCurrentWidget(other)
            self.assertEqual(other.horizontalHeader().sortIndicatorSection(), 2 if lane == "Upcoming" else 1)
            click(other, 1, asc if lane != "Completed" else desc)
            self.assertEqual(set(displayed(other, 1)), labels)
        self.assertEqual(self.window.progress.get_quest_statuses("regular"), before)
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        names = [name for lane in pmc._tables.values() for name in displayed(lane)]
        self.assertCountEqual(names, ["First Quest", "Second Quest"])
        self.assertEqual(pmc.sort_combo.currentData(), "status_asc")
        self.assertEqual(self.window.progress.get_quest_statuses("pve"), {})

    def test_stale_completion_rejects_unpinned_and_already_completed_rows(self):
        progress = self.window.progress
        self.assertFalse(progress.complete_pinned_quest("regular", FIRST))
        self.assertEqual(progress.get_state("regular", FIRST)["status"], ACTIVE)
        progress.set_pinned("regular", FIRST, True)
        self.assertTrue(progress.complete_pinned_quest("regular", FIRST))
        self.assertFalse(progress.complete_pinned_quest("regular", FIRST))
        self.assertEqual(progress.get_pinned_quests("regular"), [FIRST])
        self.assertEqual(progress.get_pinned_quests("regular", include_completed=False), [])
