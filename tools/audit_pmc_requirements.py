"""Audit My PMC start requirements against both local, read-only task snapshots."""
import json
from collections import Counter, defaultdict

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_group_gates import COUNTERS, verified_producer_factions
from app.models.pmc_opening_dialogues import is_opening_trader_dialogue
from app.models.pmc_requirement_catalog import collect_trader_requirements, UNRESOLVED_START_SOURCES
from app.models.pmc_special_rules import (
    COMPLETE, RAID_FAILURE_TYPES, read_failed_by, read_prerequisite_groups, resolve_variant_requirements,
)
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF, STORY_GATES_BY_QUEST, TOUR_GATES_BY_QUEST
from app.models.pmc_trader_levels import LOYALTY_TRADERS, trader_name
from app.services.pmc_enriched import load_requirements
from tools.audit_pmc_counters import MODES, ROOT, load_catalog


PROFILE = {"level": 50, "traderLL": 4, "tourStage": 8, "boreas": True, "completedQuests": 0}


def audit_mode(mode, tasks, supplemental):
    normalized = resolve_variant_requirements(tasks, supplemental)
    factions = verified_producer_factions(mode)
    evaluations = {
        faction: evaluate_quests(
            tasks, set(), PROFILE["level"], faction, normalized,
            dict.fromkeys(LOYALTY_TRADERS, PROFILE["traderLL"]), {BOREAS_C1_HANDOFF},
            mode=mode, tour_stage=PROFILE["tourStage"],
        )
        for faction in ("USEC", "BEAR")
    }
    records = []
    for task in tasks:
        qid = task["id"]
        extra = normalized.get(qid, {})
        required, alternatives, errors = read_prerequisite_groups(task, extra)
        rivals, failure_warnings = read_failed_by(extra, task)
        trader_gates, _ = collect_trader_requirements(task, extra)
        capabilities = set()
        for edge in (*required, *alternatives):
            capabilities.update("complete" if status in COMPLETE else status for status in edge.statuses)
        if extra.get("onlyAfterFailure"):
            capabilities.add("failed")
        others = task.get("otherRequirements") or []
        counters = []
        for condition in others:
            if condition.get("type") != "globalVariable":
                continue
            variable = condition.get("variableId")
            rule = COUNTERS.get(variable, {})
            comparison = {
                "comparison": condition.get("compareMethod"), "threshold": condition.get("value"),
            }
            if mode not in rule.get("modes", ()) or comparison not in rule.get("conditions", ()):
                counters.append({"variableId": variable, **comparison})

        flags = []
        if qid in TOUR_GATES_BY_QUEST:
            flags.append("tour")
        if qid in STORY_GATES_BY_QUEST:
            flags.append("boreas")
        if rivals:
            flags.append("exclusive")
        if capabilities:
            flags.append("questStatus")
        if capabilities & {"active", "failed"}:
            flags.append("activeOrFailed")
        if extra.get("onlyAfterFailure"):
            flags.append("onlyAfterFailure")
        if counters:
            flags.append("unresolvedCounter")
        if any(gate.get("type") == "dialogue" for gate in others) and not is_opening_trader_dialogue(task):
            flags.append("unresolvedDialogue")
        if any(row.get("type") in RAID_FAILURE_TYPES for row in task.get("failConditions") or []):
            flags.append("raidFailure")
        if errors or failure_warnings:
            flags.append("unparsedQuestRequirement")
        if supplemental.get(qid) != normalized.get(qid):
            flags.append("separateVariant")
        gates_by_trader = defaultdict(set)
        for gate in trader_gates:
            if gate.get("kind", gate.get("requirementType")) in ("loyalty", "level"):
                gates_by_trader[trader_name(gate.get("trader"))].add(
                    (gate.get("compareMethod"), gate.get("value"))
                )
        if any(len(gates) > 1 for gates in gates_by_trader.values()):
            flags.append("differentLoyaltyConstraints")
        base_level = task.get("minPlayerLevel") or 0
        extra_level = extra.get("minPlayerLevel") or 0
        if base_level and extra_level and base_level != extra_level:
            flags.append("levelConflict")
        local_faction = task.get("factionName")
        overlay_faction = factions.get(qid)
        if overlay_faction and local_faction != overlay_faction:
            flags.append("factionConflict")
        if qid in UNRESOLVED_START_SOURCES:
            flags.append("disputedStartRequirement")
        if qid not in supplemental:
            flags.append("missingSupplemental")

        by_faction = {}
        for faction, results in evaluations.items():
            entry = results[qid]
            by_faction[faction] = {
                "state": entry.state, "reasons": entry.reasons, "uncertainties": entry.uncertainties,
                "missingQuests": entry.missing_quests, "satisfiedAlternatives": entry.satisfied_alternatives,
            }
        if any(row["uncertainties"] for row in by_faction.values()):
            flags.append("uncertaintyInReferenceProfile")
        has_start_data = (
            required or alternatives or others or trader_gates
            or base_level > 1 or extra_level > 1
            or local_faction in ("USEC", "BEAR") or overlay_faction
            or qid in TOUR_GATES_BY_QUEST or qid in STORY_GATES_BY_QUEST
            or task.get("requiredPrestige") or task.get("availableDelaySecondsMin")
            or task.get("availableDelaySecondsMax")
        )
        if not has_start_data and any(row["state"] == "potentially_available" for row in by_faction.values()):
            flags.append("availableWithIssuerAccessOnly")
        records.append({
            "id": qid, "name": task["name"], "flags": flags,
            "prerequisiteStatuses": sorted(capabilities), "conflictingIds": rivals,
            "unresolvedCounters": counters, "states": by_faction,
            "disputedStartSources": UNRESOLVED_START_SOURCES.get(qid, ()),
        })
    counts = Counter(flag for row in records for flag in row["flags"])
    counts["story"] = sum(bool({"tour", "boreas"}.intersection(row["flags"])) for row in records)
    counts["prerequisiteComplete"] = sum("complete" in row["prerequisiteStatuses"] for row in records)
    counts["prerequisiteActive"] = sum("active" in row["prerequisiteStatuses"] for row in records)
    counts["prerequisiteFailed"] = sum("failed" in row["prerequisiteStatuses"] for row in records)
    return {"tasks": len(records), "counts": dict(sorted(counts.items())), "quests": records}


def main():
    supplemental = load_requirements()
    report = {
        "referenceProfile": PROFILE,
        "modes": {mode: audit_mode(mode, load_catalog(mode), supplemental) for mode in MODES},
    }
    output = ROOT / "audit" / "pmc_requirements_audit.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for mode, data in report["modes"].items():
        print(mode, data["tasks"], data["counts"])


if __name__ == "__main__":
    main()
