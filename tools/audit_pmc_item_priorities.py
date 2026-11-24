"""Audit all item sources and benchmark priorities using synthetic profiles."""

import argparse
import json
import os
import tracemalloc
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path
from statistics import median
from time import perf_counter

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_hideout import HideoutPlanner
from app.models.pmc_item_currency import CURRENCY_CODES
from app.models.pmc_item_priorities import prioritize_item_needs
from app.models.pmc_item_verification import CONTEXT_REASONS, primary_reason
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.pmc_trader_levels import LOYALTY_TRADERS
from app.models.pmc_visibility import TOUR_STAGES
from app.models.quest_status import ACTIVE, COMPLETED
from app.services.item_hideout_requirements import ItemHideoutRequirements
from app.services.pmc_enriched import load_requirements
from tools.audit_pmc_counters import MODES, ROOT, load_catalog
from tools.audit_pmc_needed_items import load_hideout_mode, read_json
from tools.pmc_profile_safety import isolated_sqlite, open_audit_output


HOSE = "59e35cbb86f7741778269d83"
FALL_AILMENT = "6a5424ae135497b9df0c68be"
SKILLS = dict.fromkeys(("Strength", "Endurance", "Health", "Intelligence", "Mag Drills", "Attention", "Memory"), 10)
TOUR_COMPLETE = len(TOUR_STAGES) - 1


def progress_profile(profile, tasks, supplements, planner, completions, buildings):
    statuses = dict(profile.quest_statuses)
    for _ in range(14):
        results = evaluate_quests(
            tasks, None, profile.level, profile.faction, supplements, trader_levels=profile.trader_levels,
            story_flags=profile.story_flags, mode=profile.mode, tour_stage=profile.tour_stage, quest_statuses=statuses,
        )
        rivals = {key for entry in results.values() for key in entry.conflicting_quests}
        available = sorted(qid for qid, entry in results.items() if entry.state == "potentially_available"
                           and not (qid in rivals or entry.conflicting_quests))
        batch = available[:max(0, completions - len(statuses))]
        if not batch:
            break
        statuses.update(dict.fromkeys(batch, COMPLETED))
    levels = dict(profile.station_levels)
    for _ in range(buildings):
        for key in sorted(planner.stations):
            upgrade = planner.plan(key, levels).next_upgrade
            if not upgrade:
                continue
            readiness = planner.evaluate(
                upgrade, levels, profile.trader_levels, pmc_level=profile.level,
                skill_levels=profile.skill_levels, quest_statuses=statuses,
            )
            if readiness.status == "met":
                levels[key] = upgrade["level"]
                break
        else:
            break
    return replace(profile, quest_statuses=statuses, station_levels=levels)


def profiles(mode, planner, tasks, supplements):
    initial = dict.fromkeys(planner.initial_zero_stations(), 0)
    wall = next((key for key, station in planner.stations.items() if station["station_name"] == "Defective Wall"), None)
    blank = NeededItemsProfile(mode, level_recorded=False)
    configured = NeededItemsProfile(mode, level=15, trader_levels=dict.fromkeys(LOYALTY_TRADERS, 1), tour_stage=0)
    initialized = replace(configured, station_levels=initial)
    intermediate = progress_profile(
        replace(initialized, level=20, trader_levels=dict.fromkeys(LOYALTY_TRADERS, 2), tour_stage=6),
        tasks, supplements, planner, 30, 12,
    )
    advanced = progress_profile(
        replace(intermediate, level=40, trader_levels=dict.fromkeys(LOYALTY_TRADERS, 4),
                tour_stage=TOUR_COMPLETE, story_flags={BOREAS_C1_HANDOFF}, skill_levels=SKILLS),
        tasks, supplements, planner, 85, 24,
    )
    historical = replace(
        configured, level=60, tour_stage=TOUR_COMPLETE, story_flags={BOREAS_C1_HANDOFF}, skill_levels=SKILLS,
        station_levels={key: station.get("minimum_level", 0) for key, station in planner.stations.items()},
        quest_statuses={FALL_AILMENT: ACTIVE}, objective_progress={FALL_AILMENT: {"Hand over the items": 2}},
    )
    return {
        "blank": blank,
        "configured": configured,
        "initialized": initialized,
        "intermediate": intermediate,
        "advanced": advanced,
        "only_hideout_initialized": replace(blank, station_levels=initial),
        "screenshot_candidate": replace(blank, station_levels={**initial, **({wall: 0} if wall else {})}),
        "historical_33": historical,
    }


def tally(plans):
    return Counter(f"P{plan.priority}" if plan.priority else "unranked" for plan in plans.values())


def source_record(entry):
    need = entry.need
    return {
        "source": need.source.name, "source_id": need.source.source_id, "source_type": need.source.source_type,
        "objective": need.objective_id, "tier": need.source.upgrade_level, "kind": need.kind,
        "remaining": need.remaining, "fir": need.found_in_raid, "classification": entry.priority,
        "reasons": entry.verification, "conditions": need.conditions, "uncertainty": need.uncertainty,
        "blockers": need.source.blockers, "verify": need.source.verify,
    }


def audit_case(build, profile_name, profile, detail_file=None):
    report = build(profile)
    previous = prioritize_item_needs(report, project_profile_gates=False)
    current = prioritize_item_needs(report)
    primary, secondary, source_counts = Counter(), Counter(), Counter()
    for item_id, plan in current.items():
        entries = [entry for entry in plan.sources if entry.priority is None]
        if not entries:
            continue
        source_counts.update(primary_reason(entry.verification) for entry in entries)
        codes = plan.verification_reasons
        top = primary_reason(codes)
        if plan.priority is None:
            primary[top] += 1
            secondary.update(codes - {top})
        if detail_file:
            detail_file.write(json.dumps({
                "type": "item", "mode": profile.mode, "profile": profile_name, "item_id": item_id,
                "name": plan.sources[0].need.item_name, "item_priority": plan.priority,
                "primary": top, "secondary": sorted(codes - {top}),
                "sources": [source_record(entry) for entry in entries],
            }, ensure_ascii=False) + "\n")
    if detail_file:
        for issue in report.issues:
            detail_file.write(json.dumps({"type": "source_issue", "mode": profile.mode, "profile": profile_name,
                                          **asdict(issue)}, ensure_ascii=False) + "\n")
    hose = current.get(HOSE)
    promoted = {}
    for item_id, plan in current.items():
        if plan.priority is None or previous[item_id].priority is not None:
            continue
        sources = [entry for entry in plan.sources if entry.priority == plan.priority]
        promoted[item_id] = {
            "priority": plan.priority, "item": sources[0].need.item_name,
            "sources": [(entry.need.source.name, entry.reason) for entry in sources],
        }
    return {
        "level": profile.level, "faction": profile.faction, "quest_statuses": len(profile.quest_statuses),
        "recorded_stations": len(profile.station_levels), "before": tally(previous), "after": tally(current),
        "cards": tally({key: plan for key, plan in current.items() if key not in CURRENCY_CODES}),
        "currency_rows": sum(key in CURRENCY_CODES for key in current),
        "newly_ranked": len(promoted), "reclassified_items": promoted,
        "existing_rank_changed": sum(previous[key].priority is not None and plan.priority != previous[key].priority
                                     for key, plan in current.items()),
        "primary": primary, "secondary": secondary, "unranked_source_primary": source_counts,
        "uncertain_consumables": sum(count for reason, count in primary.items() if reason not in CONTEXT_REASONS
                                     and reason not in {"exclusive", "alternative"}),
        "source_issues": Counter(issue.code for issue in report.issues),
        "hose": [total.remaining.exact for total in hose.totals] if hose else [],
        "hose_sources": [source_record(entry) for entry in hose.sources] if hose else [],
    }


def benchmark(build, profile, names, measure_ui):
    report = build(profile)
    times = []
    for _ in range(7):
        start = perf_counter()
        prioritize_item_needs(report)
        times.append((perf_counter() - start) * 1000)
    tracemalloc.start()
    prioritize_item_needs(report)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    result = {"ranking_ms": round(median(times), 1), "ranking_peak_mib": round(peak / 1048576, 2)}
    if not measure_ui:
        return result

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.services.progress_manager import ProgressManager
    from app.ui.my_pmc_needed_items_page import MyPMCNeededItemsPage

    app = QApplication.instance() or QApplication([])
    with isolated_sqlite() as directory:
        progress = ProgressManager(directory / "progress.db")
        page = MyPMCNeededItemsPage(progress, lambda: (build(profile), names, []))
        page.resize(1080, 650)
        page.invalidate(profile.mode)
        page.show()
        app.processEvents()
        refresh = []
        for _ in range(7):
            start = perf_counter()
            page.invalidate()
            app.processEvents()
            refresh.append((perf_counter() - start) * 1000)
        tracemalloc.start()
        page.invalidate()
        app.processEvents()
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result.update(refresh_ms=round(median(refresh), 1), refresh_python_peak_mib=round(peak / 1048576, 2),
                      rendered_cards=sum(len(section.cards) for section in page.sections.values()))
        filters = []
        for query in ("hose", "key", "bandage", "wire", ""):
            start = perf_counter()
            page.search.setText(query)
            app.processEvents()
            filters.append((perf_counter() - start) * 1000)
        result["filter_ms"] = round(median(filters), 1)
        page.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hideout-pve", type=Path)
    parser.add_argument("--hideout-pve-en", type=Path)
    parser.add_argument("--details", type=Path, help="Write every unranked source, including on ranked items, as JSON Lines.")
    parser.add_argument("--benchmark-ui", action="store_true")
    args = parser.parse_args()
    cache = ROOT / "cache"
    names = {row["id"]: row["name"] for row in read_json(cache / "items_search_index_en.json")["items"]}
    supplements = load_requirements()
    hideout = ItemHideoutRequirements(None, cache)
    try:
        detail_file = open_audit_output(args.details) if args.details else None
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    report = {}
    try:
        for mode in MODES:
            stations, evidence = load_hideout_mode(hideout, mode, args.hideout_pve, args.hideout_pve_en)
            if not stations:
                parser.error(f"Missing {mode} Hideout snapshot. See --hideout-pve for a separate PvE snapshot.")
            planner = HideoutPlanner(stations)
            tasks = load_catalog(mode)

            def build(profile):
                return calculate_needed_items(profile, tasks, hideout=planner, item_names=names,
                                              enriched_by_id=supplements, hideout_evidence=evidence)

            cases = profiles(mode, planner, tasks, supplements)
            report[mode] = {
                "quests": len(tasks), "published_levels": sum(len(station["levels"]) for station in stations),
                "cases": {key: audit_case(build, key, profile, detail_file) for key, profile in cases.items()},
                "benchmark": benchmark(build, cases["screenshot_candidate"], names, args.benchmark_ui),
            }
    finally:
        if detail_file:
            detail_file.close()
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
