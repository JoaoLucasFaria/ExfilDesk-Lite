"""Inventory globalVariable consumers in both local catalogs without player data."""
import json
from collections import defaultdict
from pathlib import Path

from app.models.pmc_group_gates import COUNTERS, PRODUCERS
from app.services.traders import get_trader_name

ROOT = Path(__file__).resolve().parents[1]
MODES = ("regular", "pve")


def load_catalog(mode, cache_dir=ROOT / "cache"):
    path = cache_dir / f"tasks_{mode}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def inventory(mode, tasks):
    groups = defaultdict(list)
    for task in tasks:
        trader = get_trader_name(task.get("trader"))
        for requirement in task.get("otherRequirements") or ():
            if requirement.get("type") != "globalVariable":
                continue
            key = (
                trader, requirement["variableId"],
                requirement["compareMethod"], requirement["value"],
            )
            groups[key].append({
                "id": task["id"], "name": task["name"], "conditionId": requirement.get("id"),
            })
    rows = []
    for (trader, variable, comparison, threshold), consumers in sorted(groups.items()):
        counter = COUNTERS.get(variable, {})
        supported = mode in counter.get("modes", ()) and {
            "comparison": comparison, "threshold": threshold,
        } in counter.get("conditions", ())
        rows.append({
            "trader": trader, "variableId": variable, "comparison": comparison,
            "threshold": threshold,
            "coverage": counter["evidence"] if supported else (
                "overlay_partial" if counter.get("evidence") == "overlay_partial" else "unverified"
            ),
            "consumers": sorted(consumers, key=lambda row: (row["name"], row["id"])),
        })
    return rows


def main():
    report = {"catalogs": {}, "counterRules": COUNTERS}
    lines = [
        "# My PMC globalVariable coverage", "",
        "Catalog conditions establish the consumer quest, variable, comparison and threshold.",
        "The two task snapshots expose no counter increments in finish rewards.",
        "The supplemental snapshot contains loyalty, level and prerequisite data, with no producer map.",
        "",
        "Supported comparisons use verified quest pools from TarkovTracker.",
        "Qualifying completions add one point in flat pools. Mechanic LL3 Gunsmith pairs and",
        "the Ragman LL1 Inventory Files / A Big Loss pair each count as one unit.",
        "Faction restrictions in the producer list use the overlay's labels.",
        "Conditions outside the supported comparisons or with unresolved pools still require evidence.",
        "",
        "[Tarkov.dev API documentation](https://tarkov.dev/api/) / "
        "[Supplemental source](https://github.com/szepiz/tarkov-quest-data)", "",
    ]
    for mode in MODES:
        tasks = load_catalog(mode)
        rows = inventory(mode, tasks)
        total = sum(len(row["consumers"]) for row in rows)
        verified = sum(len(row["consumers"]) for row in rows if row["coverage"] == "overlay_verified")
        predicted = sum(len(row["consumers"]) for row in rows if row["coverage"] == "community_prediction")
        automatic = verified + predicted
        report["catalogs"][mode] = {"tasks": len(tasks), "conditions": total,
                                    "automatic": automatic, "verified": verified,
                                    "predicted": predicted, "unverified": total - automatic, "groups": rows}
        lines += [
            f"## {mode}", "",
            f"{len(tasks)} quests, {total} conditions, {len({row['variableId'] for row in rows})} variables. "
            f"{verified} verified, {predicted} predicted and {total - automatic} unverified conditions.", "",
            "| Trader | Variable | Comparison | Conditions | Coverage |",
            "|---|---|---|---:|---|",
        ]
        for row in rows:
            lines.append(
                f"| {row['trader']} | `{row['variableId']}` | "
                f"`{row['comparison']} {row['threshold']}` | {len(row['consumers'])} | {row['coverage']} |"
            )
        lines.append("")
    names = {task["id"]: task["name"] for task in load_catalog("regular")}
    lines += ["## Supported counter producers", ""]

    def producer_name(qid, rule):
        faction = rule.get("producerFactions", {}).get(qid)
        suffix = f", {faction}" if faction else ""
        return f"{names.get(qid, qid)} (`{qid}`{suffix})"

    for variable, rule in sorted(COUNTERS.items(), key=lambda item: item[1]["trader"]):
        if variable not in PRODUCERS:
            continue
        units = []
        for group in rule.get("producerGroups", [[qid] for qid in rule.get("producers", ())]):
            members = group["anyOf"] if isinstance(group, dict) else group
            separator = " or " if isinstance(group, dict) else " and "
            unit = separator.join(producer_name(qid, rule) for qid in members)
            units.append(f"[{unit}]" if len(members) > 1 else unit)
        producers = "; ".join(units)
        lines.append(
            f"- **{rule['label']}** (`{variable}`, {rule['evidence']}). "
            f"{producers}. [Source]({rule['source']})"
        )
    lines += ["", "## Partially documented pools", ""]
    for variable, rule in COUNTERS.items():
        if "candidateProducers" not in rule:
            continue
        candidates = ", ".join(producer_name(qid, rule) for qid in rule["candidateProducers"])
        lines.append(
            f"- **{rule['trader']} LL{rule['loyaltyLevel']}** (`{variable}`). "
            f"Unresolved candidates include {candidates}. [Source]({rule['source']})"
        )
    base = ROOT / "audit" / "pmc_counter_coverage"
    base.parent.mkdir(exist_ok=True)
    base.with_suffix(".json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    base.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
