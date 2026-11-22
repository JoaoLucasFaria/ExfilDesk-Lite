"""Non-destructive Where-to-Find source diagnostics.

Examples:
    python -m tools.diagnose_item_spawn_locations
    python -m tools.diagnose_item_spawn_locations --live --map factory

Only prints cache statistics and a small sample of public response keys;
never modifies or removes existing cache files.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.services.item_spawn_locations import (
    LOOT_URL,
    MAX_CACHE_BYTES,
    _loot_rows,
    parse_loose_loot,
)

DEFAULT_CACHE = Path(__file__).resolve().parents[1] / "cache" / "item_spawn_locations"
MAX_RESPONSE_BYTES = 24 * 1024 * 1024


def offline_summary(directory: Path) -> None:
    print("=== WHERE TO FIND / LOCAL CACHE ===")
    print(f"Cache: {directory}")
    if not directory.is_dir():
        print("No cache folder found. First load the map markers in the app.")
        return

    files = sorted(directory.glob("where_to_find_*.json"))
    if not files:
        print("No Where-to-Find cache files found.")
        return

    maps = []
    item_map_pairs = position_entries = 0
    invalid = []
    for path in files:
        if path.stat().st_size > MAX_CACHE_BYTES:
            invalid.append(path.name + " (too large)")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if path.name == "where_to_find_maps.json":
                print(f"Maps in manifest: {len(data.get('maps', []))}")
                print(f"Cache version: {data.get('version')}")
                continue
            items = data.get("items")
            if not isinstance(items, dict):
                raise ValueError("missing items dict")
            count = sum(len(positions) for positions in items.values() if isinstance(positions, list))
            slug = path.stem.removeprefix("where_to_find_")
            maps.append((slug, len(items), count))
            item_map_pairs += len(items)
            position_entries += count
        except (ValueError, OSError, TypeError) as exc:
            invalid.append(f"{path.name} ({exc})")

    print(f"Cached map files: {len(maps)}")
    print(f"Maps with indexed positions: {sum(c > 0 for _, _, c in maps)}")
    print(f"Map-item entries: {item_map_pairs}")
    print(f"Item-position records: {position_entries}")
    for slug, num_ids, num_pos in sorted(maps, key=lambda r: (-r[2], r[0])):
        print(f"  {slug}: {num_ids} item IDs / {num_pos} item-position records")
    if invalid:
        print("Unusable cache files:")
        for value in invalid:
            print("  " + value)
    if not position_entries:
        print("WARNING: no recorded item positions are indexed locally.")


def live_summary(slug: str) -> None:
    from urllib.parse import quote

    print(f"\n=== WHERE TO FIND / LIVE API: {slug} ===")
    url = f"{LOOT_URL}?name={quote(slug, safe='')}"
    req = Request(url, headers={"User-Agent": "TarkovWikiLite-WhereToFind-Diagnostic/1.1"})
    try:
        with urlopen(req, timeout=25) as response:
            print(f"HTTP: {response.status}")
            print(f"Content-Type: {response.headers.get('Content-Type')}")
            payload = response.read(MAX_RESPONSE_BYTES + 1)
            if len(payload) > MAX_RESPONSE_BYTES:
                print("Response is larger than diagnostic safety limit (24 MiB).")
                return
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        print(f"Live request failed: {exc}")
        return
    print(f"Response size: {len(payload)} bytes")
    try:
        data = json.loads(payload)
    except (UnicodeError, ValueError) as exc:
        print(f"Not valid JSON: {exc}")
        return

    print(f"Root type: {type(data).__name__}")
    if isinstance(data, dict):
        print(f"Root keys: {list(data)[:15]}")
    try:
        rows = _loot_rows(data)
        print(f"Marker rows: {len(rows)}")
        for row in rows[:2]:
            print(f"Example marker keys: {list(row)[:20]}")
            possible = next((row[key] for key in ('items', 'itemIds', 'item_ids') if key in row), None)
            if isinstance(possible, list):
                print(f"Example items list length: {len(possible)}")
                if possible:
                    first = possible[0]
                    print(f"Example item representation: {list(first)[:12] if isinstance(first, dict) else type(first).__name__}")
            pos = row.get('position', row.get('coordinates'))
            print(f"Example position representation: {list(pos)[:12] if isinstance(pos, dict) else type(pos).__name__}")
        parsed = parse_loose_loot(data)
        print(f"Parsed item IDs: {len(parsed)}")
        print(f"Parsed item-position records: {sum(len(positions) for positions in parsed.values())}")
    except (TypeError, ValueError) as exc:
        print(f"Parser could not interpret the response: {exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--live", action="store_true", help="also fetch one map from the public API")
    parser.add_argument("--map", default="factory", help="map slug used with --live (default: factory)")
    args = parser.parse_args()
    offline_summary(args.cache_dir)
    if args.live:
        import re
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.map) or len(args.map) > 40:
            parser.error("--map must be a valid map slug")
        live_summary(args.map)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
