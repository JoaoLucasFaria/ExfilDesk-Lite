"""Mode-aware Hideout construction material requirements.

Shared, offline-capable construction catalog for Items and My PMC.
Player levels and inventory stay outside this catalog.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
import re
import time
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Callable
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, Signal

from app.models.game_modes import api_mode, is_seasonal, valid_profile_mode
from app.services.item_recipe_catalog import _items, _valid_id, _first, parse_station_names

API_ROOT = "https://api.tarkov-stammtisch.de/api"
OFFICIAL_ROOT = "https://json.tarkov.dev"
MODES = {"regular", "pve"}
CACHE_VERSION = 4
CACHE_TTL = 24 * 60 * 60
CACHE_MAX_BYTES = 750_000


STASH_ID = "5d484fc0654e76006657e0ab"
DEFECTIVE_WALL_ID = "637b39f02e873739ec490215"
_STATION_ICON_PATH = re.compile(r"/station-[a-z0-9_-]+\.(?:png|webp)", re.IGNORECASE)


def station_icon_url(value: object) -> str:
    """Accept the station thumbnails published by the catalog's asset host."""
    if not isinstance(value, str):
        return ""
    try:
        parts = urlsplit(value)
        if (parts.scheme == "https" and parts.netloc == "assets.tarkov.dev"
                and _STATION_ICON_PATH.fullmatch(parts.path) and not (parts.query or parts.fragment)):
            return value
    except ValueError:
        pass
    return ""


def _records(payload: object) -> list[dict]:
    data = payload
    if isinstance(data, dict) and "data" in data:
        data = data["data"]
    if isinstance(data, dict) and "stations" in data:
        data = data["stations"]
    if isinstance(data, list) and all(isinstance(row, dict) for row in data):
        return data
    if isinstance(data, dict) and all(isinstance(row, dict) for row in data.values()):
        return [dict(row, id=row.get("id", key)) for key, row in data.items()]
    raise ValueError(f"Unexpected Hideout data type: {type(data).__name__}")


def _levels(value: object) -> list[dict]:
    if isinstance(value, list) and all(isinstance(entry, dict) for entry in value):
        return value
    if isinstance(value, dict) and all(isinstance(entry, dict) for entry in value.values()):
        return [dict(entry, level=entry.get("level", int(key) if str(key).isdigit() else None))
                for key, entry in value.items()]
    return []


_REQUIREMENT_FIELDS = {
    "station": ("stationLevelRequirements", "stationRequirements"),
    "trader": ("traderRequirements",),
    "skill": ("skillRequirements",),
    "task": ("taskRequirements",),
}
_MATERIAL_FIELDS = ("itemRequirements", "requiredItems", "itemsRequired", "constructionItems", "items")
_KNOWN_FIELDS = {*_MATERIAL_FIELDS, *(key for keys in _REQUIREMENT_FIELDS.values() for key in keys)}


def _materials(raw):
    """Keep quantities and FIR flags attached to each individual requirement."""
    if isinstance(raw, dict) and isinstance(raw.get("items"), (list, dict)):
        raw = raw["items"]
    if isinstance(raw, dict):
        raw = [raw] if any(key in raw for key in ("item", "itemId", "id")) else [
            {"item": key, "count": value} for key, value in raw.items()
        ]
    if not isinstance(raw, list):
        return [], True
    items = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        normalized = _items([entry])
        if len(normalized) != 1 or normalized[0]["count"] is None:
            continue
        row = normalized[0]
        attributes = entry.get("attributes")
        nested = attributes.get("foundInRaid") if isinstance(attributes, dict) else None
        direct = entry.get("foundInRaid")
        flags = {flag for flag in (nested, direct) if type(flag) is bool}
        material = {"id": row["id"], "count": row["count"],
                    "found_in_raid": next(iter(flags)) if len(flags) == 1 else None}
        if row.get("name"):
            material["name"] = row["name"]
        if isinstance(attributes, dict) and any(key != "foundInRaid" and value
                                                for key, value in attributes.items()):
            material["attributes_to_verify"] = True
        items.append(material)
    return items, len(items) != len(raw)


def parse_hideout_requirements(payload: object) -> list[dict]:
    """Extract published levels. Preserve incomplete and unrecognized gates for verification."""
    records = _records(payload)
    if not records:
        raise ValueError("No Hideout stations in API response")
    result = []
    seen_stations = set()
    for station in records:
        station_id = _first(station, "id", "stationId", "_id")
        if not _valid_id(station_id):
            raise ValueError("Invalid Hideout station ID")
        station_id = station_id.lower()
        if station_id in seen_stations:
            raise ValueError("Duplicate Hideout station ID")
        seen_stations.add(station_id)
        raw_levels = _levels(_first(station, "levels", "stationLevels", "upgrades"))
        if not raw_levels:
            raise ValueError("No published levels for a Hideout station")
        levels = []
        seen_levels = set()
        for entry in raw_levels:
            level = _first(entry, "level", "stationLevel", "id")
            if isinstance(level, str) and level.isdecimal():
                level = int(level)
            if type(level) is not int or level < 1 or level in seen_levels:
                raise ValueError("Invalid or duplicate Hideout upgrade level")
            seen_levels.add(level)
            item_rows, incomplete_items = _materials(_first(entry, *_MATERIAL_FIELDS))
            verify = []
            if incomplete_items:
                verify.append("Material list or quantities are incomplete")
            other = {}
            for target, keys in _REQUIREMENT_FIELDS.items():
                value = _first(entry, *keys)
                if isinstance(value, (list, dict)):
                    other[target] = value
                elif target != "task" or any(key in entry for key in keys):
                    verify.append(f"{target.capitalize()} requirements are missing or invalid")
            for key, value in entry.items():
                if "requirement" in key.lower() and key not in _KNOWN_FIELDS and value not in (None, [], {}):
                    verify.append(f"Unsupported requirement field ({key})")
            minimum_pmc = entry.get("minPlayerLevel")
            if minimum_pmc is not None:
                other["pmc_level"] = minimum_pmc
            duration = _first(entry, "constructionTime", "duration", "constructionTimeSeconds")
            levels.append({
                "level": level, "items": item_rows, "other": other, "verify": verify,
                "construction_time": duration if type(duration) is int and duration >= 0 else None,
            })
        raw_name = _first(station, "name", "stationName", "title", "nameId")
        raw_name = raw_name.strip() if isinstance(raw_name, str) else ""
        readable = (raw_name if raw_name and not raw_name.startswith("hideout_area_")
                    and not _valid_id(raw_name) else "")
        # The first Stash tier is provided by the game. The edition's actual
        # starting tier is still selected by the player.
        minimum = int(station_id == STASH_ID or station.get("normalizedName") == "stash"
                      or readable.casefold() == "stash")
        result.append({
            "station_id": station_id, "name_key": raw_name, "station_name": readable,
            "minimum_level": minimum, "levels": sorted(levels, key=lambda row: row["level"]),
            "icon_url": station_icon_url(station.get("imageLink")),
            "review_initial_level": (station_id == DEFECTIVE_WALL_ID
                                     or station.get("normalizedName") == "defective-wall"
                                     or readable.casefold() == "defective wall"),
        })
    if not any(level["items"] for station in result for level in station["levels"]):
        if all(any(level["verify"] for level in station["levels"]) for station in result):
            raise ValueError("No verified Hideout materials or complete upgrade requirements in response")
    return result


def index_hideout_items(stations: list[dict]) -> dict[str, list[dict]]:
    index = defaultdict(list)
    for station in stations:
        station_id = station["station_id"]
        station_name = station.get("station_name") or ""
        for level in station["levels"]:
            grouped = {}
            for entry in level["items"]:
                item_id = entry["id"]
                if item_id not in grouped:
                    grouped[item_id] = {"station_id": station_id,
                                        "station_name": station_name,
                                        "level": level["level"],
                                        "count": 0, "found_in_raid": None}
                grouped[item_id]["count"] += entry["count"]
                flag = entry.get("found_in_raid")
                if flag is True:
                    grouped[item_id]["found_in_raid"] = True
                elif flag is False and grouped[item_id]["found_in_raid"] is None:
                    grouped[item_id]["found_in_raid"] = False
            for item_id, entry in grouped.items():
                index[item_id].append(entry)
    for rows in index.values():
        rows.sort(key=lambda x: (x["station_id"], x["level"]))
    return dict(index)


def _read(path: Path | bytes, mode: str) -> tuple[list[dict] | None, dict]:
    try:
        if isinstance(path, bytes):
            raw = path
        else:
            if path.stat().st_size > CACHE_MAX_BYTES:
                return None, {}
            raw = path.read_bytes()
        if len(raw) > CACHE_MAX_BYTES:
            return None, {}
        payload = json.loads(raw.decode("utf-8"))
        version = payload.get("version")
        stations = payload.get("stations")
        stamp = payload.get("fetched_at")
        if (version not in (2, 3, CACHE_VERSION) or not isinstance(stations, list) or not stations
                or type(stamp) not in (int, float) or not 0 <= stamp <= time.time() + CACHE_TTL):
            return None, {}
        if version >= 3 and payload.get("mode") != mode:
            return None, {}
        ids = set()
        for station in stations:
            station_id = station["station_id"]
            if (not _valid_id(station_id) or station_id in ids or not isinstance(station["levels"], list)
                    or not station["levels"]):
                return None, {}
            ids.add(station_id)
            levels = set()
            for level in station["levels"]:
                tier = level["level"]
                duration = level.get("construction_time")
                if (type(tier) is not int or tier < 1 or tier in levels
                        or not isinstance(level["items"], list)
                        or not isinstance(level.get("other", {}), dict)
                        or (duration is not None and (type(duration) is not int or duration < 0))):
                    return None, {}
                levels.add(tier)
                for item in level["items"]:
                    flag = item.get("found_in_raid")
                    if (not _valid_id(item["id"]) or type(item["count"]) not in (int, float)
                            or not 0 < item["count"] < float("inf")
                            or (flag is not None and type(flag) is not bool)):
                        return None, {}
                    if not isinstance(item.get("name"), str):
                        item.pop("name", None)
                if version == 2:
                    level["verify"] = ["Legacy snapshot may omit requirements. Refresh Hideout data"]
                elif not isinstance(level.get("verify"), list) or not all(
                    isinstance(value, str) for value in level["verify"]
                ):
                    return None, {}
            station["levels"].sort(key=lambda row: row["level"])
            label = station.get("station_name")
            station["station_name"] = label.strip() if isinstance(label, str) else ""
            station["minimum_level"] = int(station_id == STASH_ID or station.get("minimum_level") == 1
                                           or station["station_name"].casefold() == "stash")
            station["review_initial_level"] = (station.get("review_initial_level") is True
                                               or station_id == DEFECTIVE_WALL_ID
                                               or station["station_name"].casefold() == "defective wall")
            station["icon_url"] = station_icon_url(station.get("icon_url"))
        meta = {key: payload[key] for key in ("source", "revision") if isinstance(payload.get(key), str)}
        return stations, {**meta, "version": version, "mode": mode, "fetched_at": float(stamp)}
    except (OSError, TypeError, AttributeError, ValueError, KeyError):
        return None, {}


def _write(path: Path, stations: list[dict], metadata: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp",
                            delete=False) as output:
        temporary = Path(output.name)
        try:
            json.dump({**metadata, "stations": stations}, output, ensure_ascii=False, separators=(",", ":"))
        except BaseException:
            output.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


class ItemHideoutRequirements(QObject):
    """Keep game-specific Hideout requirements isolated and cached."""
    stations_changed = Signal(str)

    def __init__(self, api, cache_dir: Path, *, bundle=None, prefer_bundle=False):
        super().__init__()
        self.api = api
        self.cache_dir = Path(cache_dir)
        self._prefer_bundle = prefer_bundle
        self._stations: dict[str, list[dict]] = {}
        self._index: dict[str, dict[str, list[dict]]] = {}
        self._metadata: dict[str, dict] = {}
        self._loading: set[str] = set()
        self._errors: dict[str, str] = {}
        self._listeners: dict[str, set[Callable[[], None]]] = {}
        self._failed_at: dict[str, float] = {}
        for mode in MODES:
            records, meta = (None, {}) if prefer_bundle else _read(self._path(mode), mode)
            if records is None and bundle is not None:
                records, meta = _read(bundle.files[self._path(mode).name], mode)
                if records is not None:
                    meta["bundled"] = True
                    if prefer_bundle:
                        meta["installed_snapshot"] = bundle.snapshot
                        meta["installed_revision"] = bundle.revision
            if records is not None:
                self._set_data(mode, records, meta["fetched_at"], meta)

    def _path(self, mode: str) -> Path:
        return self.cache_dir / f"item_hideout_requirements_{mode}.json"

    def _set_data(self, mode: str, stations: list[dict], timestamp: float, metadata=None) -> None:
        self._stations[mode] = stations
        self._index[mode] = index_hideout_items(stations)
        self._metadata[mode] = metadata or {"mode": mode, "fetched_at": timestamp}

    def ensure(self, mode: str, on_updated: Callable[[], None], force: bool = False) -> None:
        if not valid_profile_mode(mode) or (self._prefer_bundle and not is_seasonal(mode)):
            return
        if is_seasonal(mode) and mode not in self._stations and mode not in self._failed_at:
            records, metadata = _read(self._path(mode), mode)
            if records is not None:
                self._set_data(mode, records, metadata["fetched_at"], metadata)
        if mode in self._loading:
            self._listeners[mode].add(on_updated)
            return
        if not force and mode in self._stations and (
            self._metadata[mode].get("bundled") or not self.is_stale(mode)
        ):
            return
        if not force and mode in self._failed_at and time.time() - self._failed_at[mode] < 60:
            return
        self._loading.add(mode)
        self._listeners[mode] = {on_updated}
        self._errors.pop(mode, None)

        def finish(stations: list[dict] | None, error: str | None, source: str = "") -> None:
            self._loading.discard(mode)
            if error is None and stations is not None:
                stamp = time.time()
                content = json.dumps(stations, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                meta = {"version": CACHE_VERSION, "mode": mode, "fetched_at": stamp,
                        "source": source, "revision": sha256(content.encode("utf-8")).hexdigest()}
                self._set_data(mode, stations, stamp, meta)
                self._failed_at.pop(mode, None)
                try:
                    _write(self._path(mode), stations, meta)
                except OSError as exc:
                    self._errors[mode] = f"Cannot save offline snapshot: {exc}"
            else:
                self._errors[mode] = str(error or "Unknown Hideout data error")
                self._failed_at[mode] = time.time()
            if error is None and stations is not None:
                self.stations_changed.emit(mode)
            for callback in self._listeners.pop(mode):
                callback()

        def apply_names(stations: list[dict], names: dict[str, str]) -> list[dict]:
            for station in stations:
                label = names.get(station["station_id"], "")
                if isinstance(label, str) and label.strip():
                    station["station_name"] = label.strip()
            return stations

        def receive_english(stations: list[dict], base: object, translations: object,
                            error: str | None, source: str) -> None:
            names = parse_station_names(base, translations) if error is None else {}
            # Use the matching English snapshot first. REST supplies labels
            # only for matching IDs that still lack a name.
            missing = {station["station_id"] for station in stations
                       if not (names.get(station["station_id"]) or station.get("station_name"))}
            if not missing or is_seasonal(mode):
                finish(apply_names(stations, names), None, source)
                return

            def rest_received(rest: object, rest_error: str | None) -> None:
                if rest_error is None:
                    try:
                        rest_names = parse_station_names(rest)
                        for station_id in missing:
                            if station_id in rest_names:
                                names[station_id] = rest_names[station_id]
                    except (ValueError, TypeError):
                        pass
                # Requirements remain usable even when labels are unavailable.
                finish(apply_names(stations, names), None, source)

            self.api.get_json(f"{API_ROOT}/hideout?lang=en", rest_received)

        def received(data: object, error: str | None, source: str, *, primary: bool) -> None:
            if error is None:
                try:
                    stations = parse_hideout_requirements(data)
                except (ValueError, TypeError, KeyError) as exc:
                    error = str(exc)
            if error is not None:
                if primary and not is_seasonal(mode):
                    mirror = f"{API_ROOT}/v2/{mode}/hideout"
                    self.api.get_json(mirror, lambda payload, err: received(payload, err, mirror, primary=False))
                else:
                    finish(None, error)
                return
            def english_received(english, err):
                receive_english(stations, data, english, err, source)

            if is_seasonal(mode):
                self.api.get_profile_json(mode, f"{source}_en", english_received)
            else:
                self.api.get_json(f"{source}_en", english_received)

        source = f"{OFFICIAL_ROOT}/{api_mode(mode)}/hideout"

        def initial_received(data, error):
            received(data, error, source, primary=True)

        if is_seasonal(mode):
            self.api.get_profile_json(mode, source, initial_received)
        else:
            self.api.get_json(source, initial_received)

    def is_stale(self, mode: str) -> bool:
        meta = self._metadata.get(mode, {})
        return meta.get("version") != CACHE_VERSION or time.time() - meta["fetched_at"] >= CACHE_TTL

    def metadata(self, mode: str) -> dict:
        return dict(self._metadata.get(mode, {}))

    def status(self, mode: str) -> str:
        if mode in self._loading:
            return "refreshing" if mode in self._stations else "loading"
        if mode in self._stations:
            return "stale" if mode in self._errors or self.is_stale(mode) else "ready"
        if mode in self._errors:
            return "error"
        return "empty"

    def for_item(self, mode: str, item_id: str) -> list[dict]:
        return self._index.get(mode, {}).get(item_id.lower(), [])

    def stations(self, mode: str) -> list[dict]:
        """Return the mode-specific construction records."""
        return self._stations.get(mode, [])

    def error(self, mode: str) -> str:
        return self._errors.get(mode, "")
