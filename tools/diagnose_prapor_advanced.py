
"""Audit Prapor's quest-group gates without changing progress."""

import json
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TASKS_FILE = ROOT / "cache" / "tasks_regular.json"
OUTPUT = ROOT / "audit" / "prapor_advanced_groups.json"

PRAPOR_ID = "54cb50c76803fa8b248b4571"

EXPECTED = {
    1: [
        "Bad Rep Evidence",
        "Shootout Picnic",
    ],
    3: [
        "Background Check",
        "Belka and Strelka",
        "Luxurious Life",
    ],
    5: [
        "Oil Run",
        "Power of Persuasion",
        "Shaking Up the Teller",
    ],
}


def identifier(value):
    if isinstance(value, dict):
        return value.get("id", "")
    return value


def load_tasks():
    data = json.loads(
        TASKS_FILE.read_text(encoding="utf-8")
    )

    if isinstance(data, dict):
        data = data.get("data", data)
        if isinstance(data, dict):
            data = data.get("tasks", [])

    if not isinstance(data, list):
        raise ValueError("Invalid tasks cache format")

    return data


def global_gates(task):
    result = []

    for req in task.get("otherRequirements") or []:
        if not isinstance(req, dict):
            continue

        if req.get("type") != "globalVariable":
            continue

        result.append({
            "variableId": identifier(req.get("variableId")),
            "operator": req.get("compareMethod"),
            "value": req.get("value"),
        })

    return result


def main():
    tasks = load_tasks()

    prapor = [
        task for task in tasks
        if isinstance(task, dict)
        and identifier(task.get("trader")) == PRAPOR_ID
    ]

    grouped = defaultdict(list)
    observed = []

    for task in prapor:
        gates = global_gates(task)

        record = {
            "id": task.get("id"),
            "name": task.get("name"),
            "level": task.get("minPlayerLevel"),
            "gates": gates,
        }

        observed.append(record)

        for gate in gates:
            key = (
                str(gate["variableId"]),
                str(gate["operator"]),
                str(gate["value"]),
            )

            grouped[key].append(task.get("name", ""))

    print("=== PRAPOR GROUP AUDIT ===")
    print(f"Total cached tasks: {len(tasks)}")
    print(f"Prapor tasks: {len(prapor)}")

    print("\n=== DETECTED GLOBAL COUNTERS ===")

    for key, names in sorted(grouped.items()):
        variable_id, operator, value = key

        print(f"\nVariable: {variable_id}")
        print(f"Required: {operator} {value}")

        for name in sorted(names):
            print(f"  - {name}")

    print("\n=== EXPECTED LL1 GROUPS ===")

    findings = {}

    for threshold, quest_names in EXPECTED.items():
        print(f"\nGroup threshold: {threshold}")

        for name in quest_names:
            matches = [
                row for row in observed
                if row["name"] == name
                or str(row["name"]).startswith(name + " [")
            ]

            if not matches:
                print(f"  MISSING: {name}")
                findings[name] = []
                continue

            findings[name] = matches

            for row in matches:
                print(f"  {row['name']}")
                print(f"    Quest ID: {row['id']}")

                if not row["gates"]:
                    print("    No globalVariable gate")

                for gate in row["gates"]:
                    print(
                        f"    {gate['variableId']}: "
                        f"{gate['operator']} {gate['value']}"
                    )

    report = {
        "trader": "Prapor",
        "traderId": PRAPOR_ID,
        "totalTasks": len(tasks),
        "praporTasks": len(prapor),
        "groupedCounters": [
            {
                "variableId": key[0],
                "operator": key[1],
                "value": key[2],
                "quests": sorted(names),
            }
            for key, names in sorted(grouped.items())
        ],
        "expectedGroups": EXPECTED,
        "expectedQuestFindings": findings,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"\nReport saved: {OUTPUT}")


if __name__ == "__main__":
    main()
