"""Season-qualified recipe caches, source schemas and Items access checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication

from app.services.item_recipe_catalog import (
    GENERIC_DOGTAG, ItemRecipeCatalog, offer_availability, parse_recipes,
)
from app.services.trader_price_catalog import (
    TraderPriceCatalog, _download_in_background, parse_purchase_offers, parse_trader_prices,
)
from app.ui.main_window import TarkovWikiLite
from tools.test_seasonal_pvp import FIRST, SECOND, metadata

PRODUCT, MATERIAL, STATION, QUEST, RECIPE = (char * 24 for char in "12345")
TRADER = "5a7c2eca46aef81a7ca2145d"


def crafts():
    return {"data": [{
        "id": RECIPE, "station": STATION, "level": 2, "duration": 7200,
        "taskUnlock": QUEST, "gameEditions": [], "requiredQuestItems": [],
        "requiredItems": [{"item": MATERIAL, "count": 4, "attributes": {"tool": True}}],
        "productItem": {"item": PRODUCT, "count": 3},
    }]}


def barters():
    return {"data": [{
        "id": RECIPE, "trader": TRADER, "minTraderLevel": 3, "taskUnlock": None,
        "buyLimit": 2, "requiredItems": [{"item": MATERIAL, "count": 12}],
        "offeredItem": {"item": PRODUCT, "count": 1},
    }]}


def market_payloads():
    return (
        {"data": {"items": {PRODUCT: {"buyFromTrader": [
            {"trader": TRADER, "price": 800, "priceRUB": 900, "currency": "USD",
             "minTraderLevel": 3, "taskUnlock": QUEST, "buyLimit": 4},
            {"trader": TRADER, "priceRUB": 200, "currency": "RUB", "taskUnlock": None},
        ], "sellToTrader": [{"trader": TRADER, "priceRUB": 120}]}}}},
        {"data": {TRADER: {"normalizedName": "mechanic", "levels": [
            {"level": 3, "requiredPlayerLevel": 25},
        ]}}},
    )


class SeasonalRecipeTests(TestCase):
    def test_payloads_and_requirements(self):
        data = crafts()
        data["data"].extend((data["data"][0], {"id": "invalid", "productItem": "invalid"}))
        recipe, = parse_recipes(data, "crafts")
        self.assertEqual((recipe["source_id"], recipe["level"], recipe["duration"], recipe["unlock_id"]),
                         (STATION, 2, 7200, QUEST))
        self.assertEqual((recipe["required"][0]["count"], recipe["required"][0]["reusable"]), (4, True))
        self.assertEqual(recipe["rewards"][0]["count"], 3)
        barter, = parse_recipes(barters(), "barters")
        self.assertEqual((barter["source"], barter["level"], barter["buy_limit"]), ("Mechanic", 3, 2))
        self.assertEqual((barter["required"][0]["count"], barter["rewards"][0]["count"]), (12, 1))
        special = barters()
        special["data"][0]["requiredItems"] = [{"item": GENERIC_DOGTAG, "count": 10, "attributes": {"minLevel": 15}}]
        row, = parse_recipes(special, "barters")
        self.assertEqual(row["required"][0]["min_level"], 15)
        self.assertTrue(row["special_requirements"])
        data = crafts()
        data["data"][0]["requiredItems"] = []
        self.assertEqual(parse_recipes(data, "crafts")[0]["required"], [])
        self.assertEqual(parse_recipes({"data": []}, "crafts"), [])
        with self.assertRaises(ValueError):
            parse_recipes({"data": {"schema": {"unexpected": []}}}, "crafts")
        gates = dict(location=STATION, minimum=2, quest=QUEST, quest_known=True)
        self.assertEqual(offer_availability({}, **gates)[0], "Unknown")
        self.assertEqual(offer_availability({"stations": {STATION: 1}}, **gates)[0], "Blocked")
        profile = {"stations": {STATION: 2}, "quests": {QUEST: "completed"}}
        self.assertEqual(offer_availability(profile, **gates)[0], "Available by known requirements")

    def test_season_cache_reload_and_rollback(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        api = Mock()
        catalog = ItemRecipeCatalog(api, root)
        catalog.ensure(FIRST, Mock())
        requests = api.get_profile_json.call_args_list
        self.assertEqual([(args[0], args[1]) for (args, _) in requests], [
            (FIRST, "https://json.tarkov.dev/pvp-season/crafts"),
            (FIRST, "https://json.tarkov.dev/pvp-season/barters"),
        ])
        requests[0].args[2](crafts(), None)
        requests[1].args[2](barters(), None)
        for kind in ("crafts", "barters"):
            self.assertTrue(catalog.recipes_for(FIRST, kind, MATERIAL, "using"))
            self.assertTrue(catalog.recipes_for(FIRST, kind, PRODUCT, "for"))
        offline_api = Mock()
        reopened = ItemRecipeCatalog(offline_api, root)
        reopened.ensure(FIRST, Mock())
        offline_api.get_profile_json.assert_not_called()
        reopened.ensure(FIRST, Mock(), force=True)
        for request in offline_api.get_profile_json.call_args_list:
            request.args[2](None, "offline")
        self.assertEqual(reopened.status(FIRST, "crafts"), "ready")
        self.assertEqual(reopened.error(FIRST, "crafts"), "Recipe source(s) failed: offline")
        reopened.ensure(SECOND, Mock())
        self.assertEqual(reopened.status(SECOND, "crafts"), "loading")
        self.assertFalse(reopened.recipes_for(SECOND, "crafts", PRODUCT, "for"))
        self.assertFalse(reopened.recipes_for("regular", "crafts", PRODUCT, "for"))

    def test_purchase_and_resale_use_independent_fields_and_shared_download(self):
        items, traders = market_payloads()
        purchases = parse_purchase_offers(items, traders)
        first, second = purchases[PRODUCT]
        self.assertEqual((first["price"], first["currency"], first["loyalty"], first["pmc_level"],
                          first["quest_id"], first["buy_limit"]), (800, "USD", 3, 25, QUEST, 4))
        self.assertIsNone(second["price"])
        self.assertEqual(parse_trader_prices(items, traders)[PRODUCT][0]["price_rub"], 120)
        self.assertEqual(parse_purchase_offers({"items": {PRODUCT: {"buyFromTrader": []}}}, traders), {})
        root = Path(self.enterContext(TemporaryDirectory()))
        app = QApplication.instance() or QApplication([])
        prices = TraderPriceCatalog(root)
        notify = Mock()
        resale = {**parse_trader_prices(items, traders), **{f"{i:024x}": [
            {"trader": "Mechanic", "price_rub": 1}
        ] for i in range(200)}}
        with patch("app.services.trader_price_catalog._fetch_json",
                   side_effect=(metadata(), traders, items, metadata())) as fetch, patch(
            "app.services.trader_price_catalog.parse_trader_prices", return_value=resale
        ):
            _download_in_background(FIRST, prices._path(FIRST), notify)
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(notify.call_args.args[-1], "")
        prices.ensure(FIRST, include_purchases=True)
        self.assertEqual(prices.purchases_for(FIRST, PRODUCT), purchases[PRODUCT])
        self.assertFalse(prices.is_loading(FIRST))
        self.assertFalse(prices.purchases_for(SECOND, PRODUCT))
        self.assertFalse(prices.purchases_for("regular", PRODUCT))
        app.processEvents()

    def test_native_items_view_uses_same_season_profile(self):
        app = QApplication.instance() or QApplication([])
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("app.ui.main_window.seed_catalogs"))
        api = self.enterContext(patch("app.services.tarkov_api.TarkovApi.get_json"))
        window = TarkovWikiLite(sandbox_root=root)
        self.addCleanup(window.close)
        self.addCleanup(window.deleteLater)
        window.season_lookup.click()
        api.call_args.args[1](metadata(), None)
        window.mode.setCurrentIndex(window.mode.findData(FIRST))
        window.cache.save_tasks(FIRST, [{"id": QUEST, "name": "Seasonal unlock"}])
        page = window.items_page
        self.enterContext(patch.object(page.trader_prices, "ensure"))
        self.enterContext(patch.object(page.recipes, "ensure"))
        self.enterContext(patch.object(page.hideout_requirements, "ensure"))
        for kind, payload in (("crafts", crafts()), ("barters", barters())):
            page.recipes._set_data((FIRST, kind), parse_recipes(payload, kind), 1)
        page.trader_prices._purchases[FIRST] = parse_purchase_offers(*market_payloads())
        page.trader_prices._purchase_stamps[FIRST] = 1
        window.progress.set_hideout_level(FIRST, STATION, 2)
        window.progress.set_quest_status(FIRST, QUEST, "completed")
        window.progress.set_hideout_level("regular", STATION, 1)
        details = "".join(page._recipe_html(PRODUCT, FIRST))
        self.assertIn("Craft this item (1)", details)
        self.assertIn("Get this item via barter (1)", details)
        self.assertIn("Seasonal unlock", details)
        self.assertIn("Available by known requirements", details)
        cash = "".join(page._purchase_offers_html(PRODUCT, FIRST))
        self.assertIn("800 USD", cash)
        self.assertIn("Price unverified", cash)
        self.assertNotIn("900", cash)
        window.mode.setCurrentIndex(window.mode.findData("regular"))
        self.assertIn("not been downloaded", "".join(page._recipe_html(PRODUCT, "regular")))
        self.assertIn("data is unavailable", "".join(page._purchase_offers_html(PRODUCT, "regular")))
        app.processEvents()
