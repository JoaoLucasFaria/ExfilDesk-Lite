"""Read-only report for special My PMC quest requirements.

Run: python -m tools.diagnose_pmc_special --faction USEC --level 15
"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_special_rules import normalized_statuses, COMPLETE
from app.services.cache_manager import CacheManager
from app.services.pmc_enriched import load_requirements
from tools.pmc_profile_safety import completed_quest_ids


def main():
    parser = ArgumentParser()
    parser.add_argument('--mode', default='regular', choices=('regular', 'pve'))
    parser.add_argument('--faction', default='USEC', choices=('USEC', 'BEAR'))
    parser.add_argument('--level', type=int, default=15)
    parser.add_argument('--snapshot', type=Path, help='Standalone profile database copy. Default: blank progress.')
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    tasks = CacheManager(root / 'cache').load_tasks(args.mode) or []
    enriched = load_requirements()
    if not tasks or not enriched:
        print('Quest or supplemental cache missing. Open Quests and refresh the supplemental snapshot.')
        return
    try:
        completed = completed_quest_ids(args.mode, args.snapshot)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    evaluated = evaluate_quests(tasks, completed, args.level, args.faction, enriched)
    by_id = {str(task['id']): task for task in tasks if isinstance(task, dict) and task.get('id')}

    def name(qid):
        return str(by_id.get(qid, {}).get('name') or qid)

    counts = Counter(entry.state for entry in evaluated.values())
    print(f'=== My PMC special requirements / {args.mode} / {args.faction} lvl {args.level} ===')
    print('Progress: supplied snapshot' if args.snapshot else 'Progress: blank profile')
    print(f'Quest records: {len(tasks)} | supplemental: {len(enriched)} | completed: {len(completed)}')
    print('By state:', ', '.join(f'{state}={count}' for state, count in sorted(counts.items())))
    or_entries = [(qid, row) for qid, row in enriched.items() if row.get('requiresAnyOf')]
    conflicted = [(qid, row) for qid, row in enriched.items() if row.get('failedBy')]
    non_complete = [(qid, row) for qid, row in enriched.items()
                    if any(not normalized_statuses(edge.get('status')).issubset(COMPLETE)
                           for edge in row.get('requires', []) if isinstance(edge, dict))]
    print(f'OR-groups: {len(or_entries)} | conflict lists: {len(conflicted)} | non-completion status gates: {len(non_complete)}')
    for title, entries in (
        ('Alternative paths', or_entries),
        ('Mutual exclusion risk', conflicted),
        ('Active/failed dependencies', non_complete),
    ):
        print(f'\n{title}:')
        for qid, row in entries[:6]:
            evaluation = evaluated.get(qid)
            if not evaluation:
                continue
            print(f'  {name(qid)} -> {evaluation.state}')
            for requirement_id in (row.get('requiresAnyOf') or row.get('failedBy') or [])[:4]:
                print(f'    - {name(requirement_id)}')


if __name__ == '__main__':
    main()
