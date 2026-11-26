"""Search and personal pin persistence through the shared Companion catalog."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from PySide6.QtCore import QSettings

from app.services.companion_items import CompanionItems, RESULT_LIMIT


TETRIZ = "1" * 24
INTEL = "2" * 24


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
