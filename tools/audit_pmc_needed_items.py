"""Audit the mode-specific Needed Items inputs with simulated profiles only."""

import argparse
import json
import tracemalloc
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter

from app.models.pmc_hideout import HideoutPlanner
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.services.item_hideout_requirements import ItemHideoutRequirements, parse_hideout_requirements
from app.services.item_recipe_catalog import parse_station_names
from app.services.pmc_enriched import load_requirements
from tools.audit_pmc_counters import MODES, ROOT, load_catalog


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_hideout_mode(hideout, mode, pve_path=None, pve_english=None):
    if mode != "pve" or not pve_path:
        return hideout.stations(mode), hideout.metadata(mode).get("source")
    snapshot = read_json(pve_path)
    stations = parse_hideout_requirements(snapshot)
    if pve_english:
        translations = parse_station_names(snapshot, read_json(pve_english))
        for station in stations:
            station["station_name"] = translations.get(station["station_id"], station["station_name"])
    return stations, str(pve_path)


def run_mode(mode, stations, evidence, names, supplemental):
    tasks = load_catalog(mode)
    planner = HideoutPlanner(stations) if stations else None
    # This is a catalog coverage profile, not a simulated viable game route.
    # Record base levels to include future tiers. The engine still evaluates
    # trader, station, quest, skill, story, faction and other gates normally.
    levels = {key: row.get("minimum_level", 0) for key, row in planner.stations.items()} if planner else {}

    def calculate(faction):
        return calculate_needed_items(NeededItemsProfile(mode, faction=faction, station_levels=levels),
                                      tasks, hideout=planner, item_names=names,
                                      enriched_by_id=supplemental, hideout_evidence=evidence)

    usec = calculate("USEC")
    bear = calculate("BEAR")
    # Each need carries the faction-dependent evaluation. Deduplicate under
    # the identity of the published objective field, rather than that state.
    unique_needs = {}
    for report in (usec, bear):
        for rows in report.by_item.values():
            for need in rows:
                key = (need.source.source_type, need.source.source_id, need.source.upgrade_level,
                       need.objective_index, need.catalog_field, need.item_id, need.choice_id)
                unique_needs[key] = need
    quest = [row for row in unique_needs.values() if row.source.source_type == "quest"]
    hideout = [row for row in unique_needs.values() if row.source.source_type == "hideout"]
    samples = []
    for _ in range(7):
        start = perf_counter()
        calculate("USEC")
        samples.append((perf_counter() - start) * 1000)
    tracemalloc.start()
    calculate("USEC")
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    issues = set(usec.issues) | set(bear.issues)
    result = {
        "quests_examined": len(tasks),
        "quests_with_items": len({need.source.source_id for need in quest}),
        "quest_item_rows": len(quest),
        "quest_items_unique": len({row.item_id for row in quest}),
        "quest_fir_rows": sum(row.found_in_raid is True for row in quest),
        "quest_objective_types": dict(sorted(Counter(row.kind for row in quest).items())),
        "quest_alternative_candidate_rows": sum("item_alternative" in row.conditions for row in quest),
        "quest_issue_counts": dict(sorted(Counter(row.code for row in issues if row.source_type == "quest").items())),
        "hideout_stations": len(levels),
        "hideout_levels_published": sum(len(station["levels"]) for station in stations),
        "hideout_levels_with_materials": len({(row.source.source_id, row.source.upgrade_level) for row in hideout}),
        "hideout_material_rows": len(hideout),
        "hideout_fir_rows": sum(row.found_in_raid is True for row in hideout),
        "hideout_items_unique": len({row.item_id for row in hideout}),
        "requires_unverified_upgrade": len({(row.source.source_id, row.source.upgrade_level)
                                            for row in hideout if row.source.verify}),
        "unique_items_combined": len({row.item_id for row in unique_needs.values()}),
        "median_ms": round(median(samples), 1),
        "peak_python_mib": round(peak / (1024 * 1024), 2),
    }
    return result, usec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hideout-pve", type=Path, help="Optional raw Tarkov.dev PvE Hideout response.")
    parser.add_argument("--hideout-pve-en", type=Path, help="Optional matching English localization response.")
    parser.add_argument("--item", action="append", default=[], help="Print sources and totals for this item ID.")
    args = parser.parse_args()
    cache = ROOT / "cache"
    hideout = ItemHideoutRequirements(None, cache)
    supplemental = load_requirements()
    item_index = cache / "items_search_index_en.json"
    names = {item["id"]: item["name"] for item in read_json(item_index)["items"]} if item_index.is_file() else {}
    for mode in MODES:
        stations, evidence = load_hideout_mode(hideout, mode, args.hideout_pve, args.hideout_pve_en)
        result, report = run_mode(mode, stations, evidence, names, supplemental)
        print(mode, json.dumps(result, indent=2))
        for item_id in args.item:
            item = report.for_item(item_id)
            print(item.item_id, "current", item.current, "future", item.future)
            for need in item.sources:
                print(need.item_name, need.source.source_id, need.source.name, need.source.upgrade_level,
                      need.source.availability, need.kind, need.required, need.found_in_raid, need.conditions)


if __name__ == "__main__":
    main()
