"""Search and personal pin persistence through the shared Companion catalog."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import time
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QPointF, QRect, QSettings, Qt
from PySide6.QtGui import QCursor, QEnterEvent, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from shiboken6 import isValid

from app.services.companion_items import CompanionItems, RESULT_LIMIT
from app.services.companion_preferences import PREFIX
from app.ui.main_window import TarkovWikiLite
from tools.test_seasonal_pvp import FIRST, metadata


TETRIZ = "1" * 24
INTEL = "2" * 24


class SyntheticSearchInput(QObject):
    """Keep desktop keyboard input out of the QTest-only search fixture."""

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride):
            # QTest's widget-targeted keys have no native scan or virtual key.
            return bool(event.nativeScanCode() or event.nativeVirtualKey())
        return False


class CompanionItemsStorageTests(TestCase):
    def test_search_prices_and_mode_local_pins_reopen(self):
        tetriz = {"id": TETRIZ, "name": "Tetriz portable game", "shortName": "Tetriz",
                  "price": 500, "trader": {"trader": "Therapist", "price_rub": 250}}
        intel = {"id": INTEL, "name": "Intelligence folder", "shortName": "Intel", "price": None}
        rows = [tetriz, intel] + [
            {"id": f"{number:024x}", "name": f"Case holding Tetriz unit {number}", "shortName": ""}
            for number in range(3, 20)
        ]
        prices = Mock()
        prices.snapshot.return_value = {"items": {row["id"]: row for row in rows}}
        trader = Mock()
        trader.offers_for.return_value = [{"trader": "Mechanic", "price_rub": 42}]
        with TemporaryDirectory() as directory:
            file = str(Path(directory) / "profile.ini")
            def open_catalog():
                return CompanionItems(QSettings(file, QSettings.Format.IniFormat), prices, trader,
                                      SimpleNamespace(items=[]), SimpleNamespace(names={}), Mock())
            catalog = open_catalog()
            self.assertEqual(catalog.search("regular", ""), [])
            found = catalog.search("regular", "tEtRiZ")
            self.assertEqual(len(found), RESULT_LIMIT)
            self.assertIs(found[0], tetriz)
            self.assertEqual(catalog.search("regular", "intelligence folder"), [intel])
            self.assertEqual(catalog.search("regular", "INTEL"), [intel])
            self.assertEqual(catalog.best_trader("regular", tetriz)["price_rub"], 250)
            self.assertEqual(catalog.best_trader("regular", intel)["price_rub"], 42)
            prices.ensure.assert_not_called()
            catalog.set_pinned("regular", TETRIZ, tetriz["name"], True)
            catalog.set_pinned("pve", INTEL, intel["name"], True)
            reopened = open_catalog()
            self.assertEqual(reopened.pins("regular"), {TETRIZ: tetriz["name"]})
            self.assertEqual(reopened.pins("pve"), {INTEL: intel["name"]})
            prices.snapshot.return_value = None
            self.assertEqual(reopened.item_for_pin("regular", TETRIZ, tetriz["name"])["name"], tetriz["name"])
            reopened.set_pinned("regular", TETRIZ, tetriz["name"], False)
            self.assertEqual(open_catalog().pins("regular"), {})
            self.assertEqual(open_catalog().pins("pve"), {INTEL: intel["name"]})

class CompanionItemsUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        self.api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        self.window = TarkovWikiLite(sandbox_root=self.root)
        self.addCleanup(self._close)
        self.catalog = self.window.companion_items
        self.prices = self.catalog.prices
        self.ensure = self.enterContext(patch.object(self.prices, "ensure"))
        self.enterContext(patch.object(self.catalog.thumbnails, "_download", side_effect=lambda _, done: done(None)))
        now = datetime.now(timezone.utc)
        for mode, price in (("regular", 85000), ("pve", 105000)):
            self.prices._accept(mode, {"downloaded": int(time.time()), "items": {
                TETRIZ: {"id": TETRIZ, "name": "Tetriz portable game", "shortName": "Tetriz",
                         "price": price, "scan": (now - timedelta(hours=3)).isoformat(),
                         "trader": {"trader": "Therapist", "price_rub": 41000}},
                INTEL: {"id": INTEL, "name": "Intelligence folder", "shortName": "Intel", "price": None},
            }}, "", True)

    def _close(self):
        widgets = [getattr(self.window, name, None) for name in ("overlay_window", "companion_window")]
        self.window.close()
        for widget in widgets:
            if widget is not None:
                widget.close()
        for widget in [*widgets, self.window]:
            if widget is not None:
                widget.deleteLater()
                QCoreApplication.sendPostedEvents(widget, QEvent.Type.DeferredDelete)

    def _text(self, page):
        return " ".join(label.text() for label in page.results.findChildren(QLabel))

    def _search(self, page, query):
        page.search.setText(query)
        page._search_timer.stop()
        page._render()

    def test_second_screen_comparison_flow_and_offline_mode_isolation(self):
        window = self.window
        window.open_companion_mode()
        second = window.companion_window
        second.categories.setCurrentIndex(1)
        page = second.items_page
        self.app.processEvents()
        self.assertEqual(len(page._cards), 0)
        self.assertIs(page.catalog.prices, window.flea_page.prices)
        self.ensure.assert_called_once_with("regular")
        self._search(page, "tet")
        text = self._text(page)
        self.assertIn("Tetriz", text)
        self.assertIn("85,000 ₽", text)
        self.assertIn("41,000 ₽ · Therapist", text)
        self.assertIn("Old quote", text)
        pin = page.results.findChild(QPushButton)
        self.assertEqual(pin.text(), "Pin")
        pin.click()
        self._search(page, "Intelligence folder")
        text = self._text(page)
        self.assertIn("Intelligence folder", text)
        self.assertIn("Flea: —", text)
        self.assertLess(text.index("Intelligence folder"), text.index("Pinned Items"))
        self.assertIn("Tetriz", text.split("Pinned Items", 1)[1])
        self.ensure.assert_called_once_with("regular")
        self.prices._accept("regular", None, "Offline", True)
        self.assertIn("Offline", page.status.text())
        self.assertIn("85,000 ₽", self._text(page))
        page.refresh_button.click()
        self.ensure.assert_called_with("regular", force=True)

        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self._search(page, "Tetriz")
        self.assertIn("105,000 ₽", self._text(page))
        self.assertEqual(self.catalog.pins("pve"), {})
        window.mode.setCurrentIndex(window.mode.findData("regular"))
        self._search(page, "")
        self.assertIn("Tetriz", self._text(page))
        page.results.findChild(QPushButton).click()
        self.assertEqual(self.catalog.pins("regular"), {})
        self.assertNotIn("Tetriz", self._text(page))
        self.assertEqual(window.progress.get_pinned_quests("regular"), [])
        for surface in (window.items_page, window.flea_page):
            self.assertFalse(any(button.text() in ("Pin", "Unpin") for button in surface.findChildren(QPushButton)))

    def test_search_departure_without_release_respects_delays_and_reentry(self):
        self.window.settings.setValue(PREFIX + "display_mode", "overlay")
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        for delay in (0, 1000, 2500):
            with self.subTest(delay=delay):
                overlay.options["auto_hide_delay"] = delay
                overlay.toggle()
                overlay.show_items()
                search = overlay.items_page.search
                search.clear()
                keys = SyntheticSearchInput(search)
                search.installEventFilter(keys)
                try:
                    QTest.mousePress(search, Qt.MouseButton.LeftButton)
                    if delay == 1000:
                        # Reproduce a queued native key arriving during focus activation.
                        self.app.postEvent(search, QKeyEvent(
                            QEvent.Type.KeyPress, Qt.Key.Key_G, Qt.KeyboardModifier.NoModifier,
                            0x22, 0x47, 0, "g",
                        ))
                    self.app.processEvents()
                    if self.app.platformName() == 'windows':
                        self.assertTrue(search.hasFocus())
                    self.assertEqual(search.text(), "")
                    QTest.keyClicks(search, "Tetriz")
                    self.assertEqual(search.text(), "Tetriz")
                    outside = overlay.geometry().bottomRight() + QPoint(20, 20)
                    inside = overlay.geometry().center()
                    with patch.object(QCursor, "pos", return_value=inside) as cursor, patch(
                        "app.ui.companion_overlay.monotonic", return_value=100,
                    ) as clock:
                        overlay.leaveEvent(QEvent(QEvent.Type.Leave))
                        self.assertFalse(overlay.collapse_timer.isActive())
                        cursor.return_value = outside
                        overlay.leaveEvent(QEvent(QEvent.Type.Leave))
                        self.assertTrue(overlay.collapse_timer.isActive())
                        self.assertEqual(overlay.collapse_timer.interval(), delay)
                        if delay:
                            clock.return_value += delay / 2000
                            cursor.return_value = inside
                            overlay.enterEvent(QEnterEvent(QPointF(), QPointF(), QPointF()))
                            self.assertFalse(overlay.collapse_timer.isActive())
                            overlay._collapse_on_leave()
                            self.assertEqual(overlay.state, "expanded")
                            cursor.return_value = outside
                            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
                            clock.return_value += delay / 1000 - 0.01
                            overlay._collapse_on_leave()
                            self.assertEqual(overlay.state, "expanded")
                            clock.return_value += 0.02
                        overlay._collapse_on_leave()
                    self.assertEqual(overlay.state, "collapsed")
                    self.assertFalse(search.hasFocus())
                    self.assertFalse(overlay.collapse_timer.isActive())
                    self.assertFalse(overlay.expand_timer.isActive())
                finally:
                    QTest.mouseRelease(search, Qt.MouseButton.LeftButton)
                    search.removeEventFilter(keys)
                    keys.deleteLater()

    def test_escape_navigation_and_panel_button_preserve_item_pins(self):
        self.window.settings.setValue(PREFIX + "display_mode", "overlay")
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.toggle()
        overlay.show_items()
        page = overlay.items_page
        QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertTrue(page.search.hasFocus())
        self._search(page, "Tetriz")
        page.results.findChild(QPushButton).click()
        QTest.keyClick(page.search, Qt.Key.Key_Escape)
        self.assertEqual(overlay.state, "collapsed")
        self.assertFalse(page.search.hasFocus())
        self.assertFalse(overlay.collapse_timer.isActive())
        self.assertEqual(page.search.text(), "Tetriz")
        self.assertIn(TETRIZ, self.catalog.pins("regular"))

        overlay.toggle()
        self.assertIs(overlay.pages.currentWidget(), overlay.scroll)
        overlay.show_items()
        self.assertIs(overlay.pages.currentWidget(), page)
        QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
        QTest.keyClick(page.search, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
        QTest.keyClicks(page.search, "Intel")
        self.assertEqual(page.search.text(), "Intel")
        overlay.categories.setCurrentIndex(0)
        self.assertIs(overlay.pages.currentWidget(), overlay.scroll)
        self.assertFalse(page.search.hasFocus())
        overlay.categories.setCurrentIndex(1)
        self.assertIs(overlay.pages.currentWidget(), page)
        overlay.tab.click()
        self.assertEqual(overlay.state, "collapsed")
        self.assertIn(TETRIZ, self.catalog.pins("regular"))
        overlay.close()
        self.assertFalse(overlay.collapse_timer.isActive())
        self.assertFalse(overlay.expand_timer.isActive())
        with patch.object(overlay, "collapse") as collapse:
            QTest.keyClick(self.window, Qt.Key.Key_Escape)
            collapse.assert_not_called()

        self.window.settings.setValue(PREFIX + "display_mode", "second_screen")
        self.window.open_companion_mode()
        second = self.window.companion_window
        second.categories.setCurrentIndex(1)
        search = second.items_page.search
        QTest.mouseClick(search, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertTrue(search.hasFocus())
        QTest.keyClicks(search, "Tetriz")
        QTest.keyClick(search, Qt.Key.Key_Escape)
        self.assertFalse(search.hasFocus())
        self.assertTrue(second.isVisible())
        self.assertEqual(search.text(), "Tetriz")

    def test_overlay_detects_departure_without_leave_event(self):
        self.window.settings.setValue(PREFIX + "display_mode", "overlay")
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.toggle()
        overlay.show_items()
        page = overlay.items_page
        search = page.search
        with patch.object(QCursor, "pos", return_value=overlay.geometry().center()) as cursor:
            QTest.mouseClick(search, Qt.MouseButton.LeftButton)
            self.app.processEvents()
            self.assertTrue(search.hasFocus())
            QTest.keyClicks(search, "Tetriz")
            overlay._cancel_auto_hide()
            self.catalog.set_pinned("regular", TETRIZ, "Tetriz portable game", True)
            self._search(page, "Tetriz")
            self.app.processEvents()
            self.assertEqual(len(page._cards), 2)
            for child in (search, page._cards[0][0], page._cards[1][0]):
                cursor.return_value = child.mapToGlobal(child.rect().center())
                overlay.search_cursor_timer.timeout.emit()
                self.assertFalse(overlay.collapse_timer.isActive())
            outside = overlay.geometry().bottomRight() + QPoint(20, 20)
            cursor.return_value = outside
            QTest.qWait(250)
            self.assertTrue(overlay.collapse_timer.isActive())
            self.assertEqual(overlay.collapse_timer.interval(), 1000)
            self.assertEqual(overlay.state, "expanded")
            cursor.return_value = overlay.geometry().center()
            QTest.qWait(200)
            self.assertFalse(overlay.collapse_timer.isActive())
            self.assertTrue(search.hasFocus())

            cursor.return_value = outside
            QTest.qWait(250)
            self.assertTrue(overlay.collapse_timer.isActive())
            QTest.qWait(1100)
            self.assertEqual(overlay.state, "collapsed")
            self.assertFalse(search.hasFocus())
            self.assertFalse(overlay.search_cursor_timer.isActive())

    def test_quests_button_reuses_categories_in_both_windows(self):
        self.window.settings.setValue(PREFIX + "display_mode", "overlay")
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.toggle()
        overlay.show_items()
        second = None
        for display in ("overlay", "second_screen"):
            if display == "second_screen":
                self.window.settings.setValue(PREFIX + "display_mode", display)
                self.window.open_companion_mode()
                second = self.window.companion_window
                second.categories.setCurrentIndex(1)
            companion = overlay if display == "overlay" else second
            page = companion.items_page
            for query in ("", "Tetriz"):
                with self.subTest(display=display, query=query):
                    companion.categories.setCurrentIndex(1)
                    self._search(page, query)
                    self.app.processEvents()
                    self.assertTrue(page.quests_button.isVisible())
                    header = QRect(page.quests_button.mapTo(companion, QPoint(0, 0)),
                                   page.quests_button.size())
                    refresh = QRect(page.refresh_button.mapTo(companion, QPoint(0, 0)), page.refresh_button.size())
                    self.assertFalse(header.intersects(refresh))
                    QTest.mouseClick(page.quests_button, Qt.MouseButton.LeftButton)
                    self.assertEqual(companion.categories.currentIndex(), 0)
                    self.assertTrue(companion.isVisible())
                    self.assertTrue(companion.scroll.isVisible())
                    self.assertEqual(page.search.text(), query)
                    if display == "overlay":
                        self.assertEqual(overlay.state, "expanded")
                        self.assertFalse(overlay.search_cursor_timer.isActive())

    def test_items_return_follows_global_mode_and_overlay_reopen(self):
        window = self.window
        window.season_lookup.click()
        self.api.call_args.args[1](metadata(), None)
        for display in ("overlay", "second_screen"):
            window.settings.setValue(PREFIX + "display_mode", display)
            window.open_companion_mode()
            companion = window.overlay_window if display == "overlay" else window.companion_window
            if display == "overlay":
                companion.toggle()
            companion.categories.setCurrentIndex(1)
            page = companion.items_page
            for mode, label in (("regular", "PvP"), ("pve", "PvE"), (FIRST, "Seasonal PvP")):
                with self.subTest(display=display, mode=mode):
                    window.mode.setCurrentIndex(window.mode.findData(mode))
                    self._search(page, "Tetriz")
                    self.catalog.set_pinned(mode, TETRIZ, label, True)
                    self.app.processEvents()
                    self.assertEqual(page.mode_label.text(), label)
                    self.assertEqual(page.quests_button.visibleRegion().boundingRect(), page.quests_button.rect())
                    QTest.mouseClick(page.quests_button, Qt.MouseButton.LeftButton)
                    self.assertTrue(companion.scroll.isVisible())
                    self.assertEqual(window.mode.currentData(), mode)
                    self.assertEqual(self.catalog.pins(mode), {TETRIZ: label})
                    companion.categories.setCurrentIndex(1)
            if display == "overlay":
                companion.collapse(return_focus=False)
                companion.toggle()
                companion.categories.setCurrentIndex(1)
                self.app.processEvents()
                self.assertEqual(page.quests_button.visibleRegion().boundingRect(), page.quests_button.rect())
                QTest.mouseClick(page.quests_button, Qt.MouseButton.LeftButton)
                self.assertEqual(companion.state, "expanded")
                self.assertTrue(companion.scroll.isVisible())

    def test_search_focus_keeps_visible_controls_and_results_in_all_modes(self):
        window = self.window
        window.season_lookup.click()
        self.api.call_args.args[1](metadata(), None)
        morphine = "3" * 24
        modes = ("regular", "pve", FIRST)
        for mode in modes:
            self.prices._accept(mode, {"downloaded": int(time.time()), "items": {
                morphine: {"id": morphine, "name": "Morphine injector", "price": 12000},
                TETRIZ: {"id": TETRIZ, "name": "Tetriz portable game", "price": 85000},
            }}, "", True)
            self.catalog.set_pinned(mode, TETRIZ, "Tetriz portable game", True)

        window.settings.setValue(PREFIX + "overlay/panel_width", 320)
        window.settings.setValue(PREFIX + "overlay/panel_height", 30)
        for display in ("overlay", "second_screen"):
            window.settings.setValue(PREFIX + "display_mode", display)
            window.open_companion_mode()
            overlay = display == "overlay"
            companion = window.overlay_window if overlay else window.companion_window
            if overlay:
                companion.toggle()
            else:
                companion.resize(320, 350)
            page = companion.items_page
            for mode in modes:
                with self.subTest(display=display, mode=mode):
                    window.mode.setCurrentIndex(window.mode.findData(mode))
                    companion.categories.setCurrentIndex(1)
                    self._search(page, "")
                    self.app.processEvents()
                    geometry = companion.geometry()
                    controls = (companion.categories, page.quests_button, page.mode_label,
                                page.refresh_button, page.search, page.scroll)

                    def assert_visible():
                        self.assertEqual(companion.geometry(), geometry)
                        for control in controls:
                            rect = QRect(control.mapTo(companion, QPoint()), control.size())
                            self.assertTrue(companion.rect().contains(rect), control.objectName())
                            self.assertEqual(control.visibleRegion().boundingRect(), control.rect())
                        if overlay:
                            self.assertEqual(companion.state, "expanded")

                    search_point = page.search.mapToGlobal(page.search.rect().center())
                    with patch.object(QCursor, "pos", return_value=search_point) as cursor, patch.object(
                        companion, "update", wraps=companion.update,
                    ) as repaint:
                        assert_visible()
                        QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
                        self.app.processEvents()
                        self.assertTrue(page.search.hasFocus())
                        if overlay:
                            repaint.assert_any_call()
                            self.assertFalse(companion.collapse_timer.isActive())
                        assert_visible()
                        QTest.keyClicks(page.search, "morphine")
                        QTest.qWait(150)
                        self.assertEqual([item["id"] for _, item, *_ in page._cards], [morphine, TETRIZ])
                        self.assertIn("Pinned Items", self._text(page))
                        assert_visible()
                        pin = page._cards[0][0].findChild(QPushButton)
                        self.assertEqual(pin.visibleRegion().boundingRect(), pin.rect())
                        cursor.return_value = pin.mapToGlobal(pin.rect().center())
                        QTest.mouseClick(pin, Qt.MouseButton.LeftButton)
                        self.assertIn(morphine, self.catalog.pins(mode))
                        assert_visible()
                        search_point = page.search.mapToGlobal(page.search.rect().center())
                        cursor.return_value = search_point
                        QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
                        QTest.keyClick(page.search, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
                        self.assertEqual(page.search.selectedText(), "morphine")
                        QTest.keyClick(page.search, Qt.Key.Key_Backspace)
                        self.assertEqual(page.search.text(), "")
                        assert_visible()
                        cursor.return_value = page.quests_button.mapToGlobal(page.quests_button.rect().center())
                        QTest.mouseClick(page.quests_button, Qt.MouseButton.LeftButton)
                        self.assertTrue(companion.scroll.isVisible())
                        self.assertEqual(window.mode.currentData(), mode)
                        self.catalog.set_pinned(mode, morphine, "", False)

    def test_navigation_stays_inside_companion_when_results_and_pins_overflow(self):
        snapshot = self.prices.snapshot("regular")
        ledx = "3" * 24
        keys = [f"{number:024x}" for number in range(16, 22)]
        snapshot["items"][ledx] = {"id": ledx, "name": "LEDX", "shortName": "LEDX"}
        for item_id in keys:
            snapshot["items"][item_id] = {"id": item_id, "name": f"Room {item_id[-2:]} marked key"}
        self.window.settings.setValue(PREFIX + "display_mode", "overlay")
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.toggle()
        overlay.show_items()

        def assert_header(companion):
            page = companion.items_page
            button = page.quests_button
            self.assertIs(button.parentWidget(), page.header)
            self.assertFalse(page.scroll.isAncestorOf(button))
            self.assertGreaterEqual(button.height(), button.minimumSizeHint().height())
            controls = [companion.categories, button, page.refresh_button, page.search]
            if hasattr(companion, "exit_button"):
                controls.extend((companion.gear, companion.exit_button))
            for control in controls:
                local = control.mapTo(companion, QPoint(0, 0))
                self.assertTrue(companion.rect().contains(QRect(local, control.size())))
                self.assertEqual(control.visibleRegion().boundingRect(), control.rect())
            return button

        screen = Mock()
        screen.name.return_value = "Compact fixture"
        screen.availableGeometry.return_value = QRect(-800, 0, 800, 280)
        overlay.options.update(monitor=screen.name(), panel_width=320, panel_height=30)
        with patch.object(QApplication, "screens", return_value=[screen]):
            for side in ("left", "right"):
                with self.subTest(side=side):
                    overlay.options["position"] = side
                    screen.availableGeometry.return_value = QRect(-800, 0, 800, 1080)
                    overlay.reposition()
                    self.app.processEvents()
                    screen.availableGeometry.return_value = QRect(-800, 0, 800, 280)
                    overlay.reposition()
                    self.app.processEvents()
                    page = overlay.items_page
                    self._search(page, "ledx")
                    self.app.processEvents()
                    self.assertEqual(len(page._cards), 1)
                    self._search(page, "marked key")
                    self.app.processEvents()
                    self.assertEqual(len(page._cards), 6)
                    button = assert_header(overlay)
                    initial = button.mapTo(overlay, QPoint(0, 0))
                    for item_id in keys:
                        self.catalog.set_pinned("regular", item_id, snapshot["items"][item_id]["name"], True)
                    self.app.processEvents()
                    self.assertEqual(len(page._cards), 12)
                    bar = page.scroll.verticalScrollBar()
                    self.assertGreater(bar.maximum(), 0)
                    bar.setValue(bar.maximum())
                    self.app.processEvents()
                    self.assertEqual(page.scroll.horizontalScrollBar().maximum(), 0)
                    self.assertEqual(assert_header(overlay).mapTo(overlay, QPoint(0, 0)), initial)
                    button.click()
                    self.assertEqual(overlay.categories.currentIndex(), 0)
                    overlay.show_items()
                    self.assertEqual(page.search.text(), "marked key")
                    for item_id in keys:
                        self.catalog.set_pinned("regular", item_id, "", False)

        self.window.settings.setValue(PREFIX + "display_mode", "second_screen")
        self.window.open_companion_mode()
        second = self.window.companion_window
        second.resize(second.minimumSize())
        second.categories.setCurrentIndex(1)
        page = second.items_page
        self._search(page, "marked key")
        for item_id in keys:
            self.catalog.set_pinned("regular", item_id, snapshot["items"][item_id]["name"], True)
        self.app.processEvents()
        button = assert_header(second)
        bar = page.scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        bar.setValue(bar.maximum())
        self.app.processEvents()
        self.assertIs(assert_header(second), button)
        button.click()
        self.assertEqual(second.categories.currentIndex(), 0)
        second.categories.setCurrentIndex(1)
        self.assertEqual(page.search.text(), "marked key")
        self.assertEqual(len(page._cards), 12)

    def test_search_auto_hide_uses_saved_settings_and_stops_on_destruction(self):
        self.window.settings.setValue(PREFIX + "display_mode", "overlay")
        self.window.open_companion_mode()
        overlay = self.window.overlay_window
        overlay.toggle()
        overlay.show_items()
        page = overlay.items_page
        field = self.window.settings_page.controls["auto_hide_delay"]
        with patch.object(QCursor, "pos", return_value=overlay.geometry().center()) as cursor, patch(
            "app.ui.companion_overlay.monotonic", return_value=100,
        ) as clock:
            QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
            for delay in (2500, 1000, 0):
                field.setCurrentIndex(field.findData(delay))
                self.window.settings_page._save()
                self.assertEqual(self.window.companion_preferences.load()["auto_hide_delay"], delay)
                self.assertEqual(overlay.options["auto_hide_delay"], delay)
                cursor.return_value = overlay.geometry().bottomRight() + QPoint(20, 20)
                overlay.search_cursor_timer.timeout.emit()
                self.assertAlmostEqual(overlay._hide_at, clock.return_value + delay / 1000)
                if delay:
                    self.assertEqual(overlay.collapse_timer.interval(), delay)
                    cursor.return_value = overlay.geometry().center()
                    overlay.search_cursor_timer.timeout.emit()
                    self.assertFalse(overlay.collapse_timer.isActive())
                else:
                    self.assertEqual(overlay.collapse_timer.interval(), 0)
            overlay._collapse_on_leave()
            self.assertEqual(overlay.state, "collapsed")
            self.assertFalse(overlay.search_cursor_timer.isActive())

        field.setCurrentIndex(field.findData(2500))
        self.window.settings_page._save()
        overlay.toggle()
        self.assertEqual(overlay.categories.currentIndex(), 0)
        overlay.show_items()
        with patch.object(QCursor, "pos", return_value=overlay.geometry().center()) as cursor:
            QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
            cursor.return_value = overlay.geometry().bottomRight() + QPoint(20, 20)
            overlay.search_cursor_timer.timeout.emit()
            watcher, countdown = overlay.search_cursor_timer, overlay.collapse_timer
            self.assertTrue(watcher.isActive())
            self.assertTrue(countdown.isActive())
            del self.window.overlay_window
            overlay.deleteLater()
            QCoreApplication.sendPostedEvents(overlay, QEvent.Type.DeferredDelete)
            self.assertFalse(isValid(watcher))
            self.assertFalse(isValid(countdown))

    def test_overlay_search_focus_and_existing_auto_hide(self):
        window = self.window
        window.settings.setValue(PREFIX + "display_mode", "overlay")
        window.settings.setValue(PREFIX + "overlay/panel_width", 320)
        window.open_companion_mode()
        overlay = window.overlay_window
        overlay.toggle()
        overlay.categories.setCurrentIndex(1)
        page = overlay.items_page
        self.app.processEvents()
        self.assertIs(overlay.pages.currentWidget(), page)
        self.assertEqual(page.scroll.horizontalScrollBar().maximum(), 0)
        QTest.mouseClick(page.search, Qt.MouseButton.LeftButton)
        self.app.processEvents()
        self.assertFalse(bool(overlay.windowHandle().flags() & Qt.WindowType.WindowDoesNotAcceptFocus))
        self.assertTrue(page.search.hasFocus())
        QTest.keyClicks(page.search, "Tetriz")
        self.assertEqual(page.search.text(), "Tetriz")
        overlay._cancel_auto_hide()
        outside = overlay.geometry().bottomRight() + QPoint(20, 20)
        with patch.object(QCursor, "pos", return_value=outside), patch(
            "app.ui.companion_overlay.monotonic", return_value=100,
        ) as clock:
            overlay.leaveEvent(QEvent(QEvent.Type.Leave))
            deadline = overlay._hide_at
            self.assertIsNotNone(deadline)
            clock.return_value += 0.2
            QTest.keyClick(page.search, Qt.Key.Key_Backspace)
            self.assertEqual(overlay._hide_at, deadline)
            self.assertEqual(overlay.state, "expanded")
            clock.return_value = overlay._hide_at + 0.1
            overlay._collapse_on_leave()
        self.assertEqual(overlay.state, "collapsed")
        self.app.processEvents()
        self.assertFalse(overlay.isActiveWindow())
        self.assertTrue(bool(overlay.windowHandle().flags() & Qt.WindowType.WindowDoesNotAcceptFocus))
        overlay.toggle()
        self.assertIs(overlay.pages.currentWidget(), overlay.scroll)
        overlay.show_items()
        self.assertIs(overlay.pages.currentWidget(), page)
        overlay.toggle()
        self.assertEqual(overlay.state, "collapsed")
        self.assertEqual(self.ensure.call_count, 2)
