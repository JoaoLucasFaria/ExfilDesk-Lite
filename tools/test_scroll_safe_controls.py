"""Exercise form wheel propagation through Qt's window-level event dispatch."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QGraphicsScene, QListWidget, QScrollArea, QTableWidget, QVBoxLayout, QWidget,
)

from app.models.seasonal_questline import KORD_BREACH
from app.ui.guide_viewer import ZoomView
from app.ui.main_window import TarkovWikiLite
from app.ui.maps_page import MapView
from app.ui.pmc_item_counts import CountSpinBox
from app.ui.scroll_safe_controls import ScrollSafeComboBox, ScrollSafeSlider, ScrollSafeSpinBox
from tools.test_seasonal_pvp import metadata


def wheel(widget, delta=-120, *, pixels=0, point=None):
    if point is None:
        point = widget.rect().center()
    window = widget.window()
    position = window.mapFromGlobal(widget.mapToGlobal(point))
    QTest.wheelEvent(window.windowHandle(), position, QPoint(0, delta), QPoint(0, pixels))
    QApplication.processEvents()


class ScrollSafeControlsTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def keep(self, widget):
        self.addCleanup(widget.deleteLater)
        self.addCleanup(widget.close)
        return widget

    def test_pmc_loyalty_and_level_scroll_without_saving_in_any_mode(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        window = self.keep(TarkovWikiLite(sandbox_root=root))
        window.identify_season()
        api.call_args.args[1](metadata(KORD_BREACH), None)
        window.resize(850, 550)
        window.show()
        page = window.pmc_page
        window.open_page(next(name for name, index in window.page_ids.items() if window.stack.widget(index) is page))
        area = page.overview
        self.assertIsInstance(area, QScrollArea)
        for mode, loyalty, level in (("regular", 1, 10), ("pve", 2, 20), (KORD_BREACH, 3, 30)):
            window.mode.setCurrentIndex(window.mode.findData(mode))
            for combo in page.trader_combos.values():
                combo.setCurrentIndex(combo.findData(loyalty))
            page.level_spin.setValue(level)
        window.settings.sync()
        ini = root / "config" / "preferences.ini"
        database = window.progress.database_path
        for mode, loyalty, level in (("regular", 1, 10), ("pve", 2, 20), (KORD_BREACH, 3, 30)):
            with self.subTest(mode=mode):
                window.mode.setCurrentIndex(window.mode.findData(mode))
                window.settings.sync()
                snapshot = ini.read_bytes(), database.read_bytes()
                for name, combo in page.trader_combos.items():
                    self.assertEqual(combo.currentData(), loyalty)
                    bar = area.verticalScrollBar()
                    combo.setFocus()
                    self.app.processEvents()
                    bar.setValue(0)
                    area.ensureWidgetVisible(combo, 0, 12)
                    before = bar.value()
                    wheel(combo, -120 if before < bar.maximum() else 120)
                    self.assertNotEqual(bar.value(), before, name)
                    if name == "Prapor":
                        self.assertGreater(bar.value(), before)
                    self.assertEqual(combo.currentData(), loyalty, name)

                page.level_spin.setFocus()
                self.app.processEvents()
                bar.setValue(0)
                area.ensureWidgetVisible(page.level_spin, 0, 12)
                before = bar.value()
                wheel(page.level_spin.lineEdit())
                self.assertGreater(bar.value(), before)
                self.assertEqual(page.level_spin.value(), level)
                window.settings.sync()
                self.assertEqual((ini.read_bytes(), database.read_bytes()), snapshot)

    def test_nested_forms_pass_fine_wheel_deltas_at_both_window_sizes(self):
        area = self.keep(QScrollArea())
        area.setWidgetResizable(True)
        outer = QWidget()
        outer.setMinimumHeight(3000)
        layout = QVBoxLayout(outer)
        nested = QWidget()
        form = QVBoxLayout(nested)
        combo = ScrollSafeComboBox()
        combo.addItems(["First", "Second", "Third"])
        combo.setCurrentIndex(1)
        spin = ScrollSafeSpinBox()
        count = CountSpinBox("Owned")
        slider = ScrollSafeSlider(Qt.Orientation.Horizontal)
        for number in (spin, count, slider):
            number.setValue(10)
        for field in (combo, spin, count, slider):
            form.addWidget(field)
        layout.addWidget(nested)
        layout.addStretch()
        area.setWidget(outer)
        area.resize(320, 250)
        area.show()

        for maximized in (False, True):
            if maximized:
                area.showMaximized()
            self.app.processEvents()
            for field, target in ((combo, combo), (spin, spin.lineEdit()), (count, count.lineEdit()), (slider, slider)):
                bar = area.verticalScrollBar()
                bar.setValue(0)
                field.setFocus()
                for _ in range(8):
                    wheel(target, -15)
                self.assertGreater(bar.value(), 0, type(field).__name__)
                if field is combo:
                    self.assertEqual(combo.currentIndex(), 1)
                else:
                    self.assertEqual(field.value(), 10)
        area.verticalScrollBar().setValue(0)
        QTest.mouseClick(spin.lineEdit(), Qt.MouseButton.LeftButton)
        self.assertTrue(spin.hasFocus() or spin.lineEdit().hasFocus())
        wheel(spin.lineEdit(), -24, pixels=-20)
        self.assertGreater(area.verticalScrollBar().value(), 0)
        self.assertEqual(spin.value(), 10)
        QTest.keyClick(combo, Qt.Key.Key_Down)
        QTest.keyClick(spin, Qt.Key.Key_Up)
        QTest.keyClick(count, Qt.Key.Key_Up)
        QTest.keyClick(slider, Qt.Key.Key_Right)
        self.assertEqual((combo.currentIndex(), spin.value(), count.value(), slider.value()), (2, 11, 11, 11))

    def test_open_popup_scrolls_and_click_commits_an_option(self):
        combo = self.keep(ScrollSafeComboBox())
        combo.addItems([f"Option {i}" for i in range(150)])
        combo.resize(200, 36)
        combo.show()
        self.app.processEvents()
        wheel(combo)
        self.assertEqual(combo.currentIndex(), 0)
        combo.showPopup()
        self.app.processEvents()
        view = combo.view()
        self.assertTrue(view.isVisible())
        bar = view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        before = bar.value()
        for _ in range(8):
            wheel(view.viewport())
        self.assertGreater(bar.value(), before)
        self.assertEqual(combo.currentIndex(), 0)
        point = view.viewport().rect().center()
        expected = view.indexAt(point).row()
        self.assertGreater(expected, 0)
        QTest.mouseMove(view.viewport(), point)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.app.processEvents()
        self.assertFalse(view.isVisible())
        self.assertEqual(combo.currentIndex(), expected)

    def test_sidebar_filters_settings_and_companion_keep_values(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        window = self.keep(TarkovWikiLite(sandbox_root=root))
        window.resize(1280, 800)
        window.show()
        window.activateWindow()
        self.app.processEvents()

        def check(widget, selected):
            parent = widget.parentWidget()
            while parent is not None and not isinstance(parent, QScrollArea):
                parent = parent.parentWidget()
            if parent is not None:
                parent.ensureWidgetVisible(widget)
            self.app.processEvents()
            self.assertFalse(widget.visibleRegion().isEmpty())
            before = selected()
            for delta in (-120, 120):
                wheel(widget, delta)
                self.assertEqual(selected(), before)

        check(window.mode, window.mode.currentData)
        page = window.pmc_page
        window.open_page(next(name for name, index in window.page_ids.items() if window.stack.widget(index) is page))
        page.sections.setCurrentIndex(1)
        check(page.sort_combo, page.sort_combo.currentIndex)
        check(page.trader_filter, page.trader_filter.currentIndex)
        window.open_page("flea")
        check(window.flea_page.sort, window.flea_page.sort.currentIndex)
        window.open_page("settings")
        settings = window.settings_page
        display = settings.controls["display_mode"]
        check(display, display.currentData)
        delay = settings.controls["hover_delay"]
        check(delay.lineEdit(), delay.value)
        check(settings.reset_mode, settings.reset_mode.currentIndex)

        display.setCurrentIndex(display.findData("overlay"))
        settings.save_button.click()
        tasks = [{"id": str(i), "name": f"Quest {i}"} for i in range(50)]
        window.cache.save_tasks("regular", tasks)
        for task in tasks:
            window.progress.set_pinned("regular", task["id"], True)
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.tab.click()
        self.app.processEvents()
        bar = overlay.scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        wheel(overlay.scroll.viewport())
        self.assertGreater(bar.value(), 0)
        overlay.gear.click()
        slider = overlay.quick_sliders["panel_width"]
        check(slider, slider.value)

    def test_result_views_scroll_and_maps_and_galleries_zoom(self):
        for view in (QListWidget(), QTableWidget(150, 1)):
            self.keep(view)
            if isinstance(view, QListWidget):
                view.addItems([f"Result {i}" for i in range(150)])
            view.resize(320, 200)
            view.show()
            self.app.processEvents()
            wheel(view.viewport())
            self.assertGreater(view.verticalScrollBar().value(), 0)
        for view_type in (MapView, ZoomView):
            scene = QGraphicsScene()
            scene.addRect(0, 0, 1000, 1000)
            view = self.keep(view_type(scene))
            view.resize(320, 250)
            view.show()
            self.app.processEvents()
            initial = view.transform().m11()
            wheel(view.viewport(), 120)
            self.assertGreater(view.transform().m11(), initial)
