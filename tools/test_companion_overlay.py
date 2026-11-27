"""Companion mode, read-only overlay, and Windows hotkey lifecycle tests."""

import ctypes
from ctypes import wintypes
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QEnterEvent, QMouseEvent, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QPushButton, QSpinBox, QWidget

from app.services.companion_hotkey import CompanionHotkey, HOTKEY_ID, WM_HOTKEY, hotkey_codes
from app.models.guide_catalog import QuestGuide
from app.ui.companion_overlay import overlay_geometry
from app.ui.main_window import TarkovWikiLite
from app.ui.guide_viewer import GuideDialog


class OverlayTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.enterContext(patch("app.ui.main_window.CACHE_DIR", self.root / "cache"))
        self.enterContext(patch("app.ui.main_window.TarkovApi.get_json"))

    def open_window(self):
        window = TarkovWikiLite(sandbox_root=self.root)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        return window

    def test_display_mode_and_placement_persist_separately(self):
        window = self.open_window()
        window.open_companion_mode()
        second = window.companion_window
        self.addCleanup(second.close)
        page = window.settings_page
        fields = page.controls
        fields["panel_width"].setValue(490)
        page.save_button.click()
        window.open_companion_mode()
        self.assertEqual(second.width(), 490)
        fields["display_mode"].setCurrentIndex(fields["display_mode"].findData("overlay"))
        self.assertEqual(fields["position"].currentData(), "left")
        self.assertEqual(fields["vertical_position"].value(), 50)
        fields["panel_width"].setValue(360)
        fields["open_on_hover"].setChecked(True)
        fields["hover_delay"].setValue(740)
        page.save_button.click()
        window.open_companion_mode()
        overlay = window.overlay_window
        self.assertFalse(second.isVisible())
        self.assertTrue(overlay.isVisible())
        self.assertEqual(overlay.options["panel_width"], 360)
        self.assertTrue(overlay.options["open_on_hover"])
        self.assertEqual(overlay.options["hover_delay"], 740)
        self.assertIsNone(overlay.parent())
        self.assertTrue(overlay.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)

        reopened = self.open_window()
        self.assertEqual(reopened.companion_preferences.load()["display_mode"], "overlay")
        self.assertEqual(reopened.companion_preferences.window_options()["panel_width"], 490)
        self.assertEqual(reopened.companion_preferences.overlay_options()["panel_width"], 360)
        fields["display_mode"].setCurrentIndex(fields["display_mode"].findData("second_screen"))
        self.assertEqual(fields["panel_width"].value(), 490)
        page.save_button.click()
        window.open_companion_mode()
        self.assertFalse(overlay.isVisible())
        self.assertIs(window.companion_window, second)
        self.assertTrue(second.isVisible())

    def test_compact_handle_mirrors_and_excludes_empty_gutter(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay", "overlay/panel_width": 320,
                                           "overlay/panel_height": 30})
        window.open_companion_mode()
        overlay = window.overlay_window
        self.addCleanup(overlay.close)
        for side in ("left", "right"):
            with self.subTest(side=side):
                overlay.options["position"] = side
                overlay.reposition()
                self.app.processEvents()
                self.assertEqual(overlay.tab.size(), overlay.size())
                self.assertEqual(overlay.tab.points_right, side == "left")
                overlay.tab.click()
                self.app.processEvents()
                self.assertEqual((overlay.tab.width(), overlay.tab.height()), (34, 86))
                self.assertEqual(overlay.tab.points_right, side == "right")
                self.assertGreater(overlay.tab.y(), 0)
                self.assertLess(abs(overlay.rect().center().y() - overlay.tab.geometry().center().y()), 2)
                edge = 0 if side == "left" else overlay.width() - overlay.tab.width()
                self.assertEqual(overlay.tab.x(), edge)

                gutter = overlay.mapToGlobal(QPoint(edge + 16, 2))
                handle = overlay.tab.mapToGlobal(overlay.tab.rect().center())
                panel = overlay.panel.mapToGlobal(overlay.panel.rect().center())
                self.assertTrue(overlay.geometry().contains(gutter))
                self.assertFalse(overlay._contains_pointer(gutter))
                image = overlay.grab().toImage()
                self.assertEqual(image.pixelColor(QPoint(edge + 16, 2) * image.devicePixelRatio()).alpha(), 0)
                self.assertTrue(overlay._contains_pointer(handle))
                self.assertTrue(overlay._contains_pointer(panel))
                with patch("app.ui.companion_overlay.QCursor.pos", return_value=gutter) as cursor:
                    overlay.leaveEvent(QEvent(QEvent.Type.Leave))
                    self.assertTrue(overlay.collapse_timer.isActive())
                    cursor.return_value = handle
                    overlay.enterEvent(QEnterEvent(QPointF(), QPointF(), QPointF(handle)))
                    self.assertFalse(overlay.collapse_timer.isActive())
                overlay.tab.click()
                self.assertEqual(overlay.state, "collapsed")

    def test_handle_anchor_survives_content_height_and_ten_transitions(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay", "overlay/panel_width": 320})
        tasks = [
            {"id": str(i), "name": f"Quest {i}", "objectives": [
                {"description": "Long objective " * 35},
            ]}
            for i in range(3)
        ]
        window.cache.save_tasks("regular", tasks)
        for task in tasks:
            window.progress.set_pinned("regular", task["id"], True)
        window.open_companion_mode()
        overlay = window.overlay_window
        self.addCleanup(overlay.close)
        screen = Mock()
        screen.name.return_value = "Compact anchor fixture"
        area = QRect(-480, -180, 480, 280)
        screen.availableGeometry.return_value = area

        def position():
            self.app.processEvents()
            return overlay.tab.mapToGlobal(QPoint())

        with patch.object(QApplication, "screens", return_value=[screen]):
            overlay.options["monitor"] = screen.name()
            for side, vertical in (("left", 2), ("right", 85)):
                with self.subTest(side=side):
                    overlay.options.update(position=side, vertical_position=vertical, panel_height=30)
                    overlay.reposition()
                    anchor = position()
                    self.assertEqual(anchor.y(), area.top() + (area.height() - 86) * vertical // 100)
                    for _ in range(10):
                        overlay.tab.click()
                        self.assertEqual(overlay.categories.currentIndex(), 0)
                        self.assertEqual(position(), anchor)
                        overlay.tab.click()
                        self.assertEqual(position(), anchor)
                    overlay.tab.click()
                    titles = [button for button in overlay.scroll.widget().findChildren(QPushButton)
                              if button.property("quest_id")]
                    self.assertEqual(len(titles), 3)
                    titles[0].click()
                    self.assertEqual(position(), anchor)
                    overlay.show_items()
                    self.assertEqual(position(), anchor)
                    overlay.options["panel_height"] = 70
                    overlay.reposition()
                    self.assertEqual(position(), anchor)
                    overlay.tab.click()
                    self.assertEqual(position(), anchor)
                    overlay.tab.click()
                    self.assertEqual(overlay.categories.currentIndex(), 0)
                    self.assertEqual(position(), anchor)
                    overlay.tab.click()

    def test_quest_progress_and_translucent_scroll_surfaces(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay", "background_opacity": 35})
        window.cache.save_tasks("regular", [{
            "id": "fixture", "name": "Pinned quest",
            "objectives": [{"id": "delivery", "description": "Collect markers.", "count": 3}],
        }])
        window.progress.set_pinned("regular", "fixture", True)
        window.progress.set_quest_status("regular", "fixture", "active")
        window.progress.set_objective_progress("regular", "fixture", "delivery", 1)

        window.open_companion_mode()
        overlay = window.overlay_window
        self.addCleanup(overlay.close)
        overlay.toggle()
        content = overlay.scroll.widget()
        self.assertFalse(content.autoFillBackground())
        self.assertFalse(overlay.scroll.viewport().autoFillBackground())
        title = next(button for button in content.findChildren(QPushButton) if button.property("quest_id"))
        labels = content.findChildren(QLabel)
        self.assertTrue(any(label.text() == "Active" and label.isVisible() for label in labels))
        title.click()
        self.assertTrue(any(label.text() == "Collect markers.  ·  1/3" and label.isVisible() for label in labels))
        self.assertFalse(overlay.quick.widget().autoFillBackground())

        point = content.mapTo(overlay, QPoint(content.width() // 2, content.height() - 8))
        image = overlay.grab().toImage()
        point *= image.devicePixelRatio()
        self.assertLess(image.pixelColor(point).alpha(), 255)

    def test_quests_states_and_gallery_offline(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay"})
        window.open_companion_mode()
        overlay = window.overlay_window
        self.assertEqual((overlay.width(), overlay.height()), (34, 86))
        overlay.tab.click()
        self.assertIn("No pinned quests", overlay.scroll.widget().findChild(QLabel).text())
        rows = [
            {"id": "one", "name": "Pinned quest", "objectives": {"a": {"description": "<Objective>"}}},
            {"id": "two", "name": "Incomplete quest", "objectives": [None, {"count": 2}]},
            {"id": "three", "name": "Unpinned quest"},
        ]
        window.cache.save_tasks("regular", rows)
        for key in ("one", "two", "missing"):
            window.progress.set_pinned("regular", key, True)
        overlay.refresh()
        content = overlay.scroll.widget()
        titles = {button.property("quest_id"): button for button in content.findChildren(QPushButton)
                  if button.property("quest_id")}
        self.assertEqual(set(titles), {"one", "two"})
        objective = next(label for label in content.findChildren(QLabel) if label.text() == "<Objective>")
        missing = next(label for label in content.findChildren(QLabel) if label.text() == "Objective text unavailable.")
        self.assertFalse(objective.isVisible())
        self.assertFalse(missing.isVisible())
        titles["one"].click()
        self.assertTrue(objective.isVisible())
        self.assertFalse(missing.isVisible())
        titles["two"].click()
        self.assertTrue(missing.isVisible())
        titles["one"].click()
        self.assertFalse(objective.isVisible())
        self.assertTrue(missing.isVisible())
        self.assertFalse(overlay.findChildren(QSpinBox))

        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.white)
        path = self.root / "cached.png"
        self.assertTrue(pixmap.save(str(path)))
        images = [{"title": title, "description": "", "url": title} for title in ("First", "Second")]
        for image in images:
            image["url"] = "https://static.wikia.nocookie.net/" + image["url"]
        window.guide_images.cache_dir.mkdir(exist_ok=True)
        cached = window.guide_images.cache_dir / (sha256(images[0]["url"].encode()).hexdigest() + ".img")
        cached.write_bytes(path.read_bytes())
        with (
            patch.object(overlay, "_guide_lookup",
                  side_effect=lambda task: QuestGuide(tuple(images) if task["id"] == "one" else ())),
            patch.object(window.guide_images.network, "get", side_effect=AssertionError("offline access")),
        ):
            overlay.refresh()
            buttons = overlay.scroll.widget().findChildren(QPushButton)
            next(button for button in buttons if button.property("quest_id") == "one").click()
            next(button for button in buttons if button.text() == "Reference images").click()
        self.assertEqual(overlay.state, "images")
        self.assertFalse(overlay.gallery.image_item.pixmap().isNull())
        with patch.object(window.guide_images, "load", side_effect=lambda url, callback: callback(None, "Offline")):
            overlay.gallery.next_button.click()
            self.assertEqual(overlay.gallery.title.text(), "Second")
            self.assertIn("Offline", overlay.gallery.status.text())
            overlay.gallery.previous_button.click()
            self.assertEqual(overlay.gallery.title.text(), "First")
        overlay.back.click()
        self.assertEqual(overlay.state, "expanded")
        overlay.tab.click()
        self.app.processEvents()
        self.assertEqual(overlay.state, "collapsed")
        self.assertEqual((overlay.width(), overlay.height()), (34, 86))
        overlay.close()
        self.assertFalse(overlay.isVisible())
        window.open_companion_mode()
        self.assertIs(window.overlay_window, overlay)
        self.assertTrue(overlay.isVisible())

    def test_hover_expansion_can_be_pinned_or_retracted(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay", "open_on_hover": True, "hover_delay": 690})
        window.open_companion_mode()
        overlay = window.overlay_window
        event = Mock()
        # Use the actual Qt timer and state transitions while controlling the cursor in offscreen mode.
        with (
            patch("app.ui.companion_overlay.QWidget.enterEvent"),
            patch("app.ui.companion_overlay.QWidget.leaveEvent"),
            patch("app.ui.companion_overlay.QCursor.pos", return_value=QPoint(-9999, -9999)),
            patch("app.ui.companion_overlay.monotonic", return_value=10) as clock,
        ):
            overlay.enterEvent(event)
            self.assertEqual(overlay.expand_timer.interval(), 690)
            overlay.expand_timer.timeout.emit()
            self.assertTrue(overlay.hover_open)
            overlay.leaveEvent(event)
            self.assertTrue(overlay.collapse_timer.isActive())
            clock.return_value += 1
            overlay.collapse_timer.timeout.emit()
            self.assertEqual(overlay.state, "collapsed")
            overlay._expand_on_hover()
            overlay.tab.click()
            overlay.leaveEvent(event)
            self.assertEqual(overlay.state, "expanded")
            self.assertTrue(overlay.collapse_timer.isActive())
            clock.return_value += 1
            overlay.collapse_timer.timeout.emit()
            self.assertEqual(overlay.state, "collapsed")

    def test_auto_hide_reentry_and_old_timeouts_respect_the_latest_departure(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay"})
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.tab.click()
        leave = QEvent(QEvent.Type.Leave)
        with patch("app.ui.companion_overlay.QCursor.pos", return_value=QPoint(-9999, -9999)) as cursor, patch(
            "app.ui.companion_overlay.monotonic", return_value=10.0,
        ) as clock, patch.object(overlay, "collapse", wraps=overlay.collapse) as collapse:
            for index in range(3):
                clock.return_value = 10 + index * 0.5
                cursor.return_value = QPoint(-9999, -9999)
                overlay.leaveEvent(leave)
                self.assertEqual(overlay.collapse_timer.interval(), 1000)
                self.assertTrue(overlay.collapse_timer.isActive())
                clock.return_value += 0.2
                cursor.return_value = overlay.tab.mapToGlobal(overlay.tab.rect().center())
                overlay.enterEvent(QEnterEvent(QPointF(), QPointF(), QPointF()))
                self.assertFalse(overlay.collapse_timer.isActive())
                overlay.collapse_timer.timeout.emit()
                collapse.assert_not_called()
            cursor.return_value = QPoint(-9999, -9999)
            clock.return_value = 12.0
            overlay.leaveEvent(leave)
            clock.return_value = 12.7
            overlay.collapse_timer.timeout.emit()
            self.assertEqual(overlay.state, "expanded")
            clock.return_value = 13.1
            overlay.collapse_timer.timeout.emit()
            overlay.collapse_timer.timeout.emit()
            collapse.assert_called_once()
            self.assertEqual(overlay.state, "collapsed")

    def test_zero_delay_and_manual_collapse_and_switch_display(self):
        window = self.open_window()
        preferences = window.companion_preferences
        preferences.save({"display_mode": "overlay", "auto_hide_delay": 0})
        window.open_companion_mode()
        overlay = window.overlay_window
        with patch("app.ui.companion_overlay.QCursor.pos", return_value=QPoint(-9999, -9999)):
            overlay.tab.click()
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            self.assertEqual(overlay.collapse_timer.interval(), 0)
            overlay.collapse_timer.timeout.emit()
            self.assertEqual(overlay.state, "collapsed")
            overlay.options["auto_hide_delay"] = 1000
            overlay.tab.click()
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            overlay.tab.click()
            self.assertEqual(overlay.state, "collapsed")
            self.assertFalse(overlay.collapse_timer.isActive())
            overlay.tab.click()
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            preferences.save({"display_mode": "second_screen"})
            window.open_companion_mode()
            self.assertTrue(window.companion_window.isVisible())
            self.assertFalse(overlay.collapse_timer.isActive())
            overlay.collapse_timer.timeout.emit()
            self.assertTrue(window.companion_window.isVisible())

    def test_owned_auxiliary_window_and_same_app_outside_click(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay"})
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.tab.click()
        auxiliary = QWidget(overlay, Qt.WindowType.Tool)
        auxiliary.setGeometry(20, 20, 100, 100)
        auxiliary.show()
        self.addCleanup(auxiliary.close)
        with patch("app.ui.companion_overlay.QCursor.pos", return_value=auxiliary.frameGeometry().center()) as cursor:
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            self.assertFalse(overlay.collapse_timer.isActive())
            cursor.return_value = QPoint(-9999, -9999)
            auxiliary.hide()
            self.assertTrue(overlay.collapse_timer.isActive())
            outside = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(), QPointF(), QPointF(cursor.return_value),
                                  Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                  Qt.KeyboardModifier.NoModifier)
            self.assertFalse(overlay.eventFilter(window, outside))
            self.assertEqual(overlay.state, "collapsed")
            self.assertFalse(overlay.collapse_timer.isActive())

    def test_geometry_with_negative_origin_and_small_display(self):
        area = QRect(-1400, -200, 800, 600)
        options = {"position": "right", "vertical_position": 100, "panel_width": 900}
        for state in ("collapsed", "expanded", "images"):
            bounds = overlay_geometry(area, options, state)
            self.assertTrue(area.contains(bounds))
            self.assertEqual(bounds.right(), area.right())
            self.assertEqual(bounds.bottom(), area.bottom())

    def test_drag_moves_and_snaps_across_monitors_without_opening(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay", "panel_width": 490})
        window.open_companion_mode()
        overlay = window.overlay_window
        first, second = Mock(), Mock()
        first.name.return_value, second.name.return_value = "Primary", "Secondary"
        for screen, area in ((first, QRect(0, 0, 900, 700)), (second, QRect(-800, 0, 800, 600))):
            screen.geometry.return_value = area
            screen.availableGeometry.return_value = area

        def send(action, x, y, button, buttons):
            event = QMouseEvent(action, QPointF(12, 25), QPointF(x, y), button, buttons,
                                Qt.KeyboardModifier.NoModifier)
            self.app.sendEvent(overlay.tab, event)

        def drag(x, y):
            start = overlay.geometry().topLeft()
            send(QEvent.Type.MouseButtonPress, start.x() + 12, start.y() + 25,
                 Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
            send(QEvent.Type.MouseMove, x, y, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton)
            send(QEvent.Type.MouseButtonRelease, x, y, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)

        with patch.object(QApplication, "screens", return_value=[first, second]):
            drag(-10, 470)
            self.assertEqual(overlay.state, "collapsed")
            self.assertEqual(overlay.geometry().right(), -1)
            self.assertEqual(overlay.options["monitor"], "Secondary")
            self.assertEqual(overlay.options["position"], "right")
            drag(-790, 120)
            self.assertEqual(overlay.geometry().left(), -800)
            self.assertEqual(overlay.options["position"], "left")
            self.assertEqual(window.companion_preferences.overlay_options()["vertical_position"], 18)
            self.app.processEvents()
            anchor = overlay.tab.mapToGlobal(QPoint())
            overlay.tab.click()
            self.app.processEvents()
            self.assertEqual(overlay.tab.mapToGlobal(QPoint()), anchor)
            overlay.tab.click()
            overlay.close()
            reopened = self.open_window()
            reopened.open_companion_mode()
            self.addCleanup(reopened.overlay_window.close)
            self.app.processEvents()
            self.assertEqual(reopened.overlay_window.tab.mapToGlobal(QPoint()), anchor)
        self.assertEqual(window.companion_preferences.window_options()["panel_width"], 490)
        self.assertEqual(window.settings_page._placements["overlay"]["monitor"], "Secondary")

    def test_quick_settings_scroll_cap_exit_and_settings_sync(self):
        window = self.open_window()
        page = window.settings_page
        mode = page.controls["display_mode"]
        mode.setCurrentIndex(mode.findData("overlay"))
        page.save_button.click()
        tasks = [{"id": str(i), "name": f"Quest {i}"} for i in range(50)]
        window.cache.save_tasks("regular", tasks)
        for task in tasks:
            window.progress.set_pinned("regular", task["id"], True)
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.tab.click()
        self.app.processEvents()
        self.assertGreater(overlay.scroll.verticalScrollBar().maximum(), 0)
        overlay.gear.click()
        self.assertEqual(overlay.state, "quick")
        overlay.quick_sliders["panel_width"].setValue(380)
        overlay.quick_sliders["background_opacity"].setValue(40)
        overlay.quick_sliders["panel_height"].setValue(35)
        overlay._apply_quick_settings()
        self.assertEqual(page.controls["panel_width"].value(), 380)
        self.assertEqual(page.controls["background_opacity"].value(), 40)
        self.assertEqual(overlay.width(), 380)
        self.assertEqual(overlay.height(), overlay.screen().availableGeometry().height() * 35 // 100)
        page.save_button.click()
        self.assertEqual(window.companion_preferences.overlay_options()["panel_width"], 380)
        self.assertEqual(window.companion_preferences.overlay_options()["background_opacity"], 40)
        page.controls["panel_width"].setValue(400)
        page.save_button.click()
        overlay.quick_sliders["background_opacity"].setValue(45)
        overlay._apply_quick_settings()
        self.assertEqual(overlay.width(), 400)
        self.assertEqual(page.controls["background_opacity"].value(), 45)
        self.assertEqual(overlay.exit_button.text(), "Exit Companion")
        self.app.processEvents()
        self.assertGreater(overlay.exit_button.mapTo(overlay, overlay.exit_button.rect().topLeft()).y(),
                           overlay.pages.mapTo(overlay, overlay.pages.rect().topLeft()).y())
        with patch.object(overlay.hotkey, "close") as close:
            overlay.exit_button.click()
            close.assert_called_once()
        self.assertFalse(overlay.isVisible())
        window.open_companion_mode()
        self.assertEqual(overlay.options["panel_height"], 35)
        self.assertEqual(overlay.options["background_opacity"], 45)
        self.assertEqual(overlay.options["panel_width"], 400)

    def test_gallery_background_controls_content_and_persistence(self):
        window = self.open_window()
        settings = window.settings_page
        mode = settings.controls["display_mode"]
        mode.setCurrentIndex(mode.findData("overlay"))
        settings.controls["background_opacity"].setValue(65)
        self.assertEqual(settings.controls["gallery_background_opacity"].value(), 45)
        settings.controls["gallery_background_opacity"].setValue(35)
        settings.save_button.click()
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.tab.click()
        self.assertEqual(overlay._background_alpha(), 165)
        overlay.gear.click()
        overlay.quick_sliders["gallery_background_opacity"].setValue(30)
        self.assertEqual(overlay._background_alpha(), 76)
        overlay._apply_quick_settings()
        self.assertEqual(settings.controls["gallery_background_opacity"].value(), 30)
        overlay.back.click()
        self.assertEqual(overlay._background_alpha(), 165)

        image = QPixmap(32, 64)
        image.fill(Qt.GlobalColor.white)
        path = self.root / "opaque.png"
        self.assertTrue(image.save(str(path)))
        with patch.object(window.guide_images, "load", side_effect=lambda url, callback: callback(path, None)):
            overlay.show_images("Quest", [{"title": "Picture", "description": "", "url": "fixture"}])
        self.app.processEvents()
        self.assertEqual(overlay._background_alpha(), 76)
        button_right = overlay.back.mapTo(overlay.panel, overlay.back.rect().topRight()).x()
        self.assertGreater(button_right, overlay.panel.width() - 15)
        self.assertEqual(overlay.windowOpacity(), 1.0)
        self.assertEqual(overlay.gallery.image_item.pixmap().toImage().pixelColor(0, 0).alpha(), 255)
        viewer = overlay.gallery.viewer
        self.assertFalse(viewer.viewport().autoFillBackground())
        point = viewer.viewport().mapTo(overlay, QPoint(6, 6))
        self.assertEqual(overlay.grab().toImage().pixelColor(point).alpha(), 76)
        control = overlay.gallery.next_button
        point = control.mapTo(overlay, QPoint(6, control.height() // 2))
        self.assertGreater(overlay.grab().toImage().pixelColor(point).alpha(), 76)
        cursor = overlay.back.mapToGlobal(overlay.back.rect().center())
        with patch("app.ui.companion_overlay.QCursor.pos", return_value=cursor):
            overlay.back.click()
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            overlay._collapse_on_leave()
            self.assertEqual(overlay.state, "expanded")
        with patch.object(window.guide_images, "load"):
            second_screen = GuideDialog("Quest", [{"title": "Image", "description": "", "url": "fixture"}],
                                        window.guide_images)
        second_screen.show()
        self.app.processEvents()
        viewport = second_screen.gallery.viewer.viewport()
        point = viewport.mapTo(second_screen, QPoint(6, 6))
        self.assertEqual(second_screen.grab().toImage().pixelColor(point).alpha(), 255)
        second_screen.close()
        reopened = self.open_window()
        self.assertEqual(reopened.companion_preferences.overlay_options()["gallery_background_opacity"], 30)

    def test_compact_gallery_scrolls_to_objective_without_moving_controls(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay", "overlay/panel_height": 30})
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.tab.click()
        with patch.object(window.guide_images, "load"):
            overlay.show_images("Quest", [{"url": "fixture", "description": "Follow the covered walkway. " * 80,
                                           "objective_id": "Reach the side entrance"}])
        self.app.processEvents()
        gallery = overlay.gallery
        self.assertEqual(overlay.height(), overlay.screen().availableGeometry().height() * 30 // 100)
        scrollbar = gallery.scroll.verticalScrollBar()
        self.assertGreater(scrollbar.maximum(), 0)
        previous_position = gallery.previous_button.mapTo(overlay, QPoint())
        scrollbar.setValue(scrollbar.maximum())
        self.app.processEvents()
        viewport = gallery.scroll.viewport()
        self.assertTrue(viewport.rect().contains(gallery.objective.mapTo(viewport, gallery.objective.rect().center())))
        self.assertEqual(gallery.previous_button.mapTo(overlay, QPoint()), previous_position)

    def test_cursor_departure_guards_interactions_and_retracts_each_panel(self):
        window = self.open_window()
        window.companion_preferences.save({"display_mode": "overlay"})
        window.open_companion_mode()
        overlay = window.overlay_window
        exterior = QPoint(-9999, -9999)
        popup = QMenu(overlay)
        with patch("app.ui.companion_overlay.QCursor.pos", return_value=exterior), patch(
            "app.ui.companion_overlay.QApplication.activePopupWidget", return_value=popup,
        ):
            overlay.tab.click()
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            overlay._collapse_on_leave()
            self.assertEqual(overlay.state, "expanded")
        for state in ("expanded", "quick", "images"):
            with self.subTest(state=state):
                overlay.show_objectives()
                if state == "quick":
                    overlay.gear.click()
                if state == "images":
                    with patch.object(window.guide_images, "load"):
                        overlay.show_images("Quest", [{"title": "Image", "description": "", "url": "offline"}])
                watched = overlay.quick if state == "quick" else overlay.pages.currentWidget()
                with patch("app.ui.companion_overlay.QCursor.pos", return_value=overlay.geometry().center()):
                    overlay.leaveEvent(QEvent(QEvent.Type.Leave))
                    overlay._collapse_on_leave()
                    self.assertEqual(overlay.state, state)
                with patch("app.ui.companion_overlay.QCursor.pos", return_value=exterior), patch(
                    "app.ui.companion_overlay.monotonic", return_value=100,
                ) as clock:
                    overlay.eventFilter(watched, QEvent(QEvent.Type.MouseButtonPress))
                    overlay._collapse_on_leave()
                    self.assertEqual(overlay.state, state)
                    overlay.eventFilter(watched, QEvent(QEvent.Type.MouseButtonRelease))
                    clock.return_value += 1.1
                    overlay._collapse_on_leave()
                    self.assertEqual(overlay.state, "collapsed")
                    self.assertTrue(overlay.isVisible())

    def test_hotkey_registration_conflict_and_cleanup(self):
        self.assertIsNone(hotkey_codes("Tab"))
        self.assertIsNone(hotkey_codes("Ctrl+Tab"))
        self.assertEqual(hotkey_codes("Ctrl+Shift+F11"), (0x4006, 0x7A))
        app = Mock()
        app.platformName.return_value = "windows"
        toggle = Mock()
        binding = CompanionHotkey(app, toggle)
        user32 = Mock()
        user32.RegisterHotKey.side_effect = [False, True]
        with patch("app.services.companion_hotkey.sys.platform", "win32"), patch(
            "app.services.companion_hotkey.ctypes.WinDLL", return_value=user32, create=True,
        ):
            self.assertIn("unavailable", binding.register("Ctrl+Shift+F11"))
            app.installNativeEventFilter.assert_not_called()
            self.assertEqual(binding.register("Ctrl+Shift+F11"), "")
            app.installNativeEventFilter.assert_called_once_with(binding)
            message = wintypes.MSG()
            message.message, message.wParam = WM_HOTKEY, HOTKEY_ID
            self.assertEqual(binding.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(message)), (True, 0))
            toggle.assert_called_once()
            self.assertEqual(binding.register(""), "")
        user32.UnregisterHotKey.assert_called_once_with(None, HOTKEY_ID)
        app.removeNativeEventFilter.assert_called_once_with(binding)
