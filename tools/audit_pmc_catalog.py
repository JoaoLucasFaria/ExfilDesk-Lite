"""Read-only audit of the quest requirements in the user's own cache.

Examples:
  python -m tools.audit_pmc_catalog --mode regular --faction BEAR --level 1 --all-traders-ll1
  python -m tools.audit_pmc_catalog --mode pve --faction USEC --level 15 --trader Jaeger=2

Never reads or changes player progress, preferences, SQLite or quest-cache files.
Reports are written to audit/pmc_<mode>_audit.{json,md}.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_requirement_catalog import (
    CURATED_TRADER_GATES, CURATED_GATE_SOURCES, collect_trader_requirements,
)
from app.models.pmc_story_gates import STORY_GATES_BY_QUEST
from app.models.pmc_trader_levels import LOYALTY_TRADERS
from app.services.cache_manager import CacheManager
from app.services.pmc_enriched import load_requirements
from app.services.traders import get_trader_name

ROOT = Path(__file__).resolve().parents[1]


def _ll_argument(value: str) -> tuple[str, int]:
    if '=' not in value:
        raise argparse.ArgumentTypeError('Use --trader Jaeger=2')
    name, raw = value.split('=', 1)
    name = next((s for s in LOYALTY_TRADERS if s.casefold() == name.strip().casefold()), None)
    if name is None:
        raise argparse.ArgumentTypeError('Unknown trader name')
    try:
        level = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('Trader level must be 0 to 4') from exc
    if not 0 <= level <= 4:
        raise argparse.ArgumentTypeError('Trader level must be 0 to 4')
    return (name, level)


def _is_nonempty(value):
    return value not in (None, '', [], {})


def audit(tasks: list[dict], enriched: dict[str, dict], faction: str, level: int,
          traders: dict[str, int]) -> dict:
    evaluations = evaluate_quests(tasks, set(), level, faction, enriched, trader_levels=traders)
    per_quest = []
    alerts = Counter()
    results = Counter()
    names = set()
    for task in tasks:
        qid = task.get('id')
        if not isinstance(qid, str) or qid not in evaluations:
            continue
        entry = evaluations[qid]
        names.add(qid)
        extra = enriched.get(qid)
        issues = []
        if not isinstance(extra, dict):
            issues.append('Not present in supplemental snapshot')
            extra = {}
        if qid in CURATED_TRADER_GATES:
            issues.append('Curated LL requirement: absent from supplemental source')
        loyalty = extra.get('loyalty') or []
        if isinstance(loyalty, list) and any(
            isinstance(row, dict) and isinstance(row.get('level'), int)
            and row['level'] >= 2 for row in loyalty
        ) and not extra.get('traderRequirements'):
            issues.append('LL2+ exists only in supplemental loyalty')
        if not any(_is_nonempty(task.get(k)) or _is_nonempty(extra.get(k)) for k in
                   ('taskRequirements', 'requires', 'traderRequirements', 'loyalty', 'otherRequirements')) \
                and qid not in CURATED_TRADER_GATES and qid not in STORY_GATES_BY_QUEST:
            issues.append('No published quest/trader prerequisites in the supplied data')
        if _is_nonempty(task.get('otherRequirements')):
            issues.append('Special dialogue/other requirement')
        if _is_nonempty(task.get('failConditions')) or _is_nonempty(extra.get('failedBy')):
            issues.append('Exclusive/failed quest branch needs status-aware checking')
        if _is_nonempty(extra.get('requiresAnyOf')):
            issues.append('OR prerequisite branch')
        raw_trader_reqs = extra.get('traderRequirements')
        if isinstance(raw_trader_reqs, list) and any(
            isinstance(g, dict) and g.get('kind', g.get('requirementType')) == 'reputation'
            for g in raw_trader_reqs
        ):
            issues.append('Trader reputation is not tracked in the PMC profile')
        _, warnings = collect_trader_requirements(task, extra)
        issues.extend(warnings)
        for issue in set(issues):
            alerts[issue] += 1
        results[entry.state] += 1
        per_quest.append({
            'id': qid,
            'name': entry.name,
            'issuer': get_trader_name(task.get('trader')),
            'state': entry.state,
            'notes': list(entry.reasons),
            'missingPrerequisites': list(entry.missing_quests),
            'supplementalMinPlayerLevel': extra.get('minPlayerLevel'),
            'baseMinPlayerLevel': task.get('minPlayerLevel'),
            'baseTraderRequirements': task.get('traderRequirements'),
            'supplementalTraderRequirements': extra.get('traderRequirements'),
            'supplementalLoyalty': extra.get('loyalty'),
            'curatedTraderRequirements': CURATED_TRADER_GATES.get(qid, ()),
            'curatedSource': CURATED_GATE_SOURCES.get(qid),
            'issues': issues,
        })
    per_quest.sort(key=lambda x: (x['name'].casefold(), x['id']))
    return {
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'description': 'Local static audit. Availability is a prediction, not an official in-game validation.',
        'profile': {'faction': faction, 'level': level, 'traders': traders,
                    'completedQuestCount': 0},
        'counts': {'tasks': len(names), 'supplemental': len(enriched),
                   'states': dict(results), 'issueTypes': dict(alerts)},
        'quests': per_quest,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('regular', 'pve'), default='regular')
    parser.add_argument('--faction', choices=('USEC', 'BEAR'), default='BEAR')
    parser.add_argument('--level', type=int, default=1)
    parser.add_argument('--all-traders-ll1', action='store_true')
    parser.add_argument('--trader', action='append', type=_ll_argument, default=[],
                        metavar='NAME=LL')
    parser.add_argument('--cache-dir', type=Path, default=ROOT / 'cache',
                        help='read-only input directory containing quest and supplemental snapshots')
    parser.add_argument('--output', type=Path, default=ROOT / 'audit', help='report directory')
    args = parser.parse_args()
    quests = args.cache_dir / f'tasks_{args.mode}.json'
    tasks = CacheManager(args.cache_dir).load_tasks(args.mode)
    if not tasks:
        parser.error(f'Missing or invalid quest snapshot: {quests}. Pass --cache-dir with the input snapshots.')
    supplement = args.cache_dir / 'pmc_requirements.json'
    try:
        enriched = load_requirements(supplement)
    except (OSError, ValueError, TypeError, RecursionError) as error:
        parser.error(f'Invalid supplemental snapshot: {supplement}. {error}')
    if not enriched:
        parser.error(f'Missing supplemental snapshot: {supplement}. Pass --cache-dir with the input snapshots.')
    traders = {name: 1 for name in LOYALTY_TRADERS} if args.all_traders_ll1 else {}
    traders.update(args.trader)
    report = audit(tasks, enriched, args.faction, args.level, traders)
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    base = output / f'pmc_{args.mode}_audit'
    (base.with_suffix('.json')).write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    lines = [
        '# My PMC quest requirement audit', '',
        f"Mode: {args.mode}; faction: {args.faction}; PMC level: {args.level}",
        f"User quest progress is **not** read. {report['counts']['tasks']} local quests and {len(enriched)} supplemental records.",
        '', '## Result states', '',
    ]
    for state, number in sorted(report['counts']['states'].items()):
        lines.append(f'- {state}: {number}')
    lines.extend(['', '## Data quality flags', ''])
    for label, number in sorted(report['counts']['issueTypes'].items(), key=lambda x: (-x[1], x[0])):
        lines.append(f'- {number}: {label}')
    lines.extend(['', '## Highest-priority quests to review', '',
                  '| Quest | Trader | State | Potential issue |', '|---|---|---|---|'])
    highlighted = sorted(
        (q for q in report['quests'] if q['issues']),
        key=lambda q: (
            0 if q['curatedSource'] else 1 if 'LL2+ exists only in supplemental loyalty' in q['issues'] else 2,
            q['name'].casefold(),
        ),
    )
    for q in highlighted[:120]:
        issue = '; '.join(q['issues']).replace('|', '/')
        name = str(q['name']).replace('|', '/')
        lines.append(f"| {name} | {q['issuer']} | {q['state']} | {issue} |")
    lines.extend(['', 'Full audit records, including source fields and IDs, are in the JSON file.',
                  'A quest without published prerequisites is **not** proof it is available in-game.', ''])
    base.with_suffix('.md').write_text('\n'.join(lines), encoding='utf-8')
    print('=== MY PMC — CATALOG AUDIT ===')
    print(f"Quests: {report['counts']['tasks']}; supplemental: {len(enriched)}")
    print('States:', dict(sorted(report['counts']['states'].items())))
    for label, number in sorted(report['counts']['issueTypes'].items(), key=lambda x: -x[1])[:12]:
        print(f'  {number:3}  {label}')
    print('Saved:', base.with_suffix('.md'))
    print('Saved:', base.with_suffix('.json'))


if __name__ == '__main__':
    main()
