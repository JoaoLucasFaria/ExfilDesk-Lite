"""Audit Main Goals catalog coverage without starting Qt or reading player state."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_group_gates import count_group_completions, evaluate_global_variable
from app.models.pmc_requirement_catalog import collect_trader_requirements
from app.models.pmc_special_rules import (
    read_failure_requirements,
    read_prerequisite_groups,
    resolve_variant_requirements,
)
from app.models.pmc_story_gates import STORY_GATES_BY_QUEST, TOUR_GATES_BY_QUEST
from app.models.pmc_trader_levels import LOYALTY_TRADERS, trader_name
from app.models.pmc_visibility import STORY_CHAPTERS, TOUR_STAGES, lane_for
from app.models.quest_dependencies import get_quest_id, get_task_requirements
from app.models.quest_status import ACTIVE, COMPLETED, FAILED
from app.services.pmc_enriched import parse_requirements

MODES = ("regular", "pve")
ROOTS = {
    "kappa_container": "5c51aac186f77432ea65c552",
    "bigger_pockets": "666314a50aa5c7436c00908a",
}
POSTMAN_1 = "59675ea386f77414b32bded2"
POSTMAN_2 = "596760e186f7741e11214d58"
CHEMICAL_2 = "597a0b2986f77426d66c0633"
CHEMICAL_3 = "597a0e5786f77426d66c0636"
CHEMICAL_4 = "597a0f5686f774273b74f676"
BIG_CUSTOMER = "597a171586f77405ba6887d3"
OUT_OF_CURIOSITY = "597a160786f77477531d39d2"
BTR_BRANCHES = (
    "67460662d0fbbc74ca0f7229",
    "6744af0969a58fceba101fed",
    "6745cbee909d2013670a4a55",
)
TRACKER_URL = "https://tarkovtracker.org/api/tarkov/tasks-core?gameMode={}"
STORY_URL = "https://szepiz.github.io/tarkov-quest-data/api/maps.json"
MAX_PUBLIC_BYTES = 8 * 1024 * 1024
DEFAULT_CACHE = Path(__file__).resolve().parents[1] / "cache"


def decode(raw, source):
    return json.loads(raw), {"source": source, "sha256": sha256(raw).hexdigest()}


def read_json(path):
    return decode(path.read_bytes(), path.name)


def fetch_json(url):
    with urlopen(Request(url, headers={"User-Agent": "TarkovWikiLite-audit"}), timeout=20) as res:
        raw = res.read(MAX_PUBLIC_BYTES + 1)
    if len(raw) > MAX_PUBLIC_BYTES:
        raise ValueError(f"Public response too large: {url}")
    return decode(raw, url)


def quest_index(rows):
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError("Catalog contains duplicate quest IDs")
    return by_id


def describe_closure(root, tasks, edges):
    """List graph coverage without treating referenced quests as mandatory completions."""
    pending = [root]
    visited, absent = set(), set()
    while pending:
        quest_id = pending.pop()
        if quest_id in visited or quest_id in absent:
            continue
        if quest_id not in tasks:
            absent.add(quest_id)
            continue
        visited.add(quest_id)
        pending.extend(edges(quest_id))
    return {"present": sorted(visited), "missing": sorted(absent)}


def edge_record(edge):
    return {
        "quest_id": edge.quest_id,
        "statuses": sorted(edge.statuses),
        "disputed_statuses": sorted(edge.disputed_statuses),
    }


def local_mode(rows, supplemental, mode):
    tasks = quest_index(rows)
    enriched = resolve_variant_requirements(rows, supplemental) or {}
    all_edges = {
        quest_id: read_prerequisite_groups(task, enriched.get(quest_id, {}))
        for quest_id, task in tasks.items()
    }
    closures = {
        goal: describe_closure(root, tasks, lambda qid: (edge.quest_id
                               for group in all_edges[qid][:2] for edge in group))
        for goal, root in ROOTS.items()
    }
    relevant = {qid for closure in closures.values() for qid in closure["present"]}
    relevant.update({CHEMICAL_4, BIG_CUSTOMER, OUT_OF_CURIOSITY, *BTR_BRANCHES} & tasks.keys())
    counts = count_group_completions(set(), mode, "USEC")
    details = {}
    for quest_id in sorted(relevant):
        task, extra = tasks[quest_id], enriched.get(quest_id, {})
        required, alternatives, warnings = all_edges[quest_id]
        failure, failure_warnings = read_failure_requirements(task, extra)
        trader_gates, trader_warnings = collect_trader_requirements(task, extra)
        objectives = task.get("objectives") or []
        details[quest_id] = {
            "name": task["name"],
            "trader": trader_name(task.get("trader")) or task.get("trader"),
            "faction": task.get("factionName"),
            "level": task.get("minPlayerLevel"),
            "supplemental_level": extra.get("minPlayerLevel"),
            "catalog_prerequisites": get_task_requirements(task),
            "supplemental_prerequisites": extra.get("requires"),
            "all_of": [edge_record(edge) for edge in required],
            "any_of": [edge_record(edge) for edge in alternatives],
            "failure_triggers": [edge_record(edge) for edge in failure],
            "raid_failure_types": sorted({
                condition["type"] for condition in task.get("failConditions") or []
                if condition.get("type") and condition["type"] != "taskStatus"
            }),
            "trader_requirements": trader_gates,
            "group_gates": [
                {"variable_id": condition.get("variableId"),
                 "comparison": condition.get("compareMethod"),
                 "threshold": condition.get("value"),
                 "evaluation_without_completions": evaluate_global_variable(
                     condition, set(), counts=counts,
                 )}
                for condition in task.get("otherRequirements") or []
                if condition.get("type") == "globalVariable"
            ],
            "other_requirements": [
                condition for condition in task.get("otherRequirements") or []
                if condition.get("type") != "globalVariable"
            ],
            "tour_gate": TOUR_GATES_BY_QUEST.get(quest_id),
            "story_flags": STORY_GATES_BY_QUEST.get(quest_id, ()),
            "objective_types": sorted({objective["type"] for objective in objectives}),
            "objective_count": len(objectives),
            "hand_ins": [
                {key: objective.get(key)
                 for key in ("description", "items", "count", "foundInRaid", "optional")}
                for objective in objectives if objective.get("type") == "giveItem"
            ],
            "reward_items": (task.get("finishRewards") or {}).get("items", []),
            "parser_warnings": (*warnings, *failure_warnings, *trader_warnings),
        }
    return {
        "catalog_size": len(tasks),
        "closures": closures,
        "kappa_flagged_ids": sorted(qid for qid, q in tasks.items() if q.get("kappaRequired") is True),
        "story_title_matches": sorted(qid for qid, q in tasks.items() if q["name"] in STORY_CHAPTERS),
        "quests": details,
        "synthetic_probes": probe_profiles(rows, tasks, enriched, mode),
    }


def probe_profiles(rows, tasks, enriched, mode):
    """Exercise the real evaluator with synthetic statuses, independent of storage."""
    collector = ROOTS["kappa_container"]
    pockets = ROOTS["bigger_pockets"]
    direct = {
        edge.quest_id: COMPLETED
        for edge in read_prerequisite_groups(tasks.get(collector, {}), enriched.get(collector, {}))[0]
    }
    input_cases = (
        ("new_character", 1, dict.fromkeys(LOYALTY_TRADERS, 0), {},
         0, (collector, pockets), ("USEC", "BEAR")),
        ("collector_direct_quests_complete", 42, dict.fromkeys(LOYALTY_TRADERS, 4), direct,
         len(TOUR_STAGES) - 1, (collector,), ("USEC", "BEAR")),
        ("active_start_conditions", 42, dict.fromkeys(LOYALTY_TRADERS, 4),
         {POSTMAN_1: ACTIVE, CHEMICAL_2: ACTIVE, CHEMICAL_4: ACTIVE},
         len(TOUR_STAGES) - 1, (POSTMAN_2, CHEMICAL_3, BIG_CUSTOMER), ("USEC",)),
        ("completed_start_conditions", 42, dict.fromkeys(LOYALTY_TRADERS, 4),
         {POSTMAN_1: COMPLETED, CHEMICAL_2: COMPLETED, CHEMICAL_4: COMPLETED},
         len(TOUR_STAGES) - 1, (POSTMAN_2, CHEMICAL_3, BIG_CUSTOMER), ("USEC",)),
        ("failed_start_conditions", 42, dict.fromkeys(LOYALTY_TRADERS, 4),
         {POSTMAN_1: FAILED, CHEMICAL_2: FAILED, CHEMICAL_4: FAILED},
         len(TOUR_STAGES) - 1, (POSTMAN_2, CHEMICAL_3, BIG_CUSTOMER), ("USEC",)),
    )
    result = []
    for name, level, levels, statuses, tour_stage, targets, factions in input_cases:
        for faction in factions:
            evaluated = evaluate_quests(
                rows, None, level, faction, enriched, trader_levels=levels,
                mode=mode, tour_stage=tour_stage, quest_statuses=statuses,
            )
            result.append({
                "scenario": name,
                "faction": faction,
                "level": level,
                "loyalty": levels,
                "tour_stage": tour_stage,
                "statuses": statuses,
                "result": {qid: {"lane": lane_for(evaluated[qid]), **asdict(evaluated[qid])}
                           for qid in targets if qid in evaluated},
            })
    return result


def public_mode(payload):
    tasks = quest_index(payload["data"]["tasks"])
    closures = {
        goal: describe_closure(root, tasks, lambda qid: (rid for rid, _ in get_task_requirements(tasks[qid])))
        for goal, root in ROOTS.items()
    }
    relevant = {qid for closure in closures.values() for qid in closure["present"]}
    return {
        "overlay": payload["dataOverlay"],
        "catalog_size": len(tasks),
        "closures": closures,
        "kappa_flagged_ids": sorted(qid for qid, q in tasks.items() if q.get("kappaRequired") is True),
        "quests": {
            qid: {
                "level": tasks[qid].get("minPlayerLevel"),
                "faction": tasks[qid].get("factionName"),
                "prerequisites": get_task_requirements(tasks[qid]),
                "trader_requirements": [
                    {**row, "trader": trader_name(row.get("trader")) or get_quest_id(row.get("trader"))}
                    for row in tasks[qid].get("normalizedTraderRequirements") or []
                ],
            }
            for qid in sorted(relevant)
        },
    }


def build_report(cache, include_public=False):
    supplemental, provenance = read_json(cache / "pmc_requirements.json")
    indexed_supplemental = parse_requirements(supplemental)
    report = {
        "supplemental": {**provenance, "records": len(indexed_supplemental),
                         "generated_at": supplemental.get("generatedAt")},
        "quest_goal_roots": ROOTS,
        "local": {},
    }
    for mode in MODES:
        rows, source = read_json(cache / f"tasks_{mode}.json")
        report["local"][mode] = {**source, **local_mode(rows, indexed_supplemental, mode)}
    if include_public:
        report["tarkovtracker"] = {}
        for mode in MODES:
            payload, source = fetch_json(TRACKER_URL.format(mode))
            report["tarkovtracker"][mode] = {**source, **public_mode(payload)}
        story, source = fetch_json(STORY_URL)
        chapters = story["story"]["chapters"]
        report["community_story_index"] = {
            **source,
            "generated_at": story.get("generatedAt"),
            "chapters": [
                {**{key: chapter.get(key) for key in ("id", "questId", "name", "autoStart", "requires")},
                 "objective_rows_including_sections_and_alternatives": len(chapter["objectives"])}
                for chapter in chapters
            ],
            "quest_id_overlap": {
                mode: sorted({chapter["questId"] for chapter in chapters}
                             & quest_index(read_json(cache / f"tasks_{mode}.json")[0]).keys())
                for mode in MODES
            },
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--public", action="store_true", help="Compare current public snapshots")
    parser.add_argument("--output", type=Path, help="Write JSON here instead of stdout")
    options = parser.parse_args()
    if options.output and options.output.suffix.lower() != ".json":
        parser.error("--output must be a .json report")
    if options.output and options.output.resolve() in {
        (options.cache_dir / name).resolve()
        for name in ("pmc_requirements.json", *(f"tasks_{mode}.json" for mode in MODES))
    }:
        parser.error("--output must differ from the input catalogs")
    report = json.dumps(build_report(options.cache_dir, options.public), ensure_ascii=True, indent=2) + "\n"
    if options.output:
        options.output.write_text(report, encoding="utf-8")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
