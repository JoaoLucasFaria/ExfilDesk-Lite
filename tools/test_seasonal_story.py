"""Coverage, persistence and Main Goals integration for Seasonal Story Quests."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.pmc_main_goals import GoalState
from app.models.seasonal_questline import seasonal_questline
from app.models.story_catalog import (
    CHAPTERS, KORD_BREACH, STORY_PROGRESS_FIELD, TOUR_COMPLETION,
    load_progress, seasonal_tour_progress, story_chapters,
)
from app.services.pmc_profile_settings import PMCProfileSettings
from app.ui.main_window import TarkovWikiLite
from tools.test_seasonal_pvp import SECOND, metadata


class SeasonalStoryTests(TestCase):
    def test_catalog_coverage_and_observed_completion_are_distinct(self):
        self.assertEqual(len(CHAPTERS), 10)
        self.assertEqual(sum(len(c.objectives) for c in CHAPTERS.values()), 128)
        for mode in ("regular", "pve"):
            self.assertIs(story_chapters(mode), CHAPTERS)
            self.assertTrue(story_chapters(mode)["falling-skies"].decisions)
        kord = story_chapters(KORD_BREACH)
        self.assertEqual(tuple(kord), tuple(CHAPTERS))
        self.assertTrue(all(not chapter.objectives and not chapter.decisions
                            for key, chapter in kord.items() if key != "tour"))
        self.assertEqual(len(kord["tour"].objectives), 17)
        self.assertFalse(kord["boreas"].objectives)
        self.assertFalse(kord["falling-skies"].decisions)
        self.assertFalse(story_chapters(SECOND)["tour"].objectives)
        self.assertIsNone(seasonal_questline(SECOND))
        self.assertEqual(seasonal_questline(KORD_BREACH).title, "Kord Breach")
        checks = {row.key for row in kord["tour"].objectives}
        self.assertEqual(seasonal_tour_progress(checks)[:4], (17, 17, False, True))
        self.assertEqual(seasonal_tour_progress(checks | {TOUR_COMPLETION})[:4], (17, 17, True, True))
        self.assertFalse(seasonal_tour_progress({"tour/intercom", "falling-skies/case"})[3])

    def test_profile_reopen_offline_main_goals_reset_and_restore(self):
        app = QApplication.instance() or QApplication([])
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))

        def make_window():
            window = TarkovWikiLite(sandbox_root=root)
            self.addCleanup(window.close)
            self.addCleanup(window.deleteLater)
            return window

        def set_mode(window, mode):
            window.mode.setCurrentIndex(window.mode.findData(mode))

        def story(page, chapter):
            page.story_chapter_combo.setCurrentIndex(page.story_chapter_combo.findData(chapter))
            return page.story_checklist

        def goal(page, mode):
            obs = page.progress.get_main_goals_selection(mode).observations
            return page._evaluate_main_goals(mode, obs)["escape_tarkov"]

        window = make_window()
        profile = PMCProfileSettings(window.progress, window.settings)
        def seed(mode, done, choices=None):
            profile.setValue(f"pmc/{mode}/{STORY_PROGRESS_FIELD}",
                             json.dumps({"done": done, "choices": choices or {}}))
            profile.sync()

        seed("regular", ["falling-skies/case"], {"falling-skies/case": "prapor"})
        seed("pve", ["tour/customs"])
        seed(KORD_BREACH, ["tour/intercom"], {"falling-skies/case": "keep"})
        window.pmc_page.reload_progress_profile()
        window.identify_season()
        api.call_args.args[1](metadata(KORD_BREACH), None)
        set_mode(window, KORD_BREACH)
        page = window.pmc_page
        checklist = story(page, "tour")
        self.assertIn("0/17", checklist.progress_caption.text())
        self.assertTrue(page.legacy_tour.isHidden())
        self.assertEqual(page.story_sections.tabText(1), "Kord Breach")
        self.assertEqual(goal(page, KORD_BREACH).stages[0].state, GoalState.UNKNOWN)
        window.progress.set_quest_status(KORD_BREACH, "ordinary-task", "completed")
        self.assertEqual(goal(page, KORD_BREACH).stages[0].state, GoalState.UNKNOWN)
        checklist._rows["tour/extract"][0].click()
        self.assertIn("1/17", checklist.progress_caption.text())
        self.assertIn("1/17", goal(page, KORD_BREACH).stages[0].reasons[0])
        checklist.confirm_tour.click()
        escape = goal(page, KORD_BREACH)
        self.assertEqual(escape.stages[0].state, GoalState.COMPLETED)
        self.assertEqual(escape.subtotals[0].met, 1)
        self.assertNotEqual(escape.state, GoalState.COMPLETED)
        self.assertFalse(escape.ending_routes)
        story(page, "falling-skies")
        self.assertEqual(checklist.progress_caption.text(), "No verified objectives to track.")
        self.assertFalse(checklist._rows)
        set_mode(window, "regular")
        self.assertIn("falling-skies/give-case", checklist._rows)
        self.assertNotIn("falling-skies/keep-case", checklist._rows)
        set_mode(window, "pve")
        story(page, "tour")
        self.assertTrue(checklist._rows["tour/customs"][0].isChecked())
        self.assertFalse(checklist._rows["tour/extract"][0].isChecked())
        set_mode(window, KORD_BREACH)
        window.close()
        app.processEvents()

        reopened = make_window()
        self.assertEqual(reopened.mode.currentData(), KORD_BREACH)
        page = reopened.pmc_page
        checklist = story(page, "tour")
        self.assertTrue(checklist._rows["tour/extract"][0].isChecked())
        self.assertTrue(checklist.confirm_tour.isChecked())
        transfer = reopened.settings_page.transfer
        backup = transfer.create_backup()
        self.assertIn(KORD_BREACH, transfer.read(backup)["seasonal_profiles"])
        transfer.reset_mode(KORD_BREACH)
        page.reload_progress_profile()
        self.assertFalse(checklist.confirm_tour.isChecked())
        self.assertFalse(checklist._rows["tour/extract"][0].isChecked())
        self.assertEqual(goal(page, KORD_BREACH).stages[0].state, GoalState.UNKNOWN)
        transfer.replace(transfer.read(backup))
        page.reload_progress_profile()
        self.assertTrue(checklist.confirm_tour.isChecked())
        reopened.identify_season()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            api.call_args.args[1](metadata(SECOND), None)
        self.assertEqual(reopened.mode.currentData(), SECOND)
        self.assertIn("coverage unknown", checklist.summary.text())
        self.assertFalse(checklist._rows)
        self.assertEqual(goal(page, SECOND).state, GoalState.UNKNOWN)
        current = PMCProfileSettings(reopened.progress, reopened.settings)
        current.setValue(f"pmc/{SECOND}/{STORY_PROGRESS_FIELD}",
                         json.dumps({"done": ["tour/lab"], "choices": {}}))
        current.sync()
        transfer.replace(transfer.read(backup))
        current.reload()
        value = lambda mode: load_progress(current.value(f"pmc/{mode}/{STORY_PROGRESS_FIELD}"))
        self.assertEqual(value(SECOND)[0], {"tour/lab"})
        self.assertEqual(value(KORD_BREACH), (
            {"tour/extract", "tour/intercom", TOUR_COMPLETION}, {"falling-skies/case": "keep"},
        ))
        self.assertEqual(value("regular")[1], {"falling-skies/case": "prapor"})
        self.assertEqual(value("pve")[0], {"tour/customs"})

    def test_overview_uses_story_next_step_after_edits_and_reopen(self):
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
        for mode in ("regular", "pve"):
            window.cache.save_tasks(mode, [{"id": "ordinary", "name": "Ordinary quest"}])
        window.identify_season()
        api.call_args.args[1](metadata(KORD_BREACH), None)
        window.mode.setCurrentIndex(window.mode.findData(KORD_BREACH))
        page = window.pmc_page
        checklist = page.story_checklist
        self.assertEqual(tuple(page.story_chapter_combo.itemData(index)
                               for index in range(page.story_chapter_combo.count())), tuple(CHAPTERS))
        self.assertIn("0/17", checklist.progress_caption.text())
        self.assertIn("Extract from the opening Ground Zero raid", page.next_steps_label.text())
        self.assertIn("Quest data unavailable", page.next_context.text())

        # Recompute with a side-task catalog too. Story uses its independent stored checklist.
        window.cache.save_tasks(KORD_BREACH, [{"id": "ordinary", "name": "Ordinary quest"}])
        page.refresh()
        objectives = story_chapters(KORD_BREACH)["tour"].objectives
        for objective in objectives[:14]:
            checklist._rows[objective.key][0].click()
        self.assertIn("14/17", checklist.progress_caption.text())
        self.assertIn("Inspect the management offices", checklist.next_caption.text())
        self.assertEqual(page.next_steps_label.text(), "Story / Tour: Inspect the management offices")
        self.assertIn("No eligible side quests identified.", page.next_context.text())
        obs = window.progress.get_main_goals_selection(KORD_BREACH).observations
        tour = page._evaluate_main_goals(KORD_BREACH, obs)["escape_tarkov"].stages[0]
        self.assertEqual(tour.state, GoalState.IN_PROGRESS)
        self.assertIn("14/17", tour.reasons[0])

        window.close()
        app.processEvents()
        reopened = open_window()
        self.assertEqual(reopened.mode.currentData(), KORD_BREACH)
        page = reopened.pmc_page
        checklist = page.story_checklist
        self.assertEqual(page.next_steps_label.text(), "Story / Tour: Inspect the management offices")
        for mode in ("regular", "pve"):
            reopened.mode.setCurrentIndex(reopened.mode.findData(mode))
            self.assertIn("Ground Zero tutorial:", page.next_steps_label.text())
            self.assertIn("No eligible side quests identified.", page.next_context.text())
        reopened.mode.setCurrentIndex(reopened.mode.findData(KORD_BREACH))
        self.assertIn("Inspect the management offices", page.next_steps_label.text())
        for objective in objectives[14:]:
            checklist._rows[objective.key][0].click()
        self.assertIn("17/17", checklist.progress_caption.text())
        self.assertIn("Coverage is partial. Confirm Tour completion in game.", page.next_steps_label.text())
        self.assertIn(checklist.next_caption.text(), page.next_steps_label.text())
        reopened.close()
        app.processEvents()
        awaiting_confirmation = open_window()
        page = awaiting_confirmation.pmc_page
        checklist = page.story_checklist
        self.assertIn("17/17", checklist.progress_caption.text())
        self.assertFalse(checklist.confirm_tour.isChecked())
        self.assertIn("Coverage is partial. Confirm Tour completion in game.", page.next_steps_label.text())
        obs = awaiting_confirmation.progress.get_main_goals_selection(KORD_BREACH).observations
        self.assertEqual(page._evaluate_main_goals(KORD_BREACH, obs)["escape_tarkov"].stages[0].state,
                         GoalState.IN_PROGRESS)
        checklist.confirm_tour.click()
        self.assertNotIn("Story / Tour", page.next_steps_label.text())
        self.assertIn("No eligible side quests identified.", page.next_steps_label.text())
        self.assertTrue(checklist.next_caption.isHidden())
        result = page._evaluate_main_goals(KORD_BREACH, obs)["escape_tarkov"]
        self.assertEqual(result.stages[0].state, GoalState.COMPLETED)
        self.assertNotEqual(result.state, GoalState.COMPLETED)
        awaiting_confirmation.close()
        app.processEvents()
        final = open_window()
        self.assertTrue(final.pmc_page.story_checklist.confirm_tour.isChecked())
        self.assertNotIn("Story / Tour", final.pmc_page.next_steps_label.text())
