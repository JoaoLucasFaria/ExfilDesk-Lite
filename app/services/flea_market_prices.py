"""Compact, mode-specific snapshots of Tarkov.dev Flea Market quotes."""

from datetime import datetime
from http.client import HTTPException
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Thread
import time

from PySide6.QtCore import QObject, Signal, Slot

from app.models.game_modes import SEASON_URL, api_mode, is_seasonal, require_active_season, valid_profile_mode
from app.services.item_search_index import ITEM_ID_RE
from app.services.trader_price_catalog import _fetch_json, parse_trader_prices
from app.services.traders import TRADER_NAMES


SOURCE = "https://json.tarkov.dev"
TTL = 600
NAMES_TTL = 86400
MAX_CACHE_BYTES = 8 * 1024 * 1024
MODES = ("regular", "pve")


def _integer(value):
    return value if type(value) is int and 0 < value <= 2**53 else None


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.isoformat() if parsed.tzinfo is not None else None
    except ValueError:
        return None


def _label(value):
    return value.strip() if isinstance(value, str) and 0 < len(value.strip()) <= 250 else ""


def parse_market(payload, translations=None, previous=None):
    """Keep only the fields needed for search, comparison and source attribution."""
    data = payload.get("data") if isinstance(payload, dict) else None
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, dict) or not items or len(items) > 20000:
        raise ValueError("Unexpected Tarkov.dev items response.")
    market = data.get("fleaMarket")
    enabled = not (isinstance(market, dict) and market.get("enabled") is False)
    traders = {key: {"name": name} for key, name in TRADER_NAMES.items()}
    trader_prices = parse_trader_prices(payload, traders)
    names = translations or {}
    previous = previous or {}
    result = {}
    for item_id, item in items.items():
        if not isinstance(item_id, str) or not ITEM_ID_RE.fullmatch(item_id) or not isinstance(item, dict):
            continue
        if item.get("id", item_id) != item_id:
            continue
        old = previous.get(item_id, {})
        name = _label(names.get(item.get("name"))) if isinstance(item.get("name"), str) else ""
        short = _label(names.get(item.get("shortName"))) if isinstance(item.get("shortName"), str) else ""
        slug = _label(item.get("normalizedName"))
        name = name or old.get("name") or slug.replace("-", " ") or "Unknown item"
        types = item.get("types")
        restricted = not enabled or (isinstance(types, list) and "noFlea" in types)
        width, height = _integer(item.get("width")), _integer(item.get("height"))
        offers = trader_prices.get(item_id.lower(), ())
        result[item_id] = {
            "id": item_id, "name": name, "shortName": short or old.get("shortName", ""),
            "price": None if restricted else _integer(item.get("lastLowPrice")),
            "average": None if restricted else _integer(item.get("avg24hPrice")),
            "scan": _timestamp(item.get("lastScan")),
            "slots": width * height if width and height and max(width, height) <= 100 else None,
            "restricted": restricted, "min_level": _integer(item.get("minLevelForFlea")),
            "trader": offers[0] if offers else None,
        }
    if not result:
        raise ValueError("Tarkov.dev returned no valid items.")
    return result


def _read_cache(path, mode):
    try:
        if path.stat().st_size > MAX_CACHE_BYTES:
            return None
        data = json.loads(path.read_bytes())
        rows = data.get("items") if isinstance(data, dict) else None
        if (not isinstance(rows, dict) or not rows or len(rows) > 20000 or data.get("version") != 1
                or data.get("mode") != mode or not _integer(data.get("downloaded"))
                or data["downloaded"] > time.time() + 86400
                or (not _integer(data.get("names_at")) and data.get("names_at") != 0)):
            return None
        for key, row in rows.items():
            if (not ITEM_ID_RE.fullmatch(key) or not isinstance(row, dict) or row.get("id") != key
                    or not _label(row.get("name")) or not isinstance(row.get("shortName"), str)
                    or type(row.get("restricted")) is not bool):
                return None
            for field in ("price", "average", "slots", "min_level"):
                if row.get(field) is not None and not _integer(row[field]):
                    return None
            if row.get("scan") is not None and not _timestamp(row["scan"]):
                return None
            trader = row.get("trader")
            if trader is not None and (not isinstance(trader, dict) or not _label(trader.get("trader"))
                                       or not _integer(trader.get("price_rub"))):
                return None
        return data
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def _write_cache(path, snapshot):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
        candidate = Path(stream.name)
        try:
            raw = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if len(raw) <= MAX_CACHE_BYTES:
                stream.write(raw)
                stream.close()
                candidate.replace(path)
        finally:
            stream.close()
            candidate.unlink(missing_ok=True)


def _refresh(mode, path, cached, force, emit):
    """Run disk IO, HTTP and bulk parsing away from Qt's GUI thread."""
    if cached is None:
        cached = _read_cache(path, mode)
        if cached:
            cached["from_disk"] = True
            emit(mode, cached, "", False)
    if cached and not force and time.time() - cached["downloaded"] < TTL:
        emit(mode, cached, "", True)
        return
    try:
        if is_seasonal(mode):
            require_active_season(_fetch_json(SEASON_URL), mode)
        names_at = cached["names_at"] if cached else 0
        translations = {}
        if time.time() - names_at >= NAMES_TTL:
            try:
                response = _fetch_json(f"{SOURCE}/{api_mode(mode)}/items_en")
                if isinstance(response, dict) and isinstance(response.get("data"), dict):
                    translations = response["data"]
                    if translations:
                        names_at = int(time.time())
            except (OSError, ValueError, HTTPException, EOFError):
                pass
        payload = _fetch_json(f"{SOURCE}/{api_mode(mode)}/items")
        if is_seasonal(mode):
            require_active_season(_fetch_json(SEASON_URL), mode)
        rows = parse_market(payload, translations, cached["items"] if cached else None)
        snapshot = {"version": 1, "mode": mode, "downloaded": int(time.time()),
                    "names_at": names_at, "items": rows}
        try:
            _write_cache(path, snapshot)
        except OSError:
            # A read-only cache directory does not prevent an online lookup.
            pass
        emit(mode, snapshot, "", True)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, HTTPException, EOFError) as error:
        emit(mode, None, str(error) or "Market download failed.", True)


class FleaMarketPrices(QObject):
    """Share compact snapshots with the GUI and deduplicate requests per mode."""

    updated = Signal(str)
    _received = Signal(str, object, str, bool)

    def __init__(self, cache_dir, parent=None):
        super().__init__(parent)
        self.cache_dir = Path(cache_dir)
        self._snapshots = {}
        self._loading = set()
        self._errors = {}
        self._received.connect(self._accept)

    def snapshot(self, mode):
        return self._snapshots.get(mode)

    def loading(self, mode):
        return mode in self._loading

    def error(self, mode):
        return self._errors.get(mode, "")

    def ensure(self, mode, *, force=False):
        if not valid_profile_mode(mode) or self.loading(mode):
            return
        snapshot = self.snapshot(mode)
        if not force and (self.error(mode) or snapshot and time.time() - snapshot["downloaded"] < TTL):
            return
        self._loading.add(mode)
        self._errors.pop(mode, None)
        path = self.cache_dir / f"flea_market_{mode}.json"
        Thread(target=_refresh, args=(mode, path, snapshot, force, self._publish),
               daemon=True, name=f"FleaMarket-{mode}").start()
        self.updated.emit(mode)

    def _publish(self, *args):
        try:
            self._received.emit(*args)
        except RuntimeError:
            pass  # Window closed while the worker was running.

    @Slot(str, object, str, bool)
    def _accept(self, mode, snapshot, error, finished):
        if snapshot is not None:
            self._snapshots[mode] = snapshot
        if finished:
            self._loading.discard(mode)
        if error:
            self._errors[mode] = error
        self.updated.emit(mode)


def gross_per_slot(item):
    price, slots = item.get("price"), item.get("slots")
    return price / slots if price is not None and slots else None
