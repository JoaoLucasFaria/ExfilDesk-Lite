"""Flea pricing schema, gross comparison inputs and offline cache behavior."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from app.services import flea_market_prices as market


ITEM = "57347c5b245977448d35f6e1"
OTHER = "a" * 24
PEACEKEEPER = "5935c25fb3acc3127c3d8cd9"
THERAPIST = "54cb57776803fa99248b456e"
TRANSLATIONS = {f"{ITEM} Name": "Fixture metal bolts", f"{ITEM} ShortName": "BLT"}


def payload(price=24000, **changes):
    return {"data": {"fleaMarket": {"enabled": True}, "items": {
        ITEM: {
            "id": ITEM, "name": f"{ITEM} Name", "shortName": f"{ITEM} ShortName",
            "normalizedName": "fixture-metal-bolts",
            "width": 2, "height": 3, "lastLowPrice": price, "avg24hPrice": 26000,
            "lastScan": "2026-11-26T17:58:02.000Z", "updated": "2026-11-26T17:59:02.000Z",
            "basePrice": 999, "types": ["barter"], "sellToTrader": [
                {"trader": THERAPIST, "price": 9000, "priceRUB": 9000, "currency": "RUB"},
                {"trader": PEACEKEEPER, "price": 120, "priceRUB": 12000, "currency": "USD"},
            ], "buyFromTrader": [{"trader": THERAPIST, "priceRUB": 50000}],
            **changes,
        },
        OTHER: {"id": OTHER, "normalizedName": "fixture-other", "basePrice": 777, "width": 0, "height": 1},
    }}}


class FleaMarketPricingTests(TestCase):
    def test_real_schema_last_low_average_dimensions_and_currency(self):
        item = market.parse_market(payload(), TRANSLATIONS)[ITEM]
        self.assertEqual((item["name"], item["shortName"]), ("Fixture metal bolts", "BLT"))
        self.assertEqual((item["price"], item["average"], item["slots"]), (24000, 26000, 6))
        self.assertIn("17:58:02", item["scan"])
        self.assertEqual(item["trader"], {"trader": "Peacekeeper", "price_rub": 12000})
        self.assertEqual(market.gross_per_slot(item), 4000)

    def test_missing_price_dimensions_and_restrictions(self):
        rows = market.parse_market(payload(price=0, width=True, types=["noFlea"]))
        self.assertTrue(rows[ITEM]["restricted"])
        self.assertIsNone(rows[ITEM]["average"])
        for key in rows:
            self.assertIsNone(rows[key]["price"])
            self.assertIsNone(market.gross_per_slot(rows[key]))
        quoted = market.parse_market(payload(width=-1))[ITEM]
        self.assertEqual(quoted["price"], 24000)
        self.assertIsNone(market.gross_per_slot(quoted))
        disabled = payload()
        disabled["data"]["fleaMarket"]["enabled"] = False
        self.assertIsNone(market.parse_market(disabled)[ITEM]["price"])
        with self.assertRaises(ValueError):
            market.parse_market({"data": {"items": {}}})

    def test_mode_cache_ttl_and_offline_preserve_last_valid_snapshot(self):
        with TemporaryDirectory() as directory:
            regular = Path(directory) / "regular.json"
            pve = Path(directory) / "pve.json"
            notify = Mock()

            def respond(url):
                if url.endswith("_en"):
                    return {"data": TRANSLATIONS}
                return payload(price=30000 if "/pve/" in url else 24000)

            with patch.object(market, "_fetch_json", side_effect=respond) as fetch, patch.object(
                market.time, "time", return_value=100000,
            ):
                market._refresh("regular", regular, None, False, notify)
                market._refresh("pve", pve, None, False, notify)
                self.assertEqual(fetch.call_count, 4)
                self.assertIsNone(market._read_cache(regular, "pve"))
                self.assertEqual(market._read_cache(regular, "regular")["items"][ITEM]["price"], 24000)
                self.assertEqual(market._read_cache(pve, "pve")["items"][ITEM]["price"], 30000)
                market._refresh("regular", regular, None, False, notify)
                self.assertEqual(fetch.call_count, 4)
            before = regular.read_bytes()
            notify.reset_mock()
            with patch.object(market, "_fetch_json", side_effect=OSError("No connection")) as fetch, patch.object(
                market.time, "time", return_value=100601,
            ):
                market._refresh("regular", regular, None, False, notify)
                fetch.assert_called_once_with(f"{market.SOURCE}/regular/items")
            cached, failed = [call.args for call in notify.call_args_list]
            self.assertEqual(cached[1]["items"][ITEM]["price"], 24000)
            self.assertEqual(failed, ("regular", None, "No connection", True))
            self.assertEqual(regular.read_bytes(), before)

    def test_deduplicates_refresh_and_keeps_responses_in_their_mode(self):
        with TemporaryDirectory() as directory, patch.object(market, "Thread") as worker:
            catalog = market.FleaMarketPrices(directory)
            catalog.ensure("regular")
            catalog.ensure("regular", force=True)
            catalog.ensure("pve")
            self.assertEqual(worker.call_count, 2)
            pve = {"downloaded": 1, "items": market.parse_market(payload(price=30000))}
            regular = {"downloaded": 1, "items": market.parse_market(payload())}
            catalog._accept("pve", pve, "", True)
            catalog._accept("regular", regular, "", True)
            catalog._accept("pve", None, "Offline", True)
            self.assertIs(catalog.snapshot("pve"), pve)
            self.assertIs(catalog.snapshot("regular"), regular)
            self.assertEqual(catalog.error("pve"), "Offline")
            self.assertFalse(catalog.error("regular"))
