"""Reproduce Main Goals states from synthetic profiles. Uses local catalogs only."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path

from app.models.pmc_item_inventory import ItemInventory
from app.models.pmc_item_priorities import prioritize_item_needs
from app.models.pmc_main_goals import (
    CampaignObservations, MainGoalsEvaluator, MainGoalsObservations, MainGoalsSelection, tracked_goal_hand_ins,
)
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.pmc_trader_levels import LOYALTY_TRADERS
from app.models.pmc_visibility import TOUR_STAGES
from app.models.quest_dependencies import get_quest_id
from app.models.quest_status import ACTIVE, COMPLETED, FAILED
from app.services.pmc_enriched import parse_requirements
from tools.audit_pmc_main_goals import CHEMICAL_3, CHEMICAL_4, DEFAULT_CACHE, MODES, ROOTS, read_json
from tools.pmc_profile_safety import open_audit_output


COLLECTOR = ROOTS["kappa_container"]
OLD_PATTERNS = ROOTS["bigger_pockets"]
COMBAT_PROVEN = "666314a31cd52e3d040a2e76"
INVISIBLE_HAND = "6663149cfd5ca9577902e037"
COLLECTOR_QUESTS = ("5c0bde0986f77479cf22c2f8", "5ae4497b86f7744cf402ed00", "5bc480a686f7741af0342e29")


def profiles(mode, tasks):
    fresh = NeededItemsProfile(mode, trader_levels=dict.fromkeys(LOYALTY_TRADERS, 0), tour_stage=0)
    advanced = replace(fresh, level=42, trader_levels=dict.fromkeys(LOYALTY_TRADERS, 4),
                       tour_stage=len(TOUR_STAGES) - 1)
    no_observations = MainGoalsObservations(mode)
    yield "new_character", fresh, no_observations, {}
    yield "ragman_ll4", advanced, no_observations, {}
    yield "pockets_started", replace(advanced, quest_statuses={INVISIBLE_HAND: ACTIVE}), no_observations, {}
    yield "old_patterns_ready", replace(advanced, quest_statuses={COMBAT_PROVEN: COMPLETED}), no_observations, {}
    yield "old_patterns_turned_in", replace(advanced, quest_statuses={OLD_PATTERNS: COMPLETED}), no_observations, {}
    yield "pockets_observed", fresh, replace(no_observations, expanded_pockets=True), {}
    statuses = dict.fromkeys(COLLECTOR_QUESTS, COMPLETED)
    statuses.update({CHEMICAL_3: COMPLETED} if mode == "regular" else {CHEMICAL_4: FAILED})
    yield "collector_unlock_review", replace(advanced, level=41, quest_statuses=statuses), replace(
        no_observations, fence_reputation=3.0,
    ), {}

    task = next((task for task in tasks if task["id"] == COLLECTOR), {})
    hands = [row for row in task.get("objectives", []) if row.get("type") == "giveItem"]
    objective_progress, inventory = {}, {}
    if len(hands) >= 2 and hands[0].get("id") and hands[1].get("items"):
        objective_progress = {COLLECTOR: {hands[0]["id"]: 1}}
        inventory = {get_quest_id(hands[1]["items"][0]): ItemInventory(1, 1)}
    yield "collector_active", replace(advanced, quest_statuses={COLLECTOR: ACTIVE},
                                      objective_progress=objective_progress), no_observations, inventory
    yield "collector_completed", replace(advanced, quest_statuses={COLLECTOR: COMPLETED}), no_observations, {}
    yield "story_savior_target", replace(advanced, story_flags={BOREAS_C1_HANDOFF}), replace(
        no_observations, campaign=CampaignObservations(target_ending="savior"),
    ), {}
    yield "story_survivor_achieved", advanced, replace(
        no_observations, campaign=CampaignObservations(target_ending="savior", achieved_ending="survivor"),
    ), {}


def summarize(goal):
    return {
        "state": goal.state.value,
        "completion": {"state": goal.completion.state.value, "observed": goal.completion.observed},
        "subtotals": {row.id: [row.met, row.total] for row in goal.subtotals},
        "percentage": goal.percentage,
        "progress_limit": goal.progress_limit,
        "unlock_checks": {row.id: {"state": row.state.value, "recorded": row.observed,
                                   "matches_published_condition": row.matches_published_condition}
                          for row in goal.unlock_checks},
        "stages": {row.id: row.state.value for row in goal.stages},
        "actions": [{"state": row.state.value, "text": row.text,
                     "quest_id": row.quest_id, "chapter_id": row.chapter_id}
                    for row in goal.actions[:4]],
        "ending_routes": {row.id: row.state.value for row in goal.ending_routes},
    }


def starter_priorities(tasks, supplemental, profile, observations):
    report = calculate_needed_items(profile, tasks, enriched_by_id=supplemental)
    selection = MainGoalsSelection(frozenset({"kappa_container"}), observations)
    base = prioritize_item_needs(report)
    tracked = prioritize_item_needs(report, goal_selection=selection)
    verified = {hand.item_id for name, hand in tracked_goal_hand_ins(report, selection)
                if name == "Kappa Container"}
    moved = Counter()
    for item_id in verified:
        before = base.get(item_id)
        after = tracked.get(item_id)
        if after is not None:
            origin = f"P{before.priority}" if before and before.priority else "Verify"
            result = f"P{after.priority}" if after.priority else "Verify"
            moved[f"{origin} → {result}"] += 1
    return {"collector_items": len(verified), "effective_priority_changes": dict(sorted(moved.items()))}


def build_report(cache_dir, without_cache=False):
    supplemental_path = cache_dir / "pmc_requirements.json"
    supplemental = {}
    if not without_cache and supplemental_path.is_file():
        supplemental = parse_requirements(read_json(supplemental_path)[0])
    report = {}
    for mode in MODES:
        path = cache_dir / f"tasks_{mode}.json"
        tasks, source = read_json(path) if not without_cache and path.is_file() else ([], None)
        evaluator = MainGoalsEvaluator(mode, tasks, enriched_by_id=supplemental)
        cases = tuple(profiles(mode, tasks))
        _, fresh, observations, _ = cases[0]
        report[mode] = {
            "catalog": source,
            "quest_count": len(tasks),
            "starter_priorities": starter_priorities(tasks, supplemental, fresh, observations),
            "scenarios": {
                name: {goal.id: summarize(goal) for goal in evaluator.evaluate(
                    profile, observations=observations, inventory=inventory,
                )}
                for name, profile, observations, inventory in cases
            },
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--without-cache", action="store_true", help="Simulate missing local catalogs")
    parser.add_argument("--output", type=Path, help="Write the JSON report instead of printing it")
    args = parser.parse_args()
    if args.output and (args.output.suffix.lower() != ".json" or args.output.resolve() in {
        (args.cache_dir / name).resolve() for name in ("pmc_requirements.json", *(f"tasks_{m}.json" for m in MODES))
    }):
        parser.error("Choose a .json report path outside the input catalogs.")
    report = json.dumps(build_report(args.cache_dir, args.without_cache), indent=2) + "\n"
    if args.output:
        with open_audit_output(args.output) as output:
            output.write(report)
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
