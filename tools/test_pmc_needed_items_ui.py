"""Needed Items inventory, virtual list, filtering, and visible thumbnail behavior."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.models.pmc_item_inventory import ItemInventory, item_shortage
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.models.quest_status import ACTIVE, COMPLETED
from app.services.item_thumbnails import ItemThumbnails
from app.services.progress_manager import ProgressManager, sqlite3
from app.ui.my_pmc_needed_items_page import MyPMCNeededItemsPage
from tools.audit_pmc_counters import ROOT, load_catalog
from tools.test_pmc_needed_items import (
    DEPENDENCY, ITEM, OTHER_ITEM, STATION, THIRD_ITEM, failure, objective, planner, prerequisite, quest, tier,
)


class ItemInventoryTests(TestCase):
    def test_sqlite_persists_only_edits_and_distinguishes_zero_from_unknown(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "progress.db"
            progress = ProgressManager(path)
            progress.set_completed("regular", "legacy-quest", True)
            self.assertEqual(progress.get_item_inventory("regular"), {})
            progress.set_item_inventory("regular", ITEM.upper(), ItemInventory(0, 0))
            progress.set_item_inventory("regular", OTHER_ITEM, ItemInventory(3, None))
            progress.set_item_inventory("pve", ITEM, ItemInventory(4, 2))
            reopened = ProgressManager(path)
            self.assertTrue(reopened.get_state("regular", "legacy-quest")["completed"])
            self.assertEqual(reopened.get_item_inventory("regular"),
                             {ITEM: ItemInventory(0, 0), OTHER_ITEM: ItemInventory(3, None)})
            self.assertEqual(reopened.get_item_inventory("pve"), {ITEM: ItemInventory(4, 2)})
            reopened.set_item_inventory("regular", ITEM, None)
            self.assertNotIn(ITEM, reopened.get_item_inventory("regular"))
            self.assertIn(ITEM, reopened.get_item_inventory("pve"))

    def test_invalid_counts_and_ids_are_rejected_and_sqlite_enforces_the_bound(self):
        for pair in ((4, 5), (2, -1), (-1, None), (False, 0), (2, True), (2**31, 0)):
            with self.subTest(counts=pair), self.assertRaises(ValueError):
                ItemInventory(*pair)
        with TemporaryDirectory() as directory:
            manager = ProgressManager(Path(directory) / "progress.db")
            with self.assertRaises(ValueError):
                manager.set_item_inventory("regular", "invalid", ItemInventory(0, 0))
            with closing(sqlite3.connect(manager.database_path)) as db:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO pmc_item_inventory VALUES ('regular', ?, 1, 2)", (ITEM,))

    def test_shortage_allocates_fir_once_and_uses_excess_fir_for_common_demand(self):
        state = NeededItemsProfile("regular", quest_statuses={"current": ACTIVE},
                                   objective_progress={"current": {"c": 2}})
        report = calculate_needed_items(state, [
            quest("current", objective("c", 5, fir=True)),
            quest("future", objective("f", 4)),
        ])
        item = report.for_item(ITEM)
        for counts, expected in ((ItemInventory(7, 2), (1, 1)),
                                 (ItemInventory(6, 5), (1, 0)), (ItemInventory(3, 3), (4, 0))):
            with self.subTest(counts=counts):
                result = item_shortage(counts, item.current, item.future)
                self.assertEqual((result.units, result.fir_units), expected)
        self.assertEqual(item_shortage(None, item.current).state, "not_recorded")
        self.assertEqual(item_shortage(ItemInventory(7, None), item.current).state, "fir_not_recorded")
        self.assertEqual(item_shortage(ItemInventory(4, None), item.future).units, 0)


class NeededItemsTabTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.progress = ProgressManager(self.root / "progress.db")
        self.quests = [
            quest("Bandage delivery", objective("give", 5, fir=True)),
            quest("Future work", objective("give", 2, (OTHER_ITEM,))),
            quest("Alternative plates", objective("give", 5, (OTHER_ITEM, THIRD_ITEM), fir=True)),
        ]
        self.progress.set_quest_status("regular", "Bandage delivery", ACTIVE)
        self.progress.set_objective_progress("regular", "Bandage delivery", "give", 2)
        self.names = {ITEM: "Field bandage", OTHER_ITEM: "Plate", THIRD_ITEM: "Alt plate"}
        self.hideout = None
        self.page = None
        self.builds = 0

    def open_page(self, thumbnails=None):
        def build():
            self.builds += 1
            state = NeededItemsProfile.from_progress(self.progress, self.page.mode)
            return calculate_needed_items(state, self.quests, hideout=self.hideout,
                                          item_names=self.names), self.names, []

        self.page = MyPMCNeededItemsPage(self.progress, build, thumbnails=thumbnails)
        self.addCleanup(self.page.close)
        self.page.invalidate("regular")
        self.page.resize(1040, 600)
        self.assertEqual(self.builds, 0)
        self.page.show()
        self.app.processEvents()

    def enter(self, counter, text):
        counter.spin.setFocus()
        counter.spin.selectAll()
        QTest.keyClicks(counter.spin, text)
        QTest.keyClick(counter.spin, Qt.Key.Key_Return)
        self.app.processEvents()

    def test_direct_entry_buttons_confirmed_zero_and_clamp_feedback(self):
        self.open_page()
        self.assertEqual(self.page.editor.owned.spin.text(), "Not recorded")
        self.assertEqual(self.progress.get_item_inventory("regular"), {})
        self.enter(self.page.editor.owned, "0")
        self.assertEqual(self.progress.get_item_inventory("regular")[ITEM], ItemInventory(0, 0))
        self.page.editor.owned.plus.click()
        self.enter(self.page.editor.owned, "14")
        self.enter(self.page.editor.owned, "-3")
        self.assertEqual(self.progress.get_item_inventory("regular")[ITEM].owned, 14)
        self.enter(self.page.editor.fir, "12")
        self.enter(self.page.editor.fir, "99")
        self.assertEqual(self.progress.get_item_inventory("regular")[ITEM], ItemInventory(14, 12))
        self.assertIn("cannot exceed Owned", self.page.editor.message.text())
        self.enter(self.page.editor.owned, "4")
        self.assertEqual(self.progress.get_item_inventory("regular")[ITEM], ItemInventory(4, 4))
        self.assertIn("adjusted to 4", self.page.editor.message.text())
        self.assertFalse(self.page.editor.fir.plus.isEnabled())
        self.page.editor.fir.minus.click()
        self.page.editor.owned.minus.click()
        self.assertEqual(self.progress.get_item_inventory("regular")[ITEM], ItemInventory(3, 3))
        self.page.editor.clear.click()
        self.assertEqual(self.progress.get_item_inventory("regular"), {})
        self.assertEqual(self.page.editor.owned.spin.text(), "Not recorded")
        self.assertEqual(self.builds, 1)

    def test_mode_switch_clears_selection_and_never_edits_the_previous_mode(self):
        self.open_page()
        self.page.editor.owned.plus.click()
        self.assertIsNone(self.progress.get_item_inventory("regular")[ITEM].fir)
        self.page.invalidate("pve")
        self.assertFalse(self.page.editor.owned.plus.isEnabled())
        self.app.processEvents()
        self.page.search.setText(ITEM)
        self.assertEqual(self.page.editor.owned.spin.text(), "Not recorded")
        self.page.editor.owned.plus.click()
        self.page.editor.owned.plus.click()
        self.assertEqual(self.progress.get_item_inventory("pve")[ITEM].owned, 2)
        self.page.invalidate("regular")
        self.app.processEvents()
        self.assertEqual(self.page.editor.owned.spin.value(), 1)

    def test_filter_search_sort_selection_and_conditional_pool_details(self):
        self.open_page()
        self.assertEqual(self.page.sections[1].rows[0].item_id, ITEM)
        self.assertEqual(self.page._selected_id, ITEM)
        self.assertIn("Remaining 3", self.page.details.toPlainText())
        self.page.sections[2].cards[OTHER_ITEM].click()
        self.assertEqual(self.page._selected_id, OTHER_ITEM)
        self.assertTrue(self.page.sections[2].cards[OTHER_ITEM].isChecked())
        self.page.need_filter.setCurrentText("FIR required")
        self.assertEqual(sum(len(s.rows) for s in self.page.sections.values()), 3)
        self.page.need_filter.setCurrentText("Needs Verification")
        self.page.search.setText("alt plate")
        self.assertEqual(self.page._selected_id, THIRD_ITEM)
        self.assertRegex(self.page.details.toPlainText(), r"Total Known Need\s+Verify")
        self.assertIn("Remaining across accepted items 5", self.page.details.toPlainText())
        self.page.origin.setCurrentText("Hideout")
        self.assertEqual(sum(len(s.rows) for s in self.page.sections.values()), 0)
        self.assertEqual(self.builds, 1)

    def test_splitter_stacks_at_narrow_width_and_preserves_selection(self):
        self.open_page()
        self.assertEqual(self.page.splitter.orientation(), Qt.Orientation.Horizontal)
        self.page.resize(600, 600)
        self.app.processEvents()
        self.assertEqual(self.page.splitter.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(self.page._selected_id, ITEM)
        self.page.resize(980, 600)
        self.app.processEvents()
        self.assertEqual(self.page.splitter.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(self.builds, 1)

    def test_card_shows_its_priority_need_and_summary_separates_missing(self):
        self.quests += [
            quest("pre", taskRequirements=[prerequisite("Future work")]),
            quest("future", objective("more", 4), taskRequirements=[prerequisite("pre")]),
        ]
        self.progress.set_item_inventory("regular", ITEM, ItemInventory(3, 3))
        self.open_page()
        p1_card = self.page.sections[1].cards[ITEM]
        self.assertIn("Need Now 3", p1_card.text())
        self.assertIn("Total 7", p1_card.text())
        self.assertNotIn(ITEM, {row.item_id for row in self.page.sections[3].rows})
        self.assertRegex(self.page.details.toPlainText(), r"Missing Now\s+0")
        self.assertRegex(self.page.details.toPlainText(), r"Missing Total\s+4")
        self.page.editor.owned.plus.click()
        self.assertIs(self.page.sections[1].cards[ITEM], p1_card)
        self.assertEqual(self.page.rows[ITEM].section, 1)
        self.assertRegex(self.page.details.toPlainText(), r"Missing Total\s+3")
        self.assertEqual(self.builds, 1)

    def test_completion_removes_demands_preserves_counts_and_coalesces_updates(self):
        self.hideout = planner(tier(1, 3))
        self.progress.set_hideout_level("regular", STATION, 0)
        self.progress.set_hideout_level("regular", DEPENDENCY, 0)
        self.progress.set_item_inventory("regular", ITEM, ItemInventory(9, 1))
        self.open_page()
        self.assertIn("Bandage delivery", self.page.details.toPlainText())
        self.assertIn("Generator", self.page.details.toPlainText())
        self.progress.set_quest_status("regular", "Bandage delivery", COMPLETED)
        self.page.invalidate()
        self.progress.set_hideout_level("regular", STATION, 1)
        self.page.invalidate()
        self.app.processEvents()
        self.page.need_filter.setCurrentText("Recorded Counts")
        self.assertIn("No pending needs", self.page.details.toPlainText())
        self.assertEqual(self.progress.get_item_inventory("regular")[ITEM], ItemInventory(9, 1))
        self.assertEqual(self.builds, 2)
        self.page.editor.clear.click()
        self.assertNotIn(ITEM, self.page.rows)

    def test_reusable_exclusive_ambiguous_and_missing_items_have_honest_labels(self):
        self.names = {}
        self.quests = [
            quest("Bandage delivery", objective("give", 5, fir=True),
                  objective("give", 8, (OTHER_ITEM,), fir=True)),
            quest("Rival A", objective("a", 1, (THIRD_ITEM,)), failConditions=[failure("Rival B")]),
            quest("Rival B", objective("b", 1, (THIRD_ITEM,))),
            quest("Equipment quest", {"id": "shoot", "type": "shoot", "usingWeapon": ["1" * 24]}),
        ]
        self.open_page()
        self.page.search.setText(ITEM)
        self.assertEqual(self.page.title.text(), "Unknown item")
        self.assertEqual(self.page.title.toolTip(), f"Item ID: {ITEM}")
        self.page._toggle_source(QUrl("source:0"))
        self.assertIn("No uniquely matched delivery count", self.page.details.toPlainText())
        self.assertIsNone(self.page.rows[ITEM].section)
        self.page.search.setText(THIRD_ITEM)
        self.page._toggle_source(QUrl("source:0"))
        self.assertIn("Competing paths", self.page.details.toPlainText())
        self.assertIsNone(self.page.rows[THIRD_ITEM].section)
        self.page.search.setText("1" * 24)
        self.assertIn("Reusable Equipment", self.page.details.toPlainText())
        self.assertIsNone(self.page.rows[OTHER_ITEM].section)
        self.assertTrue(self.page.editor.fir.isHidden())
        self.assertEqual(self.page.rows["1" * 24].plan.known.remaining.exact, 0)

    def test_verification_groups_and_filter_preserve_search_for_context(self):
        self.quests += [
            quest("Verify trader", objective("unconfirmed", items=("1" * 24,)), trader="Prapor"),
            quest("Context", objective("look for", items=("2" * 24,), kind="findItem")),
            quest("Equipment", {"id": "use", "type": "shoot", "usingWeapon": ["3" * 24]}),
        ]
        self.open_page()
        self.assertFalse(self.page.sections[None].heading.isChecked())
        self.assertFalse(self.page.sections[None].cards)
        self.assertEqual(self.page.rows["2" * 24].section, "context")
        self.assertEqual(self.page.rows["3" * 24].section, "reusable")
        self.page.need_filter.setCurrentText("Needs Verification")
        self.page.reason_filter.setCurrentIndex(self.page.reason_filter.findData("trader"))
        self.assertEqual([row.item_id for row in self.page.sections[None].rows], ["1" * 24])
        self.page.need_filter.setCurrentText("All Needs")
        self.page.search.setText("3" * 24)
        self.assertEqual(self.page._selected_id, "3" * 24)
        self.assertIn("3" * 24, self.page.sections["reusable"].cards)

    def test_currencies_have_independent_totals_and_open_the_original_source(self):
        rubles, dollars = "5449016a4bdc2d6f028b456f", "5696686a4bdc2da3298b456a"
        self.quests += [
            quest("Pay roubles", objective("pay", 30_000, items=(rubles,))),
            quest("Pay dollars", objective("pay", 300, items=(dollars,))),
        ]
        self.open_page()
        self.assertEqual({row.item_id for row in self.page.currency.rows}, {rubles, dollars})
        self.assertFalse({rubles, dollars} & {row.item_id for row in self.page.sections[2].rows})
        self.page.need_filter.setCurrentText("Currency")
        for item_id, amount, title in ((rubles, "30,000", "Pay roubles"), (dollars, "300", "Pay dollars")):
            button, _, total = self.page.currency._slots[item_id]
            self.assertEqual(total.text(), amount)
            button.click()
            self.assertIn(title, self.page.details.toPlainText())
            self.assertEqual(self.page.title.toolTip(), f"Item ID: {item_id}")
            self.assertNotIn(item_id, self.page.details.toPlainText())

    def test_visible_rows_only_and_cached_thumbnail_reused_offline(self):
        self.quests = [quest("many", *(objective(str(value), items=(f"{value:024x}",))
                                      for value in range(1, 1300)))]
        images = ItemThumbnails(self.root / "thumbs", network=object())
        request = Mock(wraps=images.request)
        requests = []
        with patch.object(images, "request", request), patch.object(
            images, "_download", side_effect=lambda url, callback: requests.append((url, callback))
        ):
            self.open_page(images)
            self.app.processEvents()
            section = self.page.sections[2]
            self.assertEqual(len(section.rows), 1299)
            self.assertEqual(len(section.cards), section.PAGE_SIZE)
            cards = list(section.cards.values())
            self.assertGreater(self.page.scroll.verticalScrollBar().maximum(), 0)
            self.assertGreaterEqual(cards[section._columns].y(), cards[0].y() + cards[0].height())
            self.assertLess(request.call_count, 30)
            self.assertEqual(len(requests), 4)
            first = section.rows[0].item_id
            pixmap = QPixmap(128, 128)
            pixmap.fill(Qt.GlobalColor.red)
            images.remember_item(first, pixmap)
            offline = ItemThumbnails(self.root / "thumbs")
            self.assertFalse(offline.request(first).isNull())
            self.assertTrue(offline.request("invalid").isNull())
            section.next_button.click()
            self.assertNotIn(first, section.cards)
            section.heading.click()
            self.assertFalse(section.cards)
            section.heading.click()
            self.assertEqual(len(section.cards), section.PAGE_SIZE)

    def test_full_catalogs_build_once_and_filter_without_evaluation(self):
        for mode in ("regular", "pve"):
            if not (ROOT / "cache" / f"tasks_{mode}.json").exists():
                self.skipTest("Full quest caches are optional.")
        self.quests = load_catalog("regular")
        start = perf_counter()
        self.open_page()
        self.assertGreater(len(self.page.rows), 1000)
        self.assertLess(perf_counter() - start, 5.0)
        self.quests = load_catalog("pve")
        self.page.invalidate("pve")
        self.app.processEvents()
        self.assertGreater(len(self.page.rows), 1000)
        for query in ("key", "5991b51486f77447b112d44f", "", "no such item"):
            self.page.search.setText(query)
        self.assertEqual(self.builds, 2)
