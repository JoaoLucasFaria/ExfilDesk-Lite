"""Flea Market tests through the desktop navigation and shared image cache."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time
from unittest import TestCase
from unittest.mock import patch

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from app.services.flea_market_prices import parse_market
from app.ui.main_window import TarkovWikiLite
from tools.test_flea_market_prices import ITEM, OTHER, TRANSLATIONS, payload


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
        self.assertEqual(page.mode_label.text(), "PvE")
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
        self.assertEqual(window.items_page.mode_combo.currentData(), "pve")
        self.assertTrue(any(f"/items/{ITEM}?" in args.args[0] for args in self.api.call_args_list))
        self.assertEqual(window.progress.get_quest_statuses("regular"), {ITEM: "active"})
        self.assertEqual(window.progress.get_quest_statuses("pve"), {OTHER: "completed"})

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
