"""Local Companion item search and mode-specific personal pins."""

import json

from PySide6.QtCore import QObject, QSettings, Signal

from app.models.game_modes import is_seasonal, valid_profile_mode
from app.services.item_search_index import ITEM_ID_RE, search_index


RESULT_LIMIT = 6
PIN_PREFIX = "companion/item_pins/"


def best_trader_resale(item, trader_prices, mode):
    if "trader" in item:
        return item["trader"]
    offers = trader_prices.offers_for(mode, item["id"])
    return offers[0] if offers else None


class CompanionItems(QObject):
    """Use the same price and image services as the main window."""

    pins_changed = Signal(str)

    def __init__(self, settings, prices, trader_prices, search_catalog, item_catalog, thumbnails, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.prices = prices
        self.trader_prices = trader_prices
        self.search_catalog = search_catalog
        self.item_catalog = item_catalog
        self.thumbnails = thumbnails
        self._search_sources = None
        self._search_rows = []
        self._identities = {}

    def pins(self, mode):
        if not valid_profile_mode(mode):
            return {}
        try:
            raw = json.loads(self.settings.value(PIN_PREFIX + mode, "", type=str))
        except (ValueError, TypeError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {item_id.lower(): name for item_id, name in raw.items()
                if ITEM_ID_RE.fullmatch(item_id) and isinstance(name, str) and name.strip()}

    def set_pinned(self, mode, item_id, name, enabled):
        if (not valid_profile_mode(mode) or not isinstance(item_id, str)
                or not ITEM_ID_RE.fullmatch(item_id)):
            return
        item_id = item_id.lower()
        pins = self.pins(mode)
        if enabled:
            pins[item_id] = name.strip()[:250] or item_id
        else:
            pins.pop(item_id, None)
        self.settings.setValue(PIN_PREFIX + mode, json.dumps(pins, ensure_ascii=False))
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            raise OSError("Could not save Companion item pins.")
        self.pins_changed.emit(mode)

    def _items(self, mode):
        snapshot = self.prices.snapshot(mode)
        return snapshot["items"] if snapshot else {}

    def _prepare_search(self, mode):
        snapshot = self.prices.snapshot(mode)
        identities = () if is_seasonal(mode) else self.search_catalog.items
        if (self._search_sources is not None and snapshot is self._search_sources[0]
                and identities is self._search_sources[1]):
            return
        self._search_sources = (snapshot, identities)
        self._identities = {row["id"]: row for row in identities}
        items = snapshot["items"] if snapshot else {}
        rows = []
        for item_id, row in items.items():
            identity = self._identities.get(item_id)
            if identity and (not row.get("shortName") or not row.get("name")):
                row = {**row, "name": row.get("name") or identity["name"],
                       "shortName": row.get("shortName") or identity["shortName"]}
            rows.append(row)
        rows.extend(row for item_id, row in self._identities.items() if item_id not in items)
        self._search_rows = rows

    def search(self, mode, query):
        if not query.strip():
            return []
        self._prepare_search(mode)
        return search_index(self._search_rows, query)[:RESULT_LIMIT]

    def item_for_pin(self, mode, item_id, name):
        self._prepare_search(mode)
        return (self._items(mode).get(item_id) or self._identities.get(item_id)
                or {"id": item_id, "name": name})

    def name(self, item):
        return self.item_catalog.names.get(item["id"]) or item["name"]

    def best_trader(self, mode, item):
        return best_trader_resale(item, self.trader_prices, mode)
