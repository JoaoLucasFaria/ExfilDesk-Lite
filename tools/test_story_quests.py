"""Story catalog, legacy gates and mode-specific checklist integration."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QComboBox

from app.models.pmc_story_gates import BOREAS_C1_HANDOFF, story_blockers
from app.models.pmc_visibility import STORY_CHAPTERS
from app.models.story_catalog import (
    C1_OBJECTIVE, CHAPTERS, active_objectives, load_catalog, load_progress, next_objective,
)
from app.services.progress_transfer import ProgressTransfer
from app.ui.main_window import TarkovWikiLite


class StoryCatalogTests(TestCase):
    def test_ten_chapters_order_and_prerequisite(self):
        self.assertEqual({entry.title for entry in CHAPTERS.values()}, set(STORY_CHAPTERS))
        self.assertTrue(all(chapter.objectives and chapter.sources and chapter.gaps
                            for chapter in CHAPTERS.values()))
        falling = CHAPTERS["falling-skies"]
        self.assertEqual(next_objective(falling, set(), {}).key, "falling-skies/prapor-loyalty")
        self.assertEqual(next_objective(falling, {"falling-skies/prapor-loyalty"}, {}).key,
                         "falling-skies/prapor-plane")
        self.assertNotIn("falling-skies/keep-case", {obj.key for obj in active_objectives(falling, {})})
        self.assertIn("falling-skies/keep-case", {obj.key for obj in active_objectives(
            falling, {"falling-skies/case": "keep"})})

    def test_bad_catalog_and_missing_objectives(self):
        row = ("fixture", "Fixture", "Entry", "Source gap", [])
        chapter = load_catalog([row])["fixture"]
        self.assertEqual(chapter.coverage, "Objectives not verified")
        self.assertIsNone(next_objective(chapter, set(), {}))
        for objectives in (
            [("same", "A"), ("same", "B")],
            [("first", "A", "", "", "missing")],
            [("first", "A", "", "", "", "missing:unknown")],
        ):
            with self.subTest(objectives=objectives), self.assertRaises(ValueError):
                load_catalog([(*row[:4], objectives)])
        with self.assertRaises(ValueError):
            load_progress('{"done":["invalid"],"choices":{}}')


class StoryApplicationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.enterContext(patch("app.ui.main_window.CACHE_DIR", self.root / "cache"))
        self.enterContext(patch("app.ui.main_window.TarkovApi.get_json"))

    def open_window(self, name):
        window = TarkovWikiLite(sandbox_root=self.root / name)
        window.show()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_tour_and_boreas_legacy_records_are_never_expanded_into_objectives(self):
        window = self.open_window("legacy")
        pmc = window.pmc_page
        window.settings.setValue("pmc/regular/tour_stage", 7)
        window.settings.setValue(f"pmc/regular/story/{BOREAS_C1_HANDOFF}", True)
        window.settings.sync()
        pmc.reload_progress_profile()
        panel = pmc.story_checklist
        pmc.story_chapter_combo.setCurrentText("Tour")
        self.assertEqual(pmc.tour_combo.currentIndex(), 7)
        self.assertFalse(any(checkbox.isChecked() for checkbox, _ in panel._rows.values()))
        self.assertFalse(window.settings.contains("pmc/regular/story/checklist"))

        pmc.story_chapter_combo.setCurrentText("Boreas")
        self.assertTrue(panel._rows[C1_OBJECTIVE][0].isChecked())
        self.assertEqual(sum(checkbox.isChecked() for checkbox, _ in panel._rows.values()), 1)
        task = "69ce1cfb298a6529b30d712b"
        self.assertEqual(story_blockers(task, pmc._story_flags()), ())
        panel._rows[C1_OBJECTIVE][0].click()
        self.assertTrue(story_blockers(task, pmc._story_flags()))
        self.assertFalse(window.settings.value(f"pmc/regular/story/{BOREAS_C1_HANDOFF}", type=bool))
        self.assertEqual(window.settings.value("pmc/regular/tour_stage", type=int), 7)

    def test_branch_history_reopen_mode_isolation_and_portable_restore(self):
        window = self.open_window("source")
        pmc = window.pmc_page
        panel = pmc.story_checklist
        pmc.story_chapter_combo.setCurrentText("Falling Skies")
        self.assertFalse(panel._rows["falling-skies/prapor-plane"][0].isEnabled())
        panel._rows["falling-skies/prapor-loyalty"][0].click()
        self.assertTrue(panel._rows["falling-skies/prapor-plane"][0].isEnabled())
        panel._rows["falling-skies/prapor-loyalty"][0].click()
        self.assertFalse(panel._rows["falling-skies/prapor-plane"][0].isEnabled())
        panel._rows["falling-skies/case"][0].click()

        def choose(value):
            box = next(widget for widget in panel.findChildren(QComboBox)
                       if widget.findData(value) != -1 and widget.parent() is not None)
            # Old branch widgets are deleted after the content switches.
            box.setCurrentIndex(box.findData(value))
            self.app.processEvents()

        choose("keep")
        panel._rows["falling-skies/keep-case"][0].click()
        choose("prapor")
        self.assertNotIn("falling-skies/keep-case", panel._rows)
        pmc.story_chapter_combo.setCurrentText("Boreas")
        self.assertIn("boreas/fluid", panel._rows)
        self.assertNotIn("boreas/filters", panel._rows)
        pmc.story_chapter_combo.setCurrentText("Falling Skies")
        self.app.processEvents()
        choose("keep")
        self.assertTrue(panel._rows["falling-skies/keep-case"][0].isChecked())

        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertFalse(panel._rows["falling-skies/case"][0].isChecked())
        self.assertNotIn("falling-skies/keep-case", panel._rows)
        window.mode.setCurrentIndex(window.mode.findData("regular"))
        self.assertTrue(panel._rows["falling-skies/keep-case"][0].isChecked())

        source = ProgressTransfer(window.progress, window.settings, self.root / "backups")
        exported = self.root / "campaign.json"
        source.export(exported)
        reopened = self.open_window("source")
        reopened.pmc_page.story_chapter_combo.setCurrentText("Falling Skies")
        self.assertTrue(reopened.pmc_page.story_checklist._rows["falling-skies/keep-case"][0].isChecked())

        restored = self.open_window("restored")
        transfer = ProgressTransfer(restored.progress, restored.settings, self.root / "restore-backups")
        transfer.replace(source.read(exported))
        restored.pmc_page.reload_progress_profile()
        restored.pmc_page.story_chapter_combo.setCurrentText("Falling Skies")
        self.assertTrue(restored.pmc_page.story_checklist._rows["falling-skies/keep-case"][0].isChecked())

    def test_story_layout_at_minimum_and_maximized(self):
        window = self.open_window("sizes")
        pmc = window.pmc_page
        pmc.sections.setCurrentIndex(2)
        pmc.story_chapter_combo.setCurrentText("The Ticket")
        for maximized in (False, True):
            if maximized:
                window.showMaximized()
            else:
                window.resize(window.minimumSize())
            self.app.processEvents()
            tab = pmc.sections.currentWidget()
            self.assertEqual(tab.horizontalScrollBar().maximum(), 0)
            self.assertTrue(pmc.story_chapter_combo.isVisible())
            self.assertTrue(pmc.story_checklist.references.isVisible())
