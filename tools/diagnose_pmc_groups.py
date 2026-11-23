"""Offline group gate matrix. Never reads or changes player progress.

Run: python -m tools.diagnose_pmc_groups
"""
import json
from collections import Counter
from pathlib import Path
from app.models.pmc_group_gates import (
    CONDITIONS, COUNTERS, COUNTER_TRADERS, PRODUCERS, PRODUCER_GROUPS, evaluate_global_variable,
)


ROOT=Path(__file__).resolve().parents[1]


def main():
    path=ROOT/'cache/tasks_regular.json'
    if not path.exists():
        raise SystemExit(f'No PvP cache: {path}')
    tasks=json.loads(path.read_text(encoding='utf8'))
    counter_ids=set()
    total=0
    auto=Counter()
    for task in tasks:
        for row in task.get('otherRequirements',[]) or []:
            if row.get('type')!='globalVariable':
                continue
            total+=1
            counter_ids.add(row.get('variableId'))
            status,reason=evaluate_global_variable(row,set())
            auto[status]+=1
    print('=== MY PMC GROUP GATE DIAGNOSTIC ===')
    print(f'PvP quests: {len(tasks)}')
    print(f'globalVariable conditions: {total}')
    print(f'Unique variables: {len(counter_ids)}')
    print(f'Known variables: {len(counter_ids.intersection(COUNTER_TRADERS))}')
    print(f'Mapped automatic rules: {len(CONDITIONS)}')
    print(f'Without player completions: {dict(auto)}')
    for variable, rule in COUNTERS.items():
        if variable in counter_ids and variable in PRODUCERS:
            thresholds = ', '.join(
                f"{row['comparison']} {row['threshold']}" for row in rule['conditions']
            )
            units = PRODUCER_GROUPS.get(variable, PRODUCERS[variable])
            print(f"{rule['label']}: {thresholds}; {len(units)} counting units from "
                  f"{len(PRODUCERS[variable])} quests ({rule['evidence']})")
    if counter_ids - set(COUNTER_TRADERS):
        print('Unmapped variable IDs:', sorted(counter_ids - set(COUNTER_TRADERS)))

if __name__=='__main__':main()
