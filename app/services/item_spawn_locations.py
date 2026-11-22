"""On-demand, read-only index of recorded loose-loot map positions.

This is NOT a list of guaranteed spawns, container loot tables, boss drops,
item rewards, or a full loot guide. Source: Tarkov Stammtisch REST views.
Only the compact item-ID/position index is cached on disk; requests are
asynchronous through the application's existing TarkovApi.get_json client.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

MAPS_URL = "https://api.tarkov-stammtisch.de/api/views/maps-list"
LOOT_URL = "https://api.tarkov-stammtisch.de/api/views/map-loose-loot"
_ID = re.compile(r"^[a-f0-9]{24}$")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CACHE_VERSION = 2
CACHE_TTL = 7 * 24 * 60 * 60
MAX_CACHE_BYTES = 8 * 1024 * 1024
MAX_MARKERS_PER_MAP = 100_000
MAX_MAPS = 50


def _valid_id(value: object) -> str:
    if isinstance(value, str) and _ID.fullmatch(value.lower()):
        return value.lower()
    return ""


def _valid_slug(value: object) -> bool:
    return isinstance(value, str) and len(value) <= 60 and bool(_SLUG.fullmatch(value))


def parse_maps(payload: object) -> list[tuple[str, str]]:
    """Parse the public maps-list view, keeping its validated display names."""
    records = payload
    if isinstance(payload, dict):
        records = payload.get("data", payload.get("maps"))
    if not isinstance(records, list):
        raise ValueError("Unexpected maps-list response")
    result = []
    seen = set()
    for row in records:
        if not isinstance(row, dict):
            continue
        slug = row.get("normalizedName")
        name = row.get("name")
        if not _valid_slug(slug) or not isinstance(name, str):
            continue
        name = name.strip()
        if not name or len(name) > 100 or slug in seen:
            continue
        seen.add(slug)
        result.append((name, slug))
    if not result or len(result) > MAX_MAPS:
        raise ValueError("No usable maps in maps-list response")
    return result


def _position(value: object) -> tuple[float, float, float] | None:
    if not isinstance(value, dict):
        return None
    coords = []
    for axis in ("x", "y", "z"):
        number = value.get(axis)
        if type(number) not in (int, float) or not math.isfinite(number):
            return None
        if abs(number) > 1_000_000:
            return None
        coords.append(round(float(number), 3))
    return tuple(coords)


def _loot_rows(payload: object) -> list[dict]:
    """Allow known REST/JSON map wrappers, not arbitrary nested structures."""
    current = payload
    for _ in range(4):
        if isinstance(current, list):
            if len(current) > MAX_MARKERS_PER_MAP:
                raise ValueError("Map has too many loot positions")
            if any(not isinstance(row, dict) for row in current):
                raise ValueError("Unexpected loose-loot position")
            return current
        if not isinstance(current, dict):
            break
        for key in ("lootLoose", "looseLoot", "loot", "positions", "points", "data", "map"):
            if isinstance(current.get(key), (list, dict)):
                current = current[key]
                break
        else:
            break
    raise ValueError("Unexpected loose-loot response format")


def parse_loose_loot(payload: object) -> dict[str, list[list[float]]]:
    """Index item IDs to recorded XYZ positions, without guessing loot types.

    Items may appear as ID strings or objects with an ``id`` property.
    If no usable marker can be understood in non-empty data, fail explicitly
    instead of misleadingly saying the map contains no such items.
    """
    rows = _loot_rows(payload)
    result: dict[str, list[list[float]]] = {}
    seen: dict[str, set[tuple[float, float, float]]] = {}
    interpreted = False
    provided_items = 0
    valid_items = 0
    for row in rows:
        items = None
        for key in ("items", "itemIds", "item_ids"):
            if key in row:
                items = row[key]
                break
        if not isinstance(items, list):
            continue
        position = _position(row.get("position", row.get("coordinates", row)))
        if position is None:
            continue
        interpreted = True
        for item in items:
            provided_items += 1
            item_id = _valid_id(item if isinstance(item, str) else item.get("id") if isinstance(item, dict) else None)
            if not item_id:
                continue
            valid_items += 1
            positions_seen = seen.setdefault(item_id, set())
            if position not in positions_seen:
                positions_seen.add(position)
                result.setdefault(item_id, []).append(list(position))
    if rows and not interpreted:
        raise ValueError("Unrecognized item IDs or coordinates in map markers")
    if provided_items and not valid_items:
        raise ValueError("Map markers contain items, but no valid item IDs were recognized")
    return result


class ItemSpawnLocations:
    """Download/cache the map-level index only when explicitly requested."""

    PARALLEL_REQUESTS = 3

    def __init__(self, api, cache_directory: Path | None = None) -> None:
        self.api = api
        self.cache_directory = Path(cache_directory) if cache_directory else None
        self.state = "idle"  # idle, loading, ready, partial, error
        self.maps: list[tuple[str, str]] = []
        self.index: dict[str, dict[str, list[list[float]]]] = {}
        self.map_stats: dict[str, tuple[int, int]] = {}
        self.errors: dict[str, str] = {}
        self._queue: deque[tuple[str, str]] = deque()
        self._inflight = 0
        self._generation = 0
        self._callback: Callable[[], None] | None = None
        self._manifest_warning = ""
        self._force_refresh = False

    @property
    def warning(self) -> str:
        return self._manifest_warning

    @property
    def checked_maps(self) -> int:
        return len(self.index) + len(self.errors) - len(set(self.index) & set(self.errors))

    @property
    def indexed_coverage(self) -> tuple[int, int, int]:
        """Maps with item markers, distinct (map, item) pairs, item/position pairs."""
        return (
            sum(points > 0 for _items, points in self.map_stats.values()),
            sum(items for items, _points in self.map_stats.values()),
            sum(points for _items, points in self.map_stats.values()),
        )

    def _set_index(self, slug: str, indexed: dict[str, list[list[float]]]) -> None:
        self.index[slug] = indexed
        self.map_stats[slug] = (
            len(indexed),
            sum(len(positions) for positions in indexed.values()),
        )

    def ensure(self, on_updated: Callable[[], None], force: bool = False) -> None:
        self._callback = on_updated
        if self.state == "loading":
            return
        if self.state != "idle" and not force:
            return
        self._generation += 1
        generation = self._generation
        self._force_refresh = force
        self.state = "loading"
        self.index.clear()
        self.map_stats.clear()
        self.maps.clear()
        self.errors.clear()
        self._manifest_warning = ""
        self._queue.clear()
        self._inflight = 0
        self.api.get_json(
            MAPS_URL,
            lambda data, error: self._on_maps(generation, data, error),
        )

    def _notify(self) -> None:
        if self._callback is not None:
            self._callback()

    def _cache_file(self, name: str) -> Path | None:
        if self.cache_directory is None or not _valid_slug(name):
            return None
        return self.cache_directory / f"where_to_find_{name}.json"

    def _read_cache(self, name: str, stale_ok: bool = False) -> dict | None:
        path = self._cache_file(name)
        if path is None:
            return None
        try:
            if path.stat().st_size > MAX_CACHE_BYTES:
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("version") != CACHE_VERSION:
                return None
            timestamp = data.get("saved_at")
            if type(timestamp) not in (float, int) or timestamp > time.time() + 60:
                return None
            if not stale_ok and time.time() - timestamp > CACHE_TTL:
                return None
            if name == "maps":
                return {"maps": parse_maps(data.get("maps"))}
            items = data.get("items")
            if not isinstance(items, dict) or len(items) > MAX_MARKERS_PER_MAP:
                return None
            clean = {}
            points_count = 0
            for iid, positions in items.items():
                if not _valid_id(iid) or not isinstance(positions, list):
                    return None
                output = []
                for coords in positions:
                    if not isinstance(coords, list) or len(coords) != 3:
                        return None
                    pos = _position(dict(zip(("x", "y", "z"), coords)))
                    if pos is None:
                        return None
                    output.append(list(pos))
                    points_count += 1
                    if points_count > MAX_MARKERS_PER_MAP:
                        return None
                clean[iid] = output
            return {"items": clean}
        except (OSError, ValueError, TypeError, AttributeError):
            return None

    def _write_cache(self, name: str, content: dict) -> None:
        path = self._cache_file(name)
        if path is None:
            return
        tmp = path.with_suffix(".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                {"version": CACHE_VERSION, "saved_at": time.time(), **content},
                ensure_ascii=False, separators=(",", ":"),
            )
            if len(payload.encode("utf-8")) > MAX_CACHE_BYTES:
                return
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            # Cache is optional: a read-only installation still works.
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def _on_maps(self, generation: int, data: object, error: str | None) -> None:
        if generation != self._generation:
            return
        if error:
            cached = self._read_cache("maps", stale_ok=True)
            if cached is None:
                self.state = "error"
                self.errors["maps"] = str(error)
                self._notify()
                return
            self._manifest_warning = "Map list could not be refreshed; using saved list"
            self.maps = cached["maps"]
        else:
            try:
                self.maps = parse_maps(data)
                self._write_cache("maps", {"maps": [
                    {"name": name, "normalizedName": slug} for name, slug in self.maps
                ]})
            except ValueError as exc:
                cached = self._read_cache("maps", stale_ok=True)
                if cached is None:
                    self.state = "error"
                    self.errors["maps"] = str(exc)
                    self._notify()
                    return
                self._manifest_warning = "Invalid map list response; using saved list"
                self.maps = cached["maps"]
        for name, slug in self.maps:
            cache = None if self._force_refresh else self._read_cache(slug)
            if cache is not None:
                self._set_index(slug, cache["items"])
            else:
                self._queue.append((name, slug))
        self._notify()
        self._pump(generation)

    def _pump(self, generation: int) -> None:
        if generation != self._generation:
            return
        while self._inflight < self.PARALLEL_REQUESTS and self._queue:
            _name, slug = self._queue.popleft()
            self._inflight += 1
            url = f"{LOOT_URL}?name={quote(slug, safe='')}"
            self.api.get_json(
                url,
                lambda data, error, slug=slug: self._on_loot(
                    generation, slug, data, error
                ),
            )
        if not self._queue and not self._inflight:
            if self.errors or self._manifest_warning:
                self.state = "partial" if self.index else "error"
            else:
                self.state = "ready"
            self._notify()

    def _on_loot(
        self, generation: int, slug: str, data: object, error: str | None
    ) -> None:
        if generation != self._generation:
            return
        self._inflight -= 1
        try:
            if error:
                raise ValueError(str(error))
            positions = parse_loose_loot(data)
            self._set_index(slug, positions)
            self._write_cache(slug, {"items": positions})
        except (TypeError, ValueError) as exc:
            cached = self._read_cache(slug, stale_ok=True)
            if cached is not None:
                self._set_index(slug, cached["items"])
                self.errors[slug] = f"Using older cached data: {exc}"
            else:
                self.errors[slug] = str(exc)
        self._notify()
        self._pump(generation)

    def for_item(self, item_id: str) -> list[dict]:
        iid = _valid_id(item_id)
        if not iid:
            return []
        return [
            {"name": name, "slug": slug, "positions": self.index[slug][iid]}
            for name, slug in self.maps
            if slug in self.index and iid in self.index[slug]
        ]
