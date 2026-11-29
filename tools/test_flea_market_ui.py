"""Flea Market tests through the desktop navigation and shared image cache."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

from app.models.game_modes import SEASON_URL
from app.services.flea_market_prices import parse_market
from app.ui.flea_market_page import _quote_age
from app.ui.main_window import TarkovWikiLite
from tools.test_flea_market_prices import ITEM, OTHER, TRANSLATIONS, payload
from tools.test_pmc_needed_items import DEPENDENCY, STATION, objective, planner, quest, tier


class FleaMarketUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        self.api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        self.window = TarkovWikiLite(sandbox_root=root)
        self.addCleanup(self.window.close)
        self.page = self.window.flea_page
        self.catalog = self.page.prices
        self.refresh = self.enterContext(patch.object(self.catalog, "ensure"))
        self.thumbnails = self.page.thumbnails
        self.enterContext(patch.object(self.thumbnails, "_download", side_effect=lambda _url, done: done(None)))
        self.enterContext(patch.object(self.page._previews, "_download", side_effect=lambda _url, done: done(None)))
        self.catalog._accept("regular", self.snapshot(24000), "", True)
        self.catalog._accept("pve", self.snapshot(30000), "", True)
        self.window.open_page("flea")
        self.window.show()
        self.app.processEvents()

    def snapshot(self, price):
        return {"downloaded": int(time.time()), "items": parse_market(payload(price), TRANSLATIONS)}

    def filter(self, value):
        self.page.search.setText(value)
        self.page._search_timer.stop()
        self.page._filters_changed()

    def test_search_modes_late_response_offline_and_open_exact_item(self):
        window, page = self.window, self.page
        window.progress.set_quest_status("regular", ITEM, "active")
        window.progress.set_quest_status("pve", OTHER, "completed")
        self.filter("metal bolts")
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.values["price"].text(), "24,000 ₽")
        self.assertEqual(page.values["average"].text(), "26,000 ₽")
        self.assertEqual(page.values["trader"].text(), "Peacekeeper · 12,000 ₽")
        self.assertEqual(page.values["slots"].text(), "4,000 ₽/slot")
        self.assertEqual(page.values["difference"].text(), "12,000 ₽")
        self.filter("BLT")
        self.assertEqual(page._selected_id, ITEM)
        self.assertEqual(self.refresh.call_count, 1)

        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertEqual(self.window.mode.currentText(), "PvE")
        self.assertEqual(page.values["price"].text(), "30,000 ₽")
        self.catalog._accept("regular", self.snapshot(9000), "", True)
        self.assertEqual(page.values["price"].text(), "30,000 ₽")
        self.catalog._accept("pve", None, "Network offline", True)
        self.assertIn("Offline", page.source.text())
        self.assertIn("cached prices", page.source.text())
        self.assertEqual(page.values["price"].text(), "30,000 ₽")
        self.assertEqual(page._selected_id, ITEM)

        page.open_button.click()
        self.assertIs(window.stack.currentWidget(), window.items_page)
        self.assertEqual(window.items_page.browser.selected_item_id, ITEM)
        self.assertEqual(window.items_page.mode, "pve")
        self.assertTrue(any(f"/items/{ITEM}?" in args.args[0] for args in self.api.call_args_list))
        self.assertEqual(window.progress.get_quest_statuses("regular"), {ITEM: "active"})
        self.assertEqual(window.progress.get_quest_statuses("pve"), {OTHER: "completed"})

    def test_sidebar_mode_selector_drives_flea_and_identifies_season(self):
        window, page = self.window, self.page
        season_id = "a" * 24
        seasonal = f"pvp-season-{season_id}"
        window.progress.set_quest_status("regular", ITEM, "active")
        window.progress.set_quest_status("pve", ITEM, "completed")
        window.progress.set_quest_status(seasonal, ITEM, "failed")
        self.filter("BLT")
        page.sort.setCurrentText("Flea price")
        self.assertEqual(page._selected_id, ITEM)

        def choose(combo, mode):
            index = combo.findData(mode)
            self.assertGreaterEqual(index, 0)
            combo.setFocus()
            combo.showPopup()
            QTest.keyClick(combo.view(), Qt.Key.Key_Home)
            for _ in range(index):
                QTest.keyClick(combo.view(), Qt.Key.Key_Down)
            QTest.keyClick(combo.view(), Qt.Key.Key_Return)
            self.assertEqual(combo.currentData(), mode)

        self.assertEqual(window.mode.findData(seasonal), -1)
        self.assertEqual(window.mode.count(), 2)
        self.assertTrue(window.season_lookup.isVisible())
        self.assertFalse(hasattr(page, "mode_combo"))
        self.assertFalse(hasattr(page, "season_button"))
        self.assertFalse(hasattr(window.items_page, "mode_combo"))
        self.assertFalse(hasattr(window.pmc_page, "mode_combo"))
        self.assertEqual(window.mode.parentWidget().parentWidget().objectName(), "Sidebar")
        choose(window.mode, "pve")
        self.assertEqual(window.mode.currentData(), "pve")
        self.assertEqual(window.pmc_page.active_mode_label.text(), "PvE")
        self.assertEqual(page.values["price"].text(), "30,000 ₽")
        self.assertEqual(page._selected_id, ITEM)
        self.assertEqual(page.sort.currentData(), "flea_desc")
        self.assertEqual(page.search.text(), "BLT")

        window.season_lookup.click()
        self.assertEqual(self.api.call_args.args[0], SEASON_URL)
        self.assertFalse(window.season_lookup.isEnabled())
        self.api.call_args.args[1](None, "offline")
        self.assertIn("Could not check season", window.season_message.text())
        self.assertEqual(window.mode.currentData(), "pve")
        self.assertTrue(window.season_lookup.isEnabled())

        window.season_lookup.click()
        now = int(time.time() * 1000)
        self.api.call_args.args[1]({"data": {
            "id": season_id, "start": now - 1000, "end": now + 60000,
        }}, None)
        self.assertEqual(window.mode.currentData(), "pve")
        self.assertEqual(window.mode.count(), 3)
        self.assertEqual(window.season_lookup.text(), "Check")
        self.assertEqual(window.season_lookup.accessibleName(), "Check Current Season")
        self.assertEqual(window.season_indicator.text(), "Season identified")
        choose(window.mode, seasonal)
        self.assertEqual(page.mode, seasonal)
        self.assertIs(window.stack.currentWidget(), page)
        self.assertEqual(page.table.rowCount(), 0)
        self.catalog._accept(seasonal, self.snapshot(41000), "", True)
        self.assertEqual(page._selected_id, ITEM)
        self.assertEqual(page.values["price"].text(), "41,000 ₽")
        self.catalog._accept(seasonal, None, "offline", True)
        self.assertIn("Offline", page.source.text())
        self.assertEqual(page.values["price"].text(), "41,000 ₽")

        choose(window.mode, "regular")
        self.assertEqual(window.mode.currentData(), "regular")
        self.assertEqual(page.values["price"].text(), "24,000 ₽")
        window.mode.setCurrentIndex(window.mode.findData(seasonal))
        self.assertEqual(page.mode, seasonal)
        self.assertEqual(page.values["price"].text(), "41,000 ₽")
        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.assertEqual(page.mode, "pve")
        self.assertEqual(page.values["price"].text(), "30,000 ₽")
        self.assertEqual(window.progress.get_quest_statuses("regular"), {ITEM: "active"})
        self.assertEqual(window.progress.get_quest_statuses("pve"), {ITEM: "completed"})
        self.assertEqual(window.progress.get_quest_statuses(seasonal), {ITEM: "failed"})

    def test_mode_switch_resets_page_when_selected_item_is_missing(self):
        page = self.page
        market = self.snapshot(24000)
        for n in range(1, 91):
            item_id = f"{n:024x}"
            market["items"][item_id] = {"id": item_id, "name": f"Fixture item {n:03}", "price": n}
        self.catalog._accept("regular", market, "", True)
        selected = market["items"][f"{85:024x}"]
        pve = self.snapshot(30000)
        pve["items"][selected["id"]] = dict(selected, price=87500)
        self.catalog._accept("pve", pve, "", True)
        self.filter("fixture")
        page.sort.setCurrentText("Flea price")
        row = next(i for i, item in enumerate(page._visible_rows) if item["id"] == selected["id"])
        page.table.setCurrentCell(row, 0)
        self.assertEqual(page._selected_id, selected["id"])
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.assertEqual(page.offset, 0)
        self.assertEqual(page._selected_id, selected["id"])
        self.assertEqual(page.values["price"].text(), "87,500 ₽")
        self.window.mode.setCurrentIndex(self.window.mode.findData("regular"))
        page.next.click()
        self.assertEqual(page.offset, 40)
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.assertEqual(page.offset, 0)
        self.assertEqual(page._selected_id, selected["id"])
        self.assertFalse(page.previous.isEnabled())
        self.assertEqual(page.sort.currentData(), "flea_desc")
        self.assertEqual(page.search.text(), "fixture")

    def test_best_match_and_price_sort_keep_id_across_pages(self):
        page = self.page
        snapshot = self.snapshot(24000)
        items = snapshot["items"]
        cases = [
            ("LED module", "LED", 100), ("LEDX Skin Transilluminator", "LEDX", 200),
            ("Medical LED controller", "", 300), ("Tactical railed mount", "", 400),
        ]
        ids = [f"{number:024x}" for number in range(1, len(cases) + 1)]
        for item_id, (name, short_name, price) in zip(ids, cases):
            items[item_id] = {"id": item_id, "name": name, "shortName": short_name, "price": price}
        for number in range(5, 47):
            item_id = f"{number:024x}"
            items[item_id] = {"id": item_id, "name": f"Railed attachment {number}", "price": 500 + number}
        self.catalog._accept("regular", snapshot, "", True)
        self.filter("led")
        self.assertEqual([row["id"] for row in page._visible_rows[:3]], ids[:3])
        self.assertTrue(page.next.isEnabled())
        page.next.click()
        self.assertTrue(page.previous.isEnabled())
        page.previous.click()
        page.table.setCurrentCell(1, 0)
        self.assertEqual(page._selected_id, ids[1])

        page.sort.setCurrentText("Flea price")
        self.assertEqual(page._selected_id, ids[1])
        self.assertGreater(page.offset, 0)
        self.assertEqual([row["price"] for row in page._visible_rows],
                         sorted((row["price"] for row in page._visible_rows), reverse=True))
        self.filter("ledx")
        self.assertEqual(page._selected_id, ids[1])
        self.assertEqual(page.offset, 0)
        self.assertEqual(self.refresh.call_count, 1)

    def test_header_sorts_filtered_snapshot_before_paging_and_syncs_combo(self):
        page = self.page
        items = {}
        for n in range(1, 88):
            item_id = f"{n:024x}"
            items[item_id] = {
                "id": item_id, "name": f"Fixture {n:02}", "price": n * 101 if n <= 85 else None,
                "trader": {"trader": "Fixture Trader", "price_rub": (86 - n) * 97} if n <= 85 else None,
            }
        self.catalog._accept("regular", {"downloaded": int(time.time()), "items": items}, "", True)
        self.filter("fixture")
        self.catalog._accept("regular", None, "Offline fixture", True)
        self.assertIn("Offline", page.source.text())
        calls = self.api.call_count
        header = page.table.horizontalHeader()

        def click(column, expected, direction):
            x = header.sectionViewportPosition(column) + header.sectionSize(column) // 2
            QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, header.height() // 2))
            self.assertEqual(page.sort.currentData(), expected)
            self.assertTrue(header.isSortIndicatorShown())
            self.assertEqual(header.sortIndicatorSection(), column)
            self.assertEqual(header.sortIndicatorOrder(), direction)

        asc, desc = Qt.SortOrder.AscendingOrder, Qt.SortOrder.DescendingOrder
        click(0, "name_asc", asc)
        self.assertEqual(page._visible_rows[0]["name"], "Fixture 01")
        click(0, "name_desc", desc)
        self.assertEqual(page._visible_rows[0]["name"], "Fixture 87")
        click(1, "flea_desc", desc)
        self.assertEqual(page.offset, 0)
        self.assertEqual([row["price"] for row in page._visible_rows], [n * 101 for n in range(85, 45, -1)])
        page.next.click()
        page.next.click()
        self.assertEqual([row["price"] for row in page._visible_rows[-2:]], [None, None])
        click(1, "flea_asc", asc)
        self.assertEqual(page.offset, 0)
        self.assertEqual(page._visible_rows[0]["price"], 101)
        page.next.click()
        page.next.click()
        self.assertEqual([row["price"] for row in page._visible_rows[-2:]], [None, None])

        click(2, "trader_desc", desc)
        self.assertEqual(page._visible_rows[0]["name"], "Fixture 01")
        page.next.click()
        page.next.click()
        self.assertTrue(all(row["trader"] is None for row in page._visible_rows[-2:]))
        click(2, "trader_asc", asc)
        self.assertEqual(page._visible_rows[0]["name"], "Fixture 85")
        page.next.click()
        page.next.click()
        self.assertTrue(all(row["trader"] is None for row in page._visible_rows[-2:]))
        page.table.setCurrentCell(1, 0)
        selected = page._selected_id
        click(1, "flea_desc", desc)
        self.assertEqual(page._selected_id, selected)
        self.assertEqual(page.name.text(), items[selected]["name"])

        page.sort.setCurrentIndex(0)
        self.assertFalse(header.isSortIndicatorShown())
        self.assertEqual(self.api.call_count, calls)
        self.assertEqual(self.refresh.call_count, 1)
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.assertEqual(self.window.mode.currentText(), "PvE")
        self.assertFalse(any(row["id"] in items for row in page._visible_rows))

    def test_quote_age_uses_mode_scan_and_survives_offline_refresh(self):
        page = self.page
        now = datetime.now(timezone.utc)
        regular = self.snapshot(24000)
        regular["items"][ITEM]["scan"] = (now - timedelta(minutes=45)).isoformat()
        pve = self.snapshot(30000)
        pve["items"][ITEM]["scan"] = (now - timedelta(hours=3)).isoformat()
        self.catalog._accept("regular", regular, "", True)
        self.catalog._accept("pve", pve, "", True)
        self.filter("BLT")
        label = page.values["scan"]
        self.assertIn("45 min ago · May be stale", label.text())
        self.assertNotIn("font-weight", label.styleSheet())
        self.window.mode.setCurrentIndex(self.window.mode.findData("pve"))
        self.assertIn("3 h ago · Old quote", label.text())
        self.assertIn("font-weight: bold", label.styleSheet())
        page.refresh_button.click()
        self.catalog._accept("pve", None, "Offline", True)
        self.assertIn("Old quote", label.text())
        self.assertIn("cached prices", page.source.text())
        self.assertEqual(page.values["price"].text(), "30,000 ₽")

        for scan in (None, "invalid"):
            pve["items"][ITEM]["scan"] = scan
            self.catalog._accept("pve", pve, "", True)
            self.assertEqual(label.text(), "Age unknown")
            self.assertFalse(label.styleSheet())
        pve["items"][ITEM]["scan"] = (now - timedelta(minutes=5)).isoformat()
        self.catalog._accept("pve", pve, "", True)
        self.assertIn("5 min ago", label.text())
        self.assertFalse(label.styleSheet())
        self.assertEqual(page._selected_id, ITEM)

    def test_missing_quote_thumbnail_and_layout(self):
        page = self.page
        self.filter("fixture other")
        self.assertEqual(page._selected_id, OTHER)
        self.assertEqual(page.values["price"].text(), "—")
        self.assertEqual(page.values["slots"].text(), "—")
        self.filter("BLT")
        pixmap = QPixmap(32, 16)
        pixmap.fill(QColor("green"))
        self.thumbnails.remember_item(ITEM, pixmap)
        for width, height in ((850, 550), (1280, 720), (1920, 1080)):
            with self.subTest(size=(width, height)):
                self.window.resize(width, height)
                self.app.processEvents()
                page._load_icons()
                screen = self.window.screen().availableGeometry()
                self.assertGreaterEqual(self.window.width(), min(width, screen.width()))
                self.assertGreaterEqual(self.window.height(), min(height, screen.height() - 40))
                if self.app.platformName() == "offscreen":
                    self.assertEqual(self.window.size().toTuple(), (width, height))
                self.assertEqual(page.table.horizontalScrollBar().maximum(), 0)
                self.assertGreater(page.table.columnWidth(0), 70)
                self.assertTrue(page.open_button.isVisible())
                self.assertEqual(page.image.pixmap().width(), 32)
                self.assertEqual(page.image.pixmap().height(), 16)
                self.assertNotEqual(page.table.item(0, 0).icon().cacheKey(), page._placeholder.cacheKey())


    def await_usage(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        self.fail(self.page.usage_panel.details.text())

    def test_pmc_usage_shares_index_and_refreshes_after_progress_and_catalog_changes(self):
        window, page = self.window, self.page
        pmc = window.pmc_page
        panel = page.usage_panel
        tasks = [
            quest("Fixture quest", objective("deliver", 3, (ITEM,), fir=True)),
            quest("Future quest", objective("later", 2, (ITEM,)), minPlayerLevel=40),
        ]
        supplemental = {task["id"]: {} for task in tasks}
        self.enterContext(patch("app.ui.my_pmc_page.load_requirements", return_value=supplemental))
        self.enterContext(patch.object(pmc.hideout.catalog, "ensure"))
        for mode in ("regular", "pve"):
            window.cache.save_tasks(mode, tasks)
        stations = list(planner(tier(1, 2, dependencies=({"station": DEPENDENCY, "level": 1},)),
                                tier(2, 4, fir=True)).stations.values())
        for upgrade in stations[0]["levels"]:
            for material in upgrade["items"]:
                material["id"] = ITEM
        pmc.hideout.catalog._set_data("regular", stations, time.time())
        window.progress.set_quest_status("pve", "Fixture quest", "completed")
        pmc.refresh()
        self.filter("BLT")
        self.await_usage(lambda: "Fixture quest" in panel.details.text() and "Generator" in panel.details.text())
        text = panel.details.text()
        for label in ("Quest Requirements", "Hideout Requirements", "Current", "Future", "Available",
                      "Required 3", "FIR: Required", "Next upgrade", "Blocked", "Later upgrade"):
            self.assertIn(label, text)
        detail_scroll = page.findChild(QScrollArea)
        for width, height in ((850, 550), (1280, 720), (1920, 1080)):
            with self.subTest(size=(width, height)):
                window.resize(width, height)
                self.app.processEvents()
                self.assertEqual(detail_scroll.horizontalScrollBar().maximum(), 0)
                self.assertEqual(page.table.horizontalScrollBar().maximum(), 0)
                self.assertGreater(panel.details.width(), 115)
                self.assertLessEqual(panel.details.geometry().right(), panel.width())
                if width == 850:
                    self.assertGreater(detail_scroll.verticalScrollBar().maximum(), 0)
                if self.app.platformName() == "offscreen":
                    self.assertEqual(window.size().toTuple(), (width, height))
        first = panel._future
        for _ in range(3):
            self.filter("fixture other")
            self.assertIn("No known pending quest or hideout requirements.", panel.details.text())
            self.filter("BLT")
        self.assertIs(panel._future, first)
        self.assertIs(pmc._build_needed_report()[0], first.result())
        self.assertEqual(self.refresh.call_count, 1)
        self.catalog._accept("regular", None, "Offline", True)
        self.assertIn("Offline", page.source.text())
        self.assertIn("Fixture quest", panel.details.text())

        window.progress.set_quest_status("regular", "Fixture quest", "active")
        window._refresh_progress_views()
        self.await_usage(lambda: "Active · Required 3" in panel.details.text())
        self.assertIsNot(panel._future, first)
        window.progress.set_hideout_level("regular", STATION, 1)
        pmc.invalidate_needed_items("regular")
        self.await_usage(lambda: "Generator · Level 2" in panel.details.text())
        self.assertNotIn("Generator · Level 1", panel.details.text())
        link = panel._links.index(("hideout", STATION))
        panel.details.linkActivated.emit(str(link))
        self.assertIs(window.stack.currentWidget(), pmc)
        self.assertIs(pmc.sections.currentWidget(), pmc.hideout)
        self.assertEqual(pmc.hideout._selected(), STATION)
        window.open_page("flea")

        pmc.hideout.catalog._set_data("regular", [], time.time())
        pmc.hideout.catalog.stations_changed.emit("regular")
        self.await_usage(lambda: "Catalog unavailable." in panel.details.text())
        self.assertNotIn("Generator", panel.details.text())

        window.mode.setCurrentIndex(window.mode.findData("pve"))
        self.await_usage(lambda: "Future quest" in panel.details.text())
        self.assertNotIn("Fixture quest", panel.details.text())
        self.assertIn("Hideout Requirements", panel.details.text())
        self.assertIn("Catalog unavailable.", panel.details.text())
        self.assertEqual(window.progress.get_quest_statuses("pve"), {"Fixture quest": "completed"})
        self.assertEqual(window.progress.get_quest_statuses("regular"), {"Fixture quest": "active"})

        link = panel._links.index(("quest", "Future quest"))
        panel.details.linkActivated.emit(str(link))
        self.assertIs(window.stack.currentWidget(), pmc)
        self.assertEqual(pmc._selected_quest_id, "Future quest")

    def test_usage_reports_missing_catalogs_without_saying_no_requirements(self):
        panel = self.page.usage_panel
        self.filter("BLT")
        self.await_usage(lambda: panel.details.text().count("Catalog unavailable.") == 2)
        self.assertNotIn("No known pending quest or hideout requirements.", panel.details.text())


class QuoteAgeTests(TestCase):
    def test_thresholds_and_unusable_timestamps(self):
        now = datetime(2026, 11, 26, 20, 0, tzinfo=timezone.utc)
        for delta, status in (
            (timedelta(seconds=5), "Just now"),
            (timedelta(minutes=30), "30 min ago"),
            (timedelta(minutes=30, seconds=1), "May be stale"),
            (timedelta(hours=2), "May be stale"),
            (timedelta(hours=2, seconds=1), "Old quote"),
        ):
            with self.subTest(delta=delta):
                text, _ = _quote_age((now - delta).isoformat(), now)
                self.assertTrue(text.endswith(status), text)
        for timestamp in (None, "invalid", "2026-11-26T19:00:00", "2026-11-26T20:00:01Z"):
            self.assertEqual(_quote_age(timestamp, now), ("Age unknown", ""))
