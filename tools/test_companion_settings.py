"""Exercise Settings with the real navigation, temporary INIs, and guarded SQLite."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtCore import QRect, QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QGroupBox, QPushButton

from app.models.quest_status import ACTIVE, COMPLETED
from app.services.companion_preferences import CompanionPreferences, DEFAULTS, PREFIX
from app.ui.main_window import TarkovWikiLite


class CompanionSettingsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch("app.ui.main_window.TarkovApi.get_json"))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def ini(self):
        return QSettings(str(self.root / "config" / "preferences.ini"), QSettings.Format.IniFormat)

    def open_window(self):
        with patch("app.ui.main_window.CACHE_DIR", self.root / "cache"):
            window = TarkovWikiLite(sandbox_root=self.root)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window.show()
        window.nav_buttons["settings"].click()
        self.app.processEvents()
        self.assertIs(window.stack.currentWidget(), window.settings_page)
        return window

    def test_sidebar_opens_both_companion_modes_from_every_page(self):
        self.enterContext(patch("app.services.flea_market_prices.FleaMarketPrices.ensure"))
        window = self.open_window()
        action = window.findChild(QPushButton, "CompanionAction")
        self.assertFalse(action.isCheckable())
        self.assertFalse(any(
            button.text() == action.text() for button in window.home_page.findChildren(QPushButton)
        ))

        for display_mode, window_name in (
            ("second_screen", "companion_window"),
            ("overlay", "overlay_window"),
        ):
            window.settings.setValue(PREFIX + "display_mode", display_mode)
            action.click()
            companion = getattr(window, window_name)
            self.addCleanup(companion.deleteLater)
            self.addCleanup(companion.close)
            for page_id, button in window.nav_buttons.items():
                with self.subTest(display_mode=display_mode, page=page_id):
                    button.click()
                    page = window.stack.widget(window.page_ids[page_id])
                    self.assertIs(window.stack.currentWidget(), page)
                    action.click()
                    self.assertIs(window.stack.currentWidget(), page)
                    self.assertEqual(
                        [key for key, nav in window.nav_buttons.items() if nav.isChecked()],
                        [page_id],
                    )
                    self.assertIs(getattr(window, window_name), companion)
                    self.assertTrue(companion.isVisible())
                    self.assertEqual(window.companion_preferences.load()["display_mode"], display_mode)

    def test_defaults_and_invalid_values_use_safe_fallbacks(self):
        settings = self.ini()
        preferences = CompanionPreferences(settings)
        self.assertEqual(preferences.load(), DEFAULTS)
        self.assertEqual(preferences.window_options(), {})
        self.assertEqual(settings.allKeys(), [])
        invalid = {
            "display_mode": "anything",
            "monitor": "broken\nmonitor",
            "position": "center",
            "vertical_position": 101,
            "background_opacity": -5,
            "panel_width": 10_000,
            "open_on_hover": "maybe",
            "hover_delay": "3.5",
            "auto_hide_delay": "2501",
            "keyboard_shortcut": "not a shortcut",
        }
        for key, value in invalid.items():
            settings.setValue(PREFIX + key, value)
        settings.sync()
        self.assertEqual(CompanionPreferences(self.ini()).load(), DEFAULTS)
        self.assertEqual(preferences.window_options(), {})

    def test_save_and_reopen_preserve_legacy_preferences_and_both_modes(self):
        ini = self.ini()
        ini.setValue("companion/collapsed/regular", '["legacy-quest"]')
        ini.setValue("companion/hidden_maps/pve", '["other-quest"]')
        ini.setValue("pmc/pve/level", 37)
        ini.sync()
        window = self.open_window()
        window.open_companion_mode()
        companion = window.companion_window
        self.addCleanup(companion.close)
        companion.resize(508, 500)
        companion.close()
        legacy_geometry = ini.value("companion/geometry")
        self.assertTrue(legacy_geometry)
        window.progress.set_quest_status("regular", "quest", ACTIVE)
        window.progress.set_quest_status("pve", "quest", COMPLETED)
        db = self.root / "data" / "progress.db"
        before = db.read_bytes()

        page = window.settings_page
        self.assertEqual({box.title() for box in page.findChildren(QGroupBox)}, {
            "Companion Preferences", "Placement and Size", "Hover and Auto-hide", "Global Shortcut",
            "Panel and Gallery Opacity", "Guide References", "Data Management", "Export and Backup",
            "Recovery", "Cache Maintenance", "Reset PMC", "My PMC Data",
        })
        self.assertEqual(page.active_profile.text(), "Active profile | PvP")
        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertEqual(page.active_profile.text(), "Active profile | PvE")
        fields = page.controls
        fields["background_opacity"].setValue(64)
        page.save_button.click()
        self.assertEqual(window.companion_preferences.window_options(), {})
        window.open_companion_mode()
        self.assertEqual(companion.width(), 508)
        companion.close()
        fields["position"].setCurrentIndex(fields["position"].findData("left"))
        fields["vertical_position"].setValue(70)
        fields["panel_width"].setValue(480)
        fields["background_opacity"].setValue(64)
        fields["open_on_hover"].setChecked(True)
        fields["hover_delay"].setValue(550)
        fields["auto_hide_delay"].setCurrentIndex(fields["auto_hide_delay"].findData(1700))
        fields["keyboard_shortcut"].setKeySequence(QKeySequence("Ctrl+Shift+K"))
        page._select_monitor("Disconnected monitor")
        page.save_button.click()
        self.assertEqual(page.message.text(), "Preferences saved.")
        self.assertEqual(db.read_bytes(), before)
        self.assertEqual(ini.value("companion/geometry"), legacy_geometry)
        self.assertIn("panel_width=480", Path(ini.fileName()).read_text(encoding="utf-8"))
        window.close()

        reopened = self.open_window()
        expected = {
            "display_mode": "second_screen", "monitor": "Disconnected monitor",
            "position": "left", "vertical_position": 70, "panel_width": 480,
            "background_opacity": 64, "gallery_background_opacity": 45,
            "open_on_hover": True, "hover_delay": 550,
            "auto_hide_delay": 1700,
            "keyboard_shortcut": "Ctrl+Shift+K",
        }
        self.assertEqual(reopened.settings_page.saved, expected)
        self.assertEqual(reopened.settings_page.controls["auto_hide_delay"].currentText(), "1.7 s")
        self.assertEqual(reopened.companion_preferences.overlay_options()["auto_hide_delay"], 1700)
        self.assertEqual(reopened.settings_page.monitor.currentData(), expected["monitor"])
        self.assertEqual(reopened.settings.value("pmc/pve/level", type=int), 37)
        self.assertEqual(reopened.progress.get_state("regular", "quest")["status"], ACTIVE)
        self.assertEqual(reopened.progress.get_state("pve", "quest")["status"], COMPLETED)
        reopened.open_companion_mode()
        live = reopened.companion_window
        self.addCleanup(live.close)
        self.assertTrue(live.geometry_restored)
        self.assertEqual(live._collapsed_quests["regular"], {"legacy-quest"})
        self.assertEqual(live._hidden_previews["pve"], {"other-quest"})
        self.assertEqual(live.width(), 480)
        self.assertEqual(live.windowOpacity(), 1.0)
        area = live.screen().availableGeometry()
        frame = live.frameGeometry()
        self.assertEqual(frame.left(), area.left() + 12)
        self.assertEqual(frame.top(), area.top() + max(0, area.height() - frame.height()) * 70 // 100)

    def test_height_limit_shares_overlay_preference_across_modes(self):
        window = self.open_window()
        page = window.settings_page
        display = page.controls["display_mode"]
        height = page.controls["panel_height"]
        self.assertFalse(height.isEnabled())
        self.assertEqual(height.value(), 50)

        preferences = window.companion_preferences
        preferences.save({"overlay/panel_height": 55})
        page.reflect_overlay_changes({"overlay/panel_height": 55})
        self.assertEqual(height.value(), 55)
        display.setCurrentIndex(display.findData("overlay"))
        self.assertTrue(height.isEnabled())
        height.setValue(60)
        preferences.save({"overlay/panel_height": 56})
        page.reflect_overlay_changes({"overlay/panel_height": 56})
        self.assertEqual(height.value(), 60)

        display.setCurrentIndex(display.findData("second_screen"))
        page.save_button.click()
        self.assertEqual(preferences.overlay_options()["panel_height"], 60)
        self.assertIsNone(window.settings.value(PREFIX + "panel_height"))
        window.close()

        reopened = self.open_window()
        height = reopened.settings_page.controls["panel_height"]
        self.assertEqual(height.value(), 60)
        self.assertFalse(height.isEnabled())

    def test_named_monitor_is_used_when_available(self):
        window = self.open_window()
        window.open_companion_mode()
        companion = window.companion_window
        self.addCleanup(companion.close)
        screen = window.screen()
        other = Mock()
        other.name.return_value = "External monitor"
        area = QRect(35, 40, 650, 640)
        other.availableGeometry.return_value = area
        with patch.object(QApplication, "screens", return_value=[screen, other]):
            page = window.settings_page
            page._update_monitors()
            page.monitor.setCurrentIndex(page.monitor.findData(other.name()))
            page.save_button.click()
            window.open_companion_mode()
        other.availableGeometry.assert_called_once()
        self.assertEqual(companion.frameGeometry().top(), area.top())
        self.assertEqual(companion.frameGeometry().right(), area.right() - 12)
