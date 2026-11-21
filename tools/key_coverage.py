"""Inventory Tarkov keys against reviewed Key Details guides.

Run from the project root:
    python -m tools.key_coverage
    python -m tools.key_coverage --refresh
    python -m tools.key_coverage --offline

All-catalog scan is the default so unusual key/keycard types can be flagged
for review instead of silently excluded by the API's `type` filter.

Writes only to cache/. Never edits data/key_guides/ or game files.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.services.item_key_guides import get_key_guide, is_key_item, slug_for_name


ROOT = Path(__file__).resolve().parents[1]
GUIDE_DIR = ROOT / "data" / "key_guides"
CACHE_DIR = ROOT / "cache"
CATALOG_CACHE = CACHE_DIR / "key_catalog_snapshot_en.json"
COVERAGE_CSV = CACHE_DIR / "key_coverage.csv"
MISSING_CSV = CACHE_DIR / "key_coverage_missing.csv"
ORPHANS_CSV = CACHE_DIR / "key_coverage_unmatched_guides.csv"
REPORT_TXT = CACHE_DIR / "key_coverage_summary.txt"

BASE_URL = "https://api.tarkov-stammtisch.de/api/items"
ID_RE = re.compile(r"^[0-9a-fA-F]{24}$")
PAGE_SIZE = 500
MAX_PAGES = 60
SNAPSHOT_VERSION = 1
MAX_AGE_SECONDS = 7 * 24 * 60 * 60

KEY_TYPES = {"keys", "key", "keycards", "keycard", "accesscard", "accesscards"}
KEY_CATEGORIES = {
    "keys", "key", "keycards", "keycard", "mechanical key", "mechanical keys",
    "electronic key", "electronic keys", "access card", "access cards",
    "lab keycard", "lab keycards", "key card", "key cards",
}
# Tarkov's mechanical-key handbook category. Tags remain primary evidence.
MECHANICAL_KEY_CATEGORY_ID = "5c99f98d86f7745c314214b3"


class CoverageError(Exception):
    """Prevent incomplete API data from masquerading as complete coverage."""


def compact_item(raw: object) -> dict | None:
    """Return a small, validated item record with classification fields."""
    if not isinstance(raw, dict):
        return None
    item_id, name = raw.get("id"), raw.get("name")
    if not isinstance(item_id, str) or not ID_RE.fullmatch(item_id):
        return None
    if not isinstance(name, str) or not name.strip():
        return None
    cat = raw.get("category")
    if not isinstance(cat, dict):
        cat = {}
    tags = raw.get("types")
    if not isinstance(tags, list):
        tags = []
    tags = sorted({tag.strip() for tag in tags if isinstance(tag, str) and tag.strip()})
    short = raw.get("shortName")
    wiki = raw.get("wikiLink")
    return {
        "id": item_id.lower(),
        "name": name.strip(),
        "shortName": short.strip() if isinstance(short, str) else "",
        "category": {
            "id": str(cat.get("id") or "").lower(),
            "name": str(cat.get("name") or "").strip(),
        },
        "types": tags,
        "wikiLink": wiki if isinstance(wiki, str) and wiki.startswith("https://") else "",
    }


def classify_key(item: dict) -> str | None:
    """Confirmed by item type/category, or a name-only *review candidate*."""
    types = {str(t).casefold() for t in item.get("types", [])}
    category = item.get("category") or {}
    category_name = str(category.get("name") or "").casefold()
    category_id = str(category.get("id") or "").lower()
    if (
        types.intersection(KEY_TYPES)
        or category_name in KEY_CATEGORIES
        or category_id == MECHANICAL_KEY_CATEGORY_ID
    ):
        return "confirmed"
    name = str(item.get("name") or "").casefold().strip()
    if name.endswith((" key", " keycard", " access card", " key card")) or "keycard" in name:
        return "review_candidate"
    return None


def _download_page(offset: int, item_type: str | None = None) -> list[dict]:
    params = {"lang": "en", "limit": PAGE_SIZE, "offset": offset}
    if item_type:
        params["type"] = item_type
    url = f"{BASE_URL}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": "TarkovWikiLite-KeyCoverage/1.0"})
    last_error = None
    for retry in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                payload = json.load(response)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise CoverageError(f"Unexpected API response at offset={offset}; expected data list")
            return payload["data"]
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            last_error = exc
            # Small, bounded retry for transient throttling/service failures.
            if retry < 2:
                time.sleep(1 + retry)
    raise CoverageError(f"API request failed at offset={offset}: {last_error}")


def download_catalog(keys_only: bool = False, page_loader=None) -> list[dict]:
    """Page through REST data, checking for stalls and truncation."""
    loader = page_loader or _download_page
    seen: set[str] = set()
    collected: list[dict] = []
    kind = "keys" if keys_only else None
    for page_number in range(MAX_PAGES):
        offset = page_number * PAGE_SIZE
        page = loader(offset, kind)
        if not isinstance(page, list):
            raise CoverageError("API page was not a list")
        new_count = 0
        for raw in page:
            item = compact_item(raw)
            if item is None or item["id"] in seen:
                continue
            collected.append(item)
            seen.add(item["id"])
            new_count += 1
        print(f"  API page {page_number + 1}: {len(page)} rows, {new_count} new", flush=True)
        if not page or len(page) < PAGE_SIZE:
            if not collected:
                raise CoverageError("API returned no usable items")
            return collected
        if new_count == 0:
            raise CoverageError("Pagination stalled; API may be ignoring offset")
        time.sleep(0.12)
    raise CoverageError(f"Reached safety limit of {MAX_PAGES} pages; catalog may be incomplete")


def save_snapshot(items: list[dict], *, keys_only: bool, target: Path = CATALOG_CACHE) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": SNAPSHOT_VERSION,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": "filtered_keys" if keys_only else "all_items",
        "items": items,
    }
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(target)


def load_snapshot(target: Path = CATALOG_CACHE) -> dict:
    try:
        doc = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CoverageError(f"No usable catalog snapshot at {target}: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("version") != SNAPSHOT_VERSION:
        raise CoverageError("Outdated or invalid key catalog snapshot")
    rows = doc.get("items")
    if not isinstance(rows, list) or not rows:
        raise CoverageError("Empty key catalog snapshot")
    compact = [compact_item(row) for row in rows]
    if any(row is None for row in compact):
        raise CoverageError("Catalog snapshot has invalid records")
    return {**doc, "items": compact}


def _flatten_ids(value: object):
    """Extract requiredKeys values (usually nested lists of alternate IDs)."""
    if isinstance(value, str) and ID_RE.fullmatch(value):
        yield value.lower()
    elif isinstance(value, (list, tuple)):
        for entry in value[:200]:
            yield from _flatten_ids(entry)
    elif isinstance(value, dict):
        for key in ("id", "item", "itemId", "key", "items", "keys"):
            if key in value:
                yield from _flatten_ids(value[key])


def quest_key_usage(root: Path = ROOT) -> dict[str, dict[str, set[str]]]:
    """Map item IDs to PvP/PvE quest names, without double-counting objectives."""
    output: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for mode, name in (("regular", "tasks_regular.json"), ("pve", "tasks_pve.json")):
        path = root / "cache" / name
        if not path.is_file():
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f"WARNING: cannot parse {path.name}; quest linkage unavailable for {mode}")
            continue
        tasks = doc if isinstance(doc, list) else doc.get("data", []) if isinstance(doc, dict) else []
        if not isinstance(tasks, list):
            continue
        for task in tasks:
            if not isinstance(task, dict):
                continue
            quest_name = str(task.get("name") or task.get("id") or "Unknown quest")
            objectives = task.get("objectives") or []
            if not isinstance(objectives, list):
                continue
            for objective in objectives:
                if not isinstance(objective, dict):
                    continue
                for iid in set(_flatten_ids(objective.get("requiredKeys", []))):
                    output[iid][mode].add(quest_name)
    return output


def _guide_status(item: dict, guide_dir: Path) -> tuple[str, str]:
    """Distinguish curated guides, provisional drafts and unresolved entries."""
    item_id = str(item.get("id") or "").lower()
    paths = []
    if ID_RE.fullmatch(item_id):
        paths.append(guide_dir / f"{item_id}.json")
    paths.append(guide_dir / f"{slug_for_name(item['name'])}.json")
    path = next((p for p in paths if p.is_file()), None)
    if path is None:
        if classify_key(item) == "review_candidate" and not is_key_item(item):
            return "needs_classification", ""
        return "missing", ""
    rel = str(path.relative_to(guide_dir.parent.parent))
    if not is_key_item(item):
        return "app_key_detection_gap", rel
    guide = get_key_guide(item, directory=guide_dir)
    if guide is None:
        return "invalid_or_mismatched", rel
    return ("draft" if guide.get("review_status") == "draft_auto" else "covered"), rel


def build_report(
    items: list[dict],
    guide_dir: Path,
    quest_usage: dict | None = None,
) -> tuple[list[dict], list[dict], dict]:
    """Build records for CSV and orphan guides, with no network accesses."""
    quest_usage = quest_usage or {}
    keyed: dict[str, dict] = {}
    for item in items:
        candidate = compact_item(item)
        if candidate is None or classify_key(candidate) is None:
            continue
        keyed[candidate["id"]] = candidate
    used_slugs: set[str] = set()
    rows: list[dict] = []
    for item in keyed.values():
        slug = slug_for_name(item["name"])
        used_slugs.add(slug)
        used_slugs.add(item["id"])
        status, guide_file = _guide_status(item, guide_dir)
        pvp = sorted(quest_usage.get(item["id"], {}).get("regular", []))
        pve = sorted(quest_usage.get(item["id"], {}).get("pve", []))
        confirmation = classify_key(item)
        if confirmation == "review_candidate":
            priority = "REVIEW TYPE"
        elif pvp or pve:
            priority = "QUEST LINKED"
        elif "keycard" in item["name"].casefold():
            priority = "KEYCARD"
        else:
            priority = "OTHER KEY"
        rows.append({
            "item_id": item["id"],
            "name": item["name"],
            "short_name": item["shortName"],
            "category": item["category"]["name"],
            "types": ", ".join(item["types"]),
            "classification": confirmation,
            "priority_group": priority,
            "guide_status": status,
            "guide_file": guide_file,
            "pvp_quest_count": len(pvp),
            "pve_quest_count": len(pve),
            "pvp_quests": "; ".join(pvp),
            "pve_quests": "; ".join(pve),
            "wiki_url": item["wikiLink"],
        })
    priority_order = {"QUEST LINKED": 0, "KEYCARD": 1, "OTHER KEY": 2, "REVIEW TYPE": 3}
    rows.sort(key=lambda row: (
        row["guide_status"] == "covered",
        priority_order.get(row["priority_group"], 9),
        row["name"].casefold(),
    ))
    orphans: list[dict] = []
    for path in sorted(guide_dir.glob("*.json")):
        if path.stem not in used_slugs:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                old_name = data.get("item_name", "") if isinstance(data, dict) else ""
            except (OSError, ValueError):
                old_name = "INVALID JSON"
            orphans.append({"file": path.name, "item_name_in_guide": old_name, "status": "not_matched_to_api_name"})
    counts = {
        "api_key_candidates": len(rows),
        "confirmed_keys": sum(row["classification"] == "confirmed" for row in rows),
        "review_candidates": sum(row["classification"] == "review_candidate" for row in rows),
        "guides_on_disk": len(list(guide_dir.glob("*.json"))),
        "covered": sum(row["guide_status"] in ("covered", "draft") for row in rows),
        "curated_guides": sum(row["guide_status"] == "covered" for row in rows),
        "provisional_drafts": sum(row["guide_status"] == "draft" for row in rows),
        "needs_classification": sum(row["guide_status"] == "needs_classification" for row in rows),
        "missing": sum(row["guide_status"] == "missing" for row in rows),
        "invalid_or_mismatched": sum(row["guide_status"] == "invalid_or_mismatched" for row in rows),
        "app_key_detection_gap": sum(row["guide_status"] == "app_key_detection_gap" for row in rows),
        "unmatched_guide_files": len(orphans),
        "quest_linked": sum(row["priority_group"] == "QUEST LINKED" for row in rows),
    }
    return rows, orphans, counts


COLUMNS = (
    "item_id", "name", "short_name", "category", "types", "classification", "priority_group",
    "guide_status", "guide_file", "pvp_quest_count", "pve_quest_count",
    "pvp_quests", "pve_quests", "wiki_url",
)


def _write_csv(path: Path, rows: list[dict], columns) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Key Details guide coverage against Tarkov item catalog")
    parser.add_argument("--refresh", action="store_true", help="Re-download even if snapshot is fresh")
    parser.add_argument("--offline", action="store_true", help="Use saved snapshot, no network")
    parser.add_argument("--keys-only", action="store_true", help="Use API type=keys filter (faster, less comprehensive)")
    args = parser.parse_args(argv)
    if args.offline and args.refresh:
        parser.error("--offline and --refresh cannot be combined")

    if not GUIDE_DIR.is_dir():
        print(f"ERROR: Guide directory not found: {GUIDE_DIR}", file=sys.stderr)
        return 2

    document = None
    try:
        document = load_snapshot()
    except CoverageError:
        pass
    fresh = bool(document and not args.refresh and not args.keys_only and document.get("source") == "all_items")
    if fresh:
        stamp = document.get("fetched_at", "")
        try:
            age = time.time() - datetime.fromisoformat(stamp).timestamp()
        except (ValueError, TypeError):
            age = MAX_AGE_SECONDS + 1
        fresh = 0 <= age <= MAX_AGE_SECONDS
    if args.offline:
        if document is None:
            print("ERROR: No local snapshot. Run without --offline once.", file=sys.stderr)
            return 2
        print("Using local snapshot (--offline)")
    elif not fresh:
        print("Fetching catalog from API (metadata only, no images)...")
        try:
            downloaded = download_catalog(keys_only=args.keys_only)
            save_snapshot(downloaded, keys_only=args.keys_only)
            document = load_snapshot()
        except CoverageError as exc:
            if document is None:
                print(f"ERROR: {exc}", file=sys.stderr)
                return 2
            print(f"WARNING: Download failed: {exc}")
            print("WARNING: Using PREVIOUS cached snapshot; coverage may be stale")
    else:
        print("Using fresh local snapshot. Pass --refresh to fetch again.")

    assert document is not None
    rows, orphans, counts = build_report(document["items"], GUIDE_DIR, quest_key_usage())
    _write_csv(COVERAGE_CSV, rows, COLUMNS)
    _write_csv(MISSING_CSV, [row for row in rows if row["guide_status"] not in ("covered", "draft")], COLUMNS)
    _write_csv(ORPHANS_CSV, orphans, ("file", "item_name_in_guide", "status"))
    scope = document.get("source", "unknown")
    lines = [
        "=== TARKOV WIKI LITE — KEY DETAILS COVERAGE ===",
        f"Catalog source: {scope}",
        f"Snapshot timestamp (UTC): {document.get('fetched_at', 'unknown')}",
        f"Items inspected: {len(document['items'])}",
        f"Key candidates (total): {counts['api_key_candidates']}",
        f"  Confirmed by API type/category: {counts['confirmed_keys']}",
        f"  Name-only candidates needing review: {counts['review_candidates']}",
        f"Guide JSON files on disk: {counts['guides_on_disk']}",
        f"API candidates with a key guide (curated or draft): {counts['covered']}",
        f"  Curated guides (not necessarily fully validated): {counts['curated_guides']}",
        f"  Provisional draft guides needing review: {counts['provisional_drafts']}",
        f"  Unclassified name-only candidates: {counts['needs_classification']}",
        f"Missing guides: {counts['missing']}",
        f"Invalid/mismatched guides: {counts['invalid_or_mismatched']}",
        f"Valid candidate but not identified as a key by app: {counts['app_key_detection_gap']}",
        f"Guide files not matched to API names: {counts['unmatched_guide_files']}",
        f"Quest-linked keys (from local task cache): {counts['quest_linked']}",
        "",
        f"Full coverage: {COVERAGE_CSV.relative_to(ROOT)}",
        f"Missing and review: {MISSING_CSV.relative_to(ROOT)}",
        f"Unmatched guide files: {ORPHANS_CSV.relative_to(ROOT)}",
        "",
        "Notes:",
        "- Curated guides and provisional drafts are counted separately; drafts contain unverified fields.",
        "- All guides still require eventual accuracy/visual review.",
        "- Only explicit requiredKeys objectives count as quest links.",
        "- Name-only key candidates must be reviewed before treating them as actual keys.",
        "- An unmatched guide may be an item renamed by a patch; do not delete it automatically.",
        "- This report does not alter guides, quests, SQLite, or the application UI.",
    ]
    if scope != "all_items":
        lines += ["WARNING: Type-filtered snapshot cannot verify keys omitted by the API's filter. Re-run without --keys-only."]
    REPORT_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
