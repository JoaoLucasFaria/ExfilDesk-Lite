"""First-run behavior with temporary profiles and the protected SQLite runner."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QPoint, QRect, QSettings
from PySide6.QtWidgets import QApplication, QFrame, QMessageBox, QPushButton

from app.models.quest_status import ACTIVE, COMPLETED
from app.services.pmc_onboarding import onboarding_state
from app.services.pmc_profile_settings import profile_snapshot
from app.services.progress_manager import ProgressManager
from app.services.progress_transfer import ProgressTransfer, TABLES
from app.ui import main_window
from app.ui.main_window import TarkovWikiLite
from app.ui.onboarding_page import OnboardingPage


class OnboardingTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.installation = self.root / "installation"
        self.enterContext(patch("app.ui.main_window.APP_DIR", self.installation))
        self.enterContext(patch("app.ui.main_window.CACHE_DIR", self.root / "cache"))
        self.network = self.enterContext(patch("app.ui.main_window.TarkovApi.get_json"))
        self.enterContext(patch("app.ui.main_window.user_data_root",
                                side_effect=lambda: self.root / "user-data" / main_window.APP_DIR.name))

    def open_window(self, **kwargs):
        window = TarkovWikiLite(**kwargs)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def settings_for(self, root):
        return QSettings(str(root / "config" / "preferences.ini"), QSettings.Format.IniFormat)

    def assert_setup(self, window):
        self.assertIs(window.stack.currentWidget(), window.onboarding_page)
        self.assertEqual(onboarding_state(window.progress, window.settings), (True, None))
        return window.onboarding_page

    def test_home_summary_follows_recorded_profile_and_game_mode(self):
        window = self.open_window(sandbox_root=self.root / "sandbox")
        window.pmc_page.faction_combo.setCurrentText("BEAR")
        window.pmc_page.level_spin.setValue(24)
        window.progress.set_quest_status("regular", "active-quest", ACTIVE)
        window.progress.set_quest_status("regular", "completed-quest", COMPLETED)
        window.progress.set_quest_status("pve", "pve-quest", COMPLETED)

        window.open_page("home")
        window.resize(window.minimumSize())
        window.show()
        self.app.processEvents()
        viewport = window.home_page.viewport()
        for button in window.home_page.findChildren(QPushButton):
            if button.isVisible():
                self.assertTrue(viewport.rect().contains(button.mapTo(viewport, button.rect().bottomRight())))
        self.assertEqual(window.windowTitle(), "ExfilDesk · LITE [SANDBOX]")
        self.assertIn("PvP  ·  BEAR  ·  Level 24", window.home_pmc_identity.text())
        self.assertIn("1 active", window.home_pmc_progress.text())
        self.assertIn("1 completed", window.home_pmc_progress.text())

        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertIn("PvE  ·  USEC  ·  Level 1", window.home_pmc_identity.text())
        self.assertIn("0 active", window.home_pmc_progress.text())
        self.assertIn("1 completed", window.home_pmc_progress.text())

        open_pmc = next(button for button in window.home_page.findChildren(QPushButton)
                        if button.text() == "Open My PMC")
        open_pmc.click()
        self.assertIs(window.stack.currentWidget(), window.pmc_page)

    def test_layout_centers_wide_and_keeps_fields_and_actions_accessible(self):
        window = self.open_window()
        window.show()
        page = self.assert_setup(window)
        for width, height in ((1120, 720), (850, 550)):
            with self.subTest(window=(width, height)):
                window.resize(width, height)
                self.app.processEvents()
                card = page.findChild(QFrame, "OnboardingCard")
                self.assertGreaterEqual(card.width(), 520)
                self.assertLessEqual(card.width(), 580)
                center = card.mapTo(page.viewport(), card.rect().center())
                self.assertLessEqual(abs(center.x() - page.viewport().rect().center().x()), 2)
                if height == 720:
                    self.assertLessEqual(abs(center.y() - page.viewport().rect().center().y()), 2)
                self._assert_fields_fit(page, 460)

        compact = OnboardingPage(window.progress, window.settings, page.transfer, lambda mode: None)
        compact.setStyleSheet(window.styleSheet())
        self.addCleanup(compact.close)
        for width, height in ((420, 460), (360, 350)):
            with self.subTest(viewport=(width, height)):
                compact.resize(width, height)
                compact.show()
                self.app.processEvents()
                self.assertGreater(compact.verticalScrollBar().maximum(), 0)
                self._assert_fields_fit(compact, 250)

    def _assert_fields_fit(self, page, minimum_width):
        self.assertEqual(page.horizontalScrollBar().maximum(), 0)
        fields = (page.profile_name, page.faction, page.mode, page.start_button, page.import_button)
        self.assertEqual(len({field.width() for field in fields}), 1)
        for field in fields:
            self.assertGreaterEqual(field.width(), minimum_width)
            self.assertGreaterEqual(field.height(), 34)
            page.ensureWidgetVisible(field, 0, 0)
            self.app.processEvents()
            bounds = QRect(field.mapTo(page.viewport(), QPoint()), field.size())
            self.assertTrue(page.viewport().rect().contains(bounds), bounds)

    def test_first_run_initializes_only_chosen_mode_and_reopens(self):
        for faction, mode in (("USEC", "regular"), ("BEAR", "pve")):
            with self.subTest(faction=faction, mode=mode):
                root = self.root / mode
                with patch("app.ui.main_window.APP_DIR", root):
                    first = self.open_window()
                    page = self.assert_setup(first)
                    self.assertFalse(first.nav_buttons["my_pmc"].isEnabled())
                    page.faction.setCurrentText(faction)
                    page.mode.setCurrentIndex(page.mode.findData(mode))
                    if mode == "pve":
                        page.profile_name.setText("New Bear")
                    page.start_button.click()
                    self.assertEqual(first.stack.currentIndex(), first.page_ids["home"])
                    self.assertTrue(first.nav_buttons["my_pmc"].isEnabled())
                    self.assertEqual(first.mode.currentData(), mode)
                    self.assertEqual(first.pmc_page.active_mode_label.text(), {"regular": "PvP", "pve": "PvE"}[mode])
                    self.assertEqual(first.pmc_page.level_spin.value(), 1)
                    self.assertEqual(first.pmc_page.faction_combo.currentText(), faction)
                    self.assertEqual(first.pmc_page.name_edit.text(), "New Bear" if mode == "pve" else "")
                    self.assertEqual(first.pmc_page._configured_traders(), {})
                    with closing(first.progress._connect()) as connection:
                        self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                        for table in TABLES:
                            self.assertFalse(connection.execute(f"SELECT 1 FROM {table}").fetchone())
                        self.assertEqual(set(profile_snapshot(connection, None)), {
                            f"pmc/{mode}/{key}" for key in ("name", "faction", "level", "ll_semantics_version")
                        })
                    first.close()
                    reopened = self.open_window()
                    self.assertFalse(hasattr(reopened, "onboarding_page"))
                    self.assertEqual(reopened.mode.currentData(), mode)
                    self.assertEqual(reopened.pmc_page.faction_combo.currentText(), faction)
                    reopened.pmc_page.level_spin.setValue(5)
                    reopened.close()
                    again = self.open_window()
                    self.assertEqual(again.pmc_page.level_spin.value(), 5)
                    again.close()
        self.network.assert_not_called()

    def test_existing_empty_configured_and_populated_profiles_are_protected(self):
        for variant in ("empty database", "settings only", "progress"):
            with self.subTest(variant=variant):
                root = self.root / variant
                if variant != "settings only":
                    progress = ProgressManager(root / "data" / "progress.db")
                settings = self.settings_for(root)
                if variant != "empty database":
                    settings.setValue("companion/preferences/panel_width", 512)
                    settings.setValue("pmc/regular/level", 1)
                    settings.setValue("pmc/regular/faction", "BEAR")
                    settings.setValue("pmc/regular/ll_semantics_version", 2)
                    settings.sync()
                if variant == "progress":
                    progress.set_quest_status("pve", "quest", COMPLETED)
                with patch("app.ui.main_window.APP_DIR", root):
                    window = self.open_window()
                    self.assertFalse(hasattr(window, "onboarding_page"))
                    self.assertEqual(window.stack.currentIndex(), window.page_ids["home"])
                    self.assertEqual(onboarding_state(window.progress, window.settings), (False, None))
                    if variant != "empty database":
                        self.assertEqual(window.settings.value("companion/preferences/panel_width", type=int), 512)
                        self.assertEqual(window.pmc_page.faction_combo.currentText(), "BEAR")
                    if variant == "progress":
                        self.assertEqual(window.progress.get_quest_statuses("pve"), {"quest": COMPLETED})

    def test_interruption_and_save_failure_keep_setup_pending(self):
        initial = self.open_window()
        self.assert_setup(initial).profile_name.setText("Unsaved draft")
        initial.close()
        resumed = self.open_window()
        page = self.assert_setup(resumed)
        self.assertEqual(page.profile_name.text(), "")
        with patch("app.services.pmc_onboarding.finish_onboarding", side_effect=sqlite3.OperationalError("disk full")):
            page.start_button.click()
        self.assertIn("disk full", page.message.text())
        self.assert_setup(resumed)
        with closing(resumed.progress._connect()) as connection:
            self.assertIsNone(profile_snapshot(connection, None))
        resumed.close()
        self.assert_setup(self.open_window())

    def test_progress_added_after_detection_prevents_initialization(self):
        first = self.open_window()
        page = self.assert_setup(first)
        first.progress.set_quest_status("pve", "existing quest", COMPLETED)
        page.start_button.click()
        self.assertIn("no longer pending", page.message.text())
        with closing(first.progress._connect()) as connection:
            self.assertIsNone(profile_snapshot(connection, None))
        first.close()
        reopened = self.open_window()
        self.assertFalse(hasattr(reopened, "onboarding_page"))
        self.assertEqual(reopened.progress.get_quest_statuses("pve"), {"existing quest": COMPLETED})

    def test_import_cancellation_invalid_file_and_success(self):
        seed = self.root / "export-source"
        progress = ProgressManager(seed / "data" / "progress.db")
        progress.set_quest_status("pve", "copied quest", COMPLETED)
        source_settings = self.settings_for(seed)
        for key, value in (("name", "Transferred"), ("level", 23), ("faction", "BEAR"), ("ll_semantics_version", 2)):
            source_settings.setValue(f"pmc/pve/{key}", value)
        package = self.root / "portable.json"
        ProgressTransfer(progress, source_settings, seed / "backups").export(package)
        bad = self.root / "broken.json"
        bad.write_text("broken", encoding="utf-8")

        window = self.open_window()
        page = self.assert_setup(window)
        page.mode.setCurrentIndex(page.mode.findData("pve"))
        page.profile_name.setText("Unused default")
        for path, answer in (("", QMessageBox.StandardButton.Yes),
                             (str(bad), QMessageBox.StandardButton.Yes),
                             (str(package), QMessageBox.StandardButton.Cancel)):
            with patch("app.ui.settings_page.QFileDialog.getOpenFileName", return_value=(path, "")), patch(
                "app.ui.settings_page.QMessageBox.question", return_value=answer,
            ) as confirm:
                page.import_button.click()
                if path != str(package):
                    confirm.assert_not_called()
            self.assert_setup(window)
            self.assertEqual(window.progress.get_quest_statuses("pve"), {})
        self.assertFalse(page.transfer.backup_directory.exists())

        with patch("app.ui.settings_page.QFileDialog.getOpenFileName", return_value=(str(package), "")), patch(
            "app.ui.settings_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes,
        ):
            with patch.object(page.transfer, "_backup", side_effect=OSError("backup unavailable")):
                page.import_button.click()
            self.assertIn("backup unavailable", page.message.text())
            self.assert_setup(window)
            page.import_button.click()
        self.assertEqual(window.stack.currentIndex(), window.page_ids["home"])
        self.assertEqual(window.pmc_page.name_edit.text(), "Transferred")
        self.assertEqual(window.pmc_page.level_spin.value(), 23)
        self.assertEqual(window.pmc_page.faction_combo.currentText(), "BEAR")
        self.assertEqual(window.progress.get_quest_statuses("pve"), {"copied quest": COMPLETED})
        self.assertEqual(len(list(page.transfer.backup_directory.glob("*.json"))), 1)
        window.close()
        reopened = self.open_window()
        self.assertEqual(onboarding_state(reopened.progress, reopened.settings), (False, "pve"))

    def test_sandbox_default_and_explicit_preview_stay_isolated(self):
        standard = self.open_window(sandbox_root=self.root / "standard")
        self.assertEqual(standard.stack.currentIndex(), standard.page_ids["my_pmc"])
        self.assertFalse(hasattr(standard, "onboarding_page"))
        preview = self.open_window(sandbox_root=self.root / "preview", onboarding_preview=True)
        self.assert_setup(preview).start_button.click()
        self.assertFalse(self.installation.exists())
        self.assertEqual(onboarding_state(preview.progress, preview.settings), (False, "regular"))
