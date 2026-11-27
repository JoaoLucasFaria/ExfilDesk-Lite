"""Regression tests for Maps pins and the two Companion windows."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QCursor, QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from app.models.maps_catalog import MAPS
from app.ui.main_window import TarkovWikiLite
from tools.test_maps import write_builtin_fixture


class MapsCompanionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.profile = self.root / "sandbox"
        self.resources = self.root / "resources"
        write_builtin_fixture(self.resources, [
            ("customs", "Customs", "customs", "Overview", "PNG"),
            ("woods", "Woods", "woods", "Overview", "PNG"),
            ("reserve", "Reserve", "reserve", "Overview", "PNG"),
        ])
        self.enterContext(patch("app.models.builtin_maps.RESOURCE_DIR", self.resources))
        self.enterContext(patch("app.ui.main_window.CACHE_DIR", self.root / "cache"))
        self.enterContext(patch("app.ui.main_window.TarkovApi.get_json"))
        self.window = self.open_window()

    def open_window(self):
        window = TarkovWikiLite(sandbox_root=self.profile)
        window.show()
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        self.app.processEvents()
        return window

    def wait_for(self, check, timeout=6):
        deadline = monotonic() + timeout
        while monotonic() < deadline and not check():
            sleep(0.015)
            self.app.processEvents()
        self.assertTrue(check())

    def open_location(self, name):
        self.window.nav_buttons["maps"].click()
        tab = self.window.maps_tab
        self.assertIs(tab.currentWidget(), tab.catalog)
        tab.buttons[name].click()
        self.assertIs(tab.currentWidget(), self.window.maps_page)
        return self.window.maps_page

    def pin_three(self):
        for location in ("Customs", "Woods", "Reserve"):
            maps = self.open_location(location)
            self.assertEqual(maps.pin_button.text(), "Pin Map")
            maps.pin_button.click()
            self.assertEqual(maps.pin_button.text(), "Unpin Map")
            maps.back_button.click()

    def open_overlay(self):
        self.window.companion_preferences.save({
            "display_mode": "overlay", "overlay/panel_width": 320, "overlay/auto_hide_delay": 150,
        })
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.toggle()
        return overlay

    def test_catalog_ordered_pins_persist_and_import_removes_reference(self):
        maps = self.open_location("Customs")
        tab = self.window.maps_tab
        self.wait_for(maps.fit_button.isEnabled)
        maps.fullscreen_button.click()
        self.assertIsNotNone(maps._fullscreen)
        maps.back_button.click()
        self.assertIsNone(maps._fullscreen)
        self.assertIs(tab.currentWidget(), tab.catalog)
        self.assertEqual(tuple(tab.buttons), tuple(MAPS))
        self.assertEqual(len(tab.buttons), 13)
        maps = self.open_location("Customs")
        maps.pin_button.click()
        self.assertEqual(len(maps.pins.keys()), 1)
        self.assertIn("Pinned", tab.buttons["Customs"].accessibleDescription())
        self.assertEqual(maps.pin_button.text(), "Unpin Map")
        maps.pin_button.click()
        self.assertEqual(maps.pins.keys(), [])
        self.assertNotIn("Pinned", tab.buttons["Customs"].accessibleDescription())
        self.assertEqual(maps.pin_button.text(), "Pin Map")
        maps.back_button.click()
        self.pin_three()

        maps = self.open_location("Customs")
        maps.edition.setCurrentIndex(1)
        source = self.root / "Indoor.png"
        Image.new("RGB", (7200, 4200), "green").save(source)
        with patch("app.ui.maps_page.QFileDialog.getOpenFileName", return_value=(str(source), "")), patch(
            "app.ui.maps_page.QMessageBox.question", return_value=QMessageBox.StandardButton.No,
        ):
            maps.add_button.click()
        self.wait_for(maps.add_button.isEnabled)
        self.assertTrue(maps.fit_button.isEnabled())
        imported = maps.images.currentData().path
        maps.pin_button.click()
        keys = maps.pins.keys()
        self.assertEqual([key[0] for key in keys], ["Customs", "Woods", "Reserve", "Customs"])
        self.assertNotEqual(keys[0][1], keys[-1][1])
        self.assertIn("2 images", tab.buttons["Customs"].accessibleDescription())
        self.window.settings.sync()
        reopened = self.open_window()
        self.assertEqual(reopened.maps_page.pins.keys(), keys)
        reopened.close()

        self.window.open_companion_mode()
        companion = self.window.companion_window
        page = companion.maps_page
        companion.categories.setCurrentIndex(2)
        page._open_item(page.list.item(3))
        self.wait_for(lambda: not page.item.pixmap().isNull())
        self.assertLessEqual(page.item.pixmap().width(), 5600)
        self.assertAlmostEqual(page.scene.sceneRect().width(), 7200)
        self.assertIn("Dorms", page.title.text())
        with patch("app.ui.maps_page.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes):
            maps.remove_button.click()
        self.assertFalse(imported.exists())
        self.assertTrue(source.exists())
        self.assertEqual(maps.pins.keys(), keys[:3])
        self.assertEqual(page.list.count(), 3)

    def test_companion_tabs_missing_image_header_and_second_screen_close(self):
        self.window.open_companion_mode()
        second = self.window.companion_window
        self.assertFalse(second.categories.isTabVisible(2))
        self.pin_three()
        self.assertTrue(second.categories.isTabVisible(2))
        second.resize(second.minimumSize())
        second.categories.setCurrentIndex(2)
        second.maps_page._open_item(second.maps_page.list.item(1))
        self.wait_for(lambda: not second.maps_page.item.pixmap().isNull())
        self.assertIn("Woods", second.maps_page.title.text())
        self.assertEqual(second.quests_button.visibleRegion().boundingRect(), second.quests_button.rect())
        QApplication.sendEvent(second, QEvent(QEvent.Type.Leave))
        self.assertTrue(second.isVisible())
        self.assertEqual(second.categories.currentIndex(), 2)
        second.quests_button.click()
        self.assertEqual(second.categories.currentIndex(), 0)
        second.categories.setCurrentIndex(2)
        second.showMinimized()
        self.app.processEvents()
        self.assertEqual(second.categories.currentIndex(), 0)
        second.showNormal()
        second.categories.setCurrentIndex(2)
        second.close()
        second.show()
        self.assertEqual(second.categories.currentIndex(), 0)
        second.categories.setCurrentIndex(2)

        keys = self.window.maps_page.pins.keys()
        self.window.maps_page.pins.resolve(keys[1]).path.unlink()
        second.maps_page.refresh()
        self.assertIn("unavailable", second.maps_page.list.item(1).text())
        second.maps_page._open_item(second.maps_page.list.item(1))
        self.assertIn("unavailable", second.maps_page.status.text())
        for key in keys:
            self.window.maps_page.pins.discard(key)
        self.assertFalse(second.categories.isTabVisible(2))
        self.assertEqual(second.categories.currentIndex(), 0)

    def test_overlay_maps_zoom_pan_and_existing_collapse_paths(self):
        self.pin_three()
        overlay = self.open_overlay()
        overlay.categories.setCurrentIndex(2)
        page = overlay.maps_page
        screen = Mock()
        screen.name.return_value = "Compact"
        screen.availableGeometry.return_value = QRect(0, 0, 900, 440)
        overlay.options.update(monitor="Compact", panel_height=45, vertical_position=82)
        with patch.object(QApplication, "screens", return_value=[screen]):
            overlay.reposition()
            self.app.processEvents()
            anchor = overlay.tab.mapToGlobal(QPoint())
            for index, location in enumerate(("Customs", "Woods", "Reserve")):
                page._open_item(page.list.item(index))
                self.wait_for(lambda: not page.item.pixmap().isNull())
                self.assertIn(location, page.title.text())
                self.assertEqual(overlay.tab.mapToGlobal(QPoint()), anchor)
                self.assertEqual(overlay.state, "expanded")
                for control in (overlay.categories, overlay.quests_button):
                    self.assertEqual(control.visibleRegion().boundingRect(), control.rect())
                page.back.click()
            page._open_item(page.list.item(2))
            self.wait_for(lambda: not page.item.pixmap().isNull())
            viewport = page.view.viewport()
            point = viewport.rect().center()
            inside = viewport.mapToGlobal(point)
            with patch.object(QCursor, "pos", return_value=inside):
                initial = page.view.transform().m11()
                scrollbar = page.view.horizontalScrollBar()
                for _ in range(24):
                    if scrollbar.maximum() > 50:
                        break
                    wheel = QWheelEvent(QPointF(point), QPointF(inside), QPoint(), QPoint(0, 120),
                                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                        Qt.ScrollPhase.NoScrollPhase, False)
                    self.app.sendEvent(viewport, wheel)
                self.assertGreater(page.view.transform().m11(), initial)
                self.assertGreater(scrollbar.maximum(), 0, (viewport.size(), page.view.transform().m11()))
                scrollbar.setValue(scrollbar.maximum() // 2)
                before = scrollbar.value()
                target = point + QPoint(-35, 0)
                left = Qt.MouseButton.LeftButton
                no_button = Qt.MouseButton.NoButton
                for kind, position, button, buttons in (
                    (QEvent.Type.MouseButtonPress, point, left, left),
                    (QEvent.Type.MouseMove, target, no_button, left),
                    (QEvent.Type.MouseButtonRelease, target, left, no_button),
                ):
                    event = QMouseEvent(kind, QPointF(position), QPointF(viewport.mapToGlobal(position)),
                                        button, buttons, Qt.KeyboardModifier.NoModifier)
                    self.app.sendEvent(viewport, event)
                self.assertNotEqual(scrollbar.value(), before)
                self.assertFalse(overlay.collapse_timer.isActive())

            outside = overlay.geometry().bottomRight() + QPoint(70, 70)
            with patch.object(QCursor, "pos", return_value=outside):
                overlay.leaveEvent(QEvent(QEvent.Type.Leave))
                self.assertTrue(overlay.collapse_timer.isActive())
                self.assertEqual(overlay.collapse_timer.interval(), overlay.options["auto_hide_delay"])
                self.wait_for(lambda: overlay.state == "collapsed")
                overlay.toggle()
                self.app.processEvents()
                self.assertEqual(overlay.tab.mapToGlobal(QPoint()), anchor)
                self.assertEqual(overlay.categories.currentIndex(), 0)
                self.assertIs(overlay.pages.currentWidget(), overlay.scroll)
                overlay.categories.setCurrentIndex(2)
                self.assertEqual(page.list.count(), 3)
                click = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(2, 2), QPointF(outside),
                                    Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                    Qt.KeyboardModifier.NoModifier)
                self.app.sendEvent(self.window, click)
                self.assertEqual(overlay.state, "collapsed")
                overlay.toggle()
                self.app.processEvents()
                self.assertEqual(overlay.tab.mapToGlobal(QPoint()), anchor)
                self.assertEqual(overlay.categories.currentIndex(), 0)
