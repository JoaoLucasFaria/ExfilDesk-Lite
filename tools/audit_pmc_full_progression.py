"""Generate the My PMC progression audit without opening SQLite or QSettings."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_group_gates import COUNTERS, verified_producer_factions
from app.models.pmc_requirement_catalog import collect_trader_requirements
from app.models.pmc_special_rules import (
    read_failure_requirements, read_prerequisite_groups, resolve_variant_requirements,
)
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF, STORY_GATES_BY_QUEST, TOUR_GATES_BY_QUEST
from app.models.pmc_trader_levels import LOYALTY_TRADERS
from app.models.quest_status import (
    ACTIVE, COMPLETE, COMPLETED, FAILED, TRACKED_REQUIREMENT_STATUSES, status_matches,
)
from app.services.pmc_enriched import load_requirements
from app.services.traders import get_trader_name
from tools.audit_pmc_counters import MODES, ROOT, inventory, load_catalog
from tools.pmc_progression_simulator import (
    DEFAULT_PLAN, INITIAL_LEVELS, POLICIES, Checkpoint, evaluation_record, run_scenario,
)


MODE_STATUS_SOURCES = (
    'https://json.tarkov.dev/pve/tasks',
    'https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve',
)
EXTERNAL_CHECKS = (
    {
        'quests': ['63966faeea19ac7ed845db2c'], 'confidence': 'high for missing local dependency',
        'description': 'Information Source retains an absent predecessor in the supplemental snapshot. '
                       'The current Lightkeeper chain and access need confirmation in this catalog.',
        'sources': ['https://www.escapefromtarkov.com/news/id/408',
                    'https://tarkov.aquapado.com/guide/en/start/'],
    },
    {
        'quests': ['675c15fbf7da9792a4059871'], 'confidence': 'high for missing local dependency',
        'description': 'Provide Viewership references a PvP Easy Money template in PvE. The PvE '
                       'wiki link does not establish its accepted status in the game.',
        'sources': ['https://json.tarkov.dev/pve/tasks',
                    'https://tarkov.aquapado.com/guide/en/quest/provide-viewership/'],
    },
    {
        'quests': ['6752f6d83038f7df520c83e8'], 'confidence': 'high for conflicting sources',
        'description': 'A Helping Hand has conflicting public requirements for player level and '
                       'Mechanic LL. The exact in-game start rule remains unresolved.',
        'sources': ['https://tarkov.aquapado.com/guide/en/quest/a-helping-hand/'],
    },
    {
        'quests': ['673f629c5b555b53460cf827'], 'confidence': 'high for omitted alternate status',
        'description': 'Building Foundations has a recorded Swift Retribution branch. '
                       'The Inevitable Response branch still needs evidence of accepted states, '
                       'and BTR Driver access needs a profile input.',
        'sources': ['https://tarkov.aquapado.com/guide/en/quest/building-foundations/'],
    },
    {
        'quests': [], 'confidence': 'high for unsupported increment evidence',
        'description': 'Seven LL4 comparisons have no verified increment rule. Special trader access, '
                       'unmodeled events, reputation and timed unlocks can also limit the simulation.',
        'sources': ['https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=regular',
                    'https://tarkovtracker.org/api/tarkov/tasks-core?gameMode=pve'],
    },
)


def _cycle_components(graph):
    """Return strongly connected sets, including self-loops."""
    def visit(start):
        visited, stack = set(), list(graph[start])
        while stack:
            current = stack.pop()
            if current not in visited:
                visited.add(current)
                stack.extend(graph[current] - visited)
        return visited

    reachable = {node: visit(node) for node in graph}
    cycles = {
        tuple(sorted(other for other in reachable[node] if node in reachable[other]))
        for node in graph if node in reachable[node]
    }
    return sorted(cycles)


def _edge_record(edge):
    record = {'questId': edge.quest_id, 'acceptedStatuses': sorted(edge.statuses)}
    if edge.disputed_statuses:
        record['disputedStatuses'] = sorted(edge.disputed_statuses)
    return record


def _status_set(edge):
    if not edge.statuses or edge.disputed_statuses or edge.statuses - TRACKED_REQUIREMENT_STATUSES:
        return None
    return {status for status in (ACTIVE, COMPLETED, FAILED) if status_matches(status, edge.statuses)}


def _contradictions(mandatory, alternatives):
    """Prove conflicts within one start check, using only explicit supported states."""
    allowed = {}
    for edge in mandatory:
        states = _status_set(edge)
        if states is not None:
            allowed[edge.quest_id] = allowed.get(edge.quest_id, states) & states
    conflicts = [{'kind': 'disjointMandatoryStatuses', 'questId': qid}
                 for qid, statuses in allowed.items() if not statuses]
    if alternatives and all(
        edge.quest_id in allowed and _status_set(edge) is not None
        and not (allowed[edge.quest_id] & _status_set(edge)) for edge in alternatives
    ):
        conflicts.append({'kind': 'allAlternativesConflictWithMandatoryStatuses'})
    return conflicts


def inspect_catalog(tasks, supplemental, mode):
    """Inspect catalog structure without assuming the existence of any game state."""
    by_id = {task['id']: task for task in tasks}
    normalized = resolve_variant_requirements(tasks, supplemental)
    factions = verified_producer_factions(mode)
    graph, mandatory_graph = {}, {}
    records = {}
    for qid, task in by_id.items():
        extra = normalized.get(qid, {})
        required, alternatives, warnings = read_prerequisite_groups(task, extra)
        triggers, failure_warnings = read_failure_requirements(task, extra)
        ll, ll_warnings = collect_trader_requirements(task, extra)
        graph[qid] = {edge.quest_id for edge in (*required, *alternatives) if edge.quest_id in by_id}
        # A failed prerequisite could be an externally supplied outcome. A disputed
        # edge or a failed option therefore cannot prove an impossible start cycle.
        mandatory_graph[qid] = {
            edge.quest_id for edge in required if edge.quest_id in by_id
            and (states := _status_set(edge)) and FAILED not in states
        }
        missing = [
            {'questId': edge.quest_id, 'kind': kind}
            for kind, edges in (('mandatory', required), ('alternative', alternatives),
                                ('failureTrigger', triggers))
            for edge in edges if edge.quest_id not in by_id
        ]
        terminal_exclusions = [
            {'questId': edge.quest_id, 'kind': kind, 'statusesThatCannotSatisfy': rejected}
            for kind, edges in (('mandatory', required), ('alternative', alternatives))
            for edge in edges if _status_set(edge) is not None
            if (rejected := [state for state in (COMPLETED, FAILED)
                            if not status_matches(state, edge.statuses)])
        ]
        overlay_faction = factions.get(qid)
        catalog_faction = task.get('factionName')
        counter_conditions = []
        for gate in task.get('otherRequirements') or ():
            if gate.get('type') == 'globalVariable':
                rule = COUNTERS.get(gate.get('variableId'), {})
                condition = {'comparison': gate.get('compareMethod'), 'threshold': gate.get('value')}
                counter_conditions.append({
                    'variableId': gate.get('variableId'), **condition,
                    'supported': mode in rule.get('modes', ()) and condition in rule.get('conditions', ()),
                })
        records[qid] = {
            'id': qid, 'name': task['name'], 'mode': mode, 'trader': get_trader_name(task.get('trader')),
            'knownRequirements': {
                'mandatory': [_edge_record(edge) for edge in required],
                'alternatives': [_edge_record(edge) for edge in alternatives],
                'failureTriggers': [_edge_record(edge) for edge in triggers],
                'onlyAfterFailure': bool(extra.get('onlyAfterFailure')),
                'raidFailureObjectives': [item.get('type') for item in task.get('failConditions') or ()
                                          if item.get('type') != 'taskStatus'],
                'minimumLevel': {'catalog': task.get('minPlayerLevel'), 'supplemental': extra.get('minPlayerLevel')},
                'faction': catalog_faction, 'overlayFaction': overlay_faction,
                'loyaltyRequirements': ll, 'otherRequirements': task.get('otherRequirements') or [],
                'counterConditions': counter_conditions,
                'tour': TOUR_GATES_BY_QUEST.get(qid), 'storyFlags': STORY_GATES_BY_QUEST.get(qid, ()),
                'delay': [task.get('availableDelaySecondsMin'), task.get('availableDelaySecondsMax')],
                'requiredPrestige': task.get('requiredPrestige'),
            },
            'catalogWarnings': [*warnings, *failure_warnings, *ll_warnings],
            'missingReferences': missing, 'cycleComponents': [],
            'contradictoryDependencies': _contradictions(required, alternatives),
            'terminalStatusExclusions': terminal_exclusions,
        }

    for component in _cycle_components(graph):
        for qid in component:
            records[qid]['cycleComponents'].append(component)
    for component in _cycle_components(mandatory_graph):
        for qid in component:
            records[qid]['contradictoryDependencies'].append({
                'kind': 'mandatoryStartCycle', 'members': component,
            })
    return records


def _run_details(run):
    by_kind = Counter(event['kind'] for event in run['events'])
    return {
        'policy': run['policy'], 'faction': run['faction'], 'eventCounts': dict(by_kind),
        'stateCounts': dict(Counter(entry.state for entry in run['final'].values())),
        'limitReached': run['limitReached'], 'engineFindings': run['findings'],
        'events': run['events'],
    }


def _compare_snapshots(tasks, supplemental, mode, records, reference):
    """Compare identical broadly enabled profiles, varying one recorded prerequisite at a time."""
    upstream = {edge['questId'] for row in records.values()
                for key in ('mandatory', 'alternatives') for edge in row['knownRequirements'][key]
                if (set(edge['acceptedStatuses']) | set(edge.get('disputedStatuses', ()))) & {ACTIVE, FAILED}}
    histories = [{}] + [{qid: status} for qid, status in product(sorted(upstream), (ACTIVE, COMPLETED, FAILED))]
    changes = defaultdict(set)
    for faction, statuses in product(('USEC', 'BEAR'), histories):
        args = (tasks, None, 50, faction, supplemental, dict.fromkeys(LOYALTY_TRADERS, 4), {BOREAS_C1_HANDOFF})
        kwargs = {'mode': mode, 'tour_stage': 8, 'quest_statuses': statuses}
        old = reference(*args, **kwargs)
        current = evaluate_quests(*args, **kwargs)
        for qid, entry in current.items():
            if old[qid].state != entry.state:
                changes[qid].add((old[qid].state, entry.state))
    expected = {qid for qid, row in records.items()
                if any(edge.get('disputedStatuses') for key in ('mandatory', 'alternatives')
                       for edge in row['knownRequirements'][key])}
    return {
        'profiles': 2 * len(histories),
        'changes': {qid: sorted(transitions) for qid, transitions in sorted(changes.items())},
        'unexpectedQuestIds': sorted(set(changes) - expected),
    }


def audit_mode(tasks, supplemental, mode, *, plan=DEFAULT_PLAN, policies=POLICIES,
               max_events=1400, reference=None):
    records = inspect_catalog(tasks, supplemental, mode)
    runs = [run_scenario(tasks, supplemental, mode=mode, faction=faction, policy=policy,
                         plan=plan, max_events=max_events)
            for faction, policy in product(('USEC', 'BEAR'), policies)]
    for qid, row in records.items():
        row['initial'] = {}
        row['simulations'] = {}
        for faction in ('USEC', 'BEAR'):
            group = [run for run in runs if run['faction'] == faction]
            row['initial'][faction] = evaluation_record(group[0]['initial'][qid])
            row['simulations'][faction] = {
                run['policy']: {
                    'firstAvailableEvent': run['firstAvailable'].get(qid),
                    'statesSeen': sorted(run['seen'][qid]),
                    'satisfiedAlternativeIds': sorted(run['satisfiedAlternatives'][qid]),
                    'final': evaluation_record(run['final'][qid]),
                }
                for run in group
            }
        witnessed = any(result['firstAvailableEvent'] is not None
                        for policies in row['simulations'].values() for result in policies.values())
        row['reachability'] = 'witnessedInSimulation' if witnessed else 'notWitnessedInSimulation'
        if row['contradictoryDependencies']:
            row['confidence'] = 'logical proof within catalog start conditions'
        elif row['missingReferences']:
            row['confidence'] = 'confirmed catalog gap; in-game result unresolved'
        elif witnessed:
            row['confidence'] = 'witnessed under recorded simulation inputs'
        else:
            row['confidence'] = 'bounded evidence only; in-game result unresolved'

    counter_rows = inventory(mode, tasks)
    start_edges = [row['knownRequirements']['mandatory'] + row['knownRequirements']['alternatives']
                   for row in records.values()]
    requirements = [row['knownRequirements'] for row in records.values()]
    uncertainty_messages = Counter()
    for row in records.values():
        for message in {msg for policies in row['simulations'].values() for run in policies.values()
                        for msg in run['final']['uncertainties']}:
            uncertainty_messages[message] += 1
    counts = {
        'quests': len(tasks),
        'questsByRequirement': {
            'active': sum(any(ACTIVE in edge['acceptedStatuses'] for edge in edges) for edges in start_edges),
            'complete': sum(any(COMPLETE.intersection(edge['acceptedStatuses'])
                                for edge in edges) for edges in start_edges),
            'failed': sum(any(FAILED in edge['acceptedStatuses'] for edge in edges) for edges in start_edges),
            'alternatives': sum(bool(req['alternatives']) for req in requirements),
            'questFailureTriggers': sum(bool(req['failureTriggers']) for req in requirements),
            'raidFailureObjectives': sum(bool(req['raidFailureObjectives']) for req in requirements),
            'tourOrBoreas': sum(bool(req['tour'] is not None or req['storyFlags']) for req in requirements),
            'explicitLoyalty': sum(bool(req['loyaltyRequirements']) for req in requirements),
            'faction': sum(bool(req['overlayFaction'] or req['faction'] in ('USEC', 'BEAR')) for req in requirements),
        },
        'finalUncertaintiesByQuest': dict(uncertainty_messages.most_common()),
        'counterConditions': sum(len(row['consumers']) for row in counter_rows),
        'verifiedCounterConditions': sum(len(row['consumers']) for row in counter_rows
                                        if row['coverage'] == 'overlay_verified'),
        'missingStartReferenceQuests': sum(any(edge['kind'] != 'failureTrigger'
                                               for edge in row['missingReferences'])
                                           for row in records.values()),
        'missingFailureReferenceQuests': sum(any(edge['kind'] == 'failureTrigger'
                                                 for edge in row['missingReferences'])
                                             for row in records.values()),
        'questsWithCircularReference': sum(bool(row['cycleComponents']) for row in records.values()),
        'questsWithProvenCatalogContradiction': sum(bool(row['contradictoryDependencies'])
                                                   for row in records.values()),
        'questsWithDisputedStatus': sum(any(edge.get('disputedStatuses')
                                            for key in ('mandatory', 'alternatives')
                                            for edge in row['knownRequirements'][key])
                                        for row in records.values()),
        'witnessedQuests': sum(row['reachability'] == 'witnessedInSimulation' for row in records.values()),
        'notWitnessedQuests': sum(row['reachability'] == 'notWitnessedInSimulation' for row in records.values()),
        'engineFindingQuestIds': sorted({finding['id'] for run in runs for finding in run['findings']}),
    }
    return {
        'summary': counts,
        'scenarios': [_run_details(run) for run in runs],
        'quests': list(records.values()),
        'comparison': _compare_snapshots(tasks, supplemental, mode, records, reference) if reference else None,
    }


def build_report(*, plan=DEFAULT_PLAN, max_events=1400, reference=None, cache_dir=ROOT / 'cache'):
    supplement = cache_dir / 'pmc_requirements.json'
    supplemental = load_requirements(supplement)
    modes = {mode: audit_mode(load_catalog(mode, cache_dir), supplemental, mode, plan=plan,
                              max_events=max_events, reference=reference) for mode in MODES}
    by_mode = {mode: {row['id']: row for row in data['quests']} for mode, data in modes.items()}
    pvp, pve = (by_mode[mode] for mode in MODES)
    shared = pvp.keys() & pve.keys()
    inputs = {f'cache/tasks_{mode}.json': cache_dir / f'tasks_{mode}.json' for mode in MODES}
    inputs['cache/pmc_requirements.json'] = supplement
    inputs['app/models/pmc_group_counters.json'] = ROOT / 'app' / 'models' / 'pmc_group_counters.json'
    return {
        'scope': 'Bounded simulation of the production evaluator, with no player storage access.',
        'inputSha256': {name: sha256(path.read_bytes()).hexdigest()
                        for name, path in inputs.items() if path.is_file()},
        'initialProfile': {'level': 1, 'tourStage': 0, 'traderLevels': dict.fromkeys(LOYALTY_TRADERS, 0) | INITIAL_LEVELS},
        'plan': [asdict(step) for step in plan],
        'policies': [asdict(policy) for policy in POLICIES],
        'eventLimitPerScenario': max_events,
        'modes': modes,
        'counterRules': COUNTERS,
        'modeDifferences': {
            'onlyPvP': sorted(pvp.keys() - pve.keys()), 'onlyPvE': sorted(pve.keys() - pvp.keys()),
            'sharedIdsWithDifferentRequirements': sorted(qid for qid in shared
                if pvp[qid]['knownRequirements'] != pve[qid]['knownRequirements']),
            'sharedIdsWithDifferentWitnesses': sorted(qid for qid in shared
                if pvp[qid]['reachability'] != pve[qid]['reachability']),
        },
        'externalChecks': EXTERNAL_CHECKS,
        'defectsFixed': [{
            'rule': 'The evaluator treated the supplemental status as confirmed when the two sources '
                    'disagreed on that prerequisite. A disputed status now produces an uncertainty.',
            'confidence': 'high for the contradictory classifications; actual Active acceptance remains unresolved',
            'sources': MODE_STATUS_SOURCES,
            'affectedQuestIds': sorted({row['id'] for data in modes.values() for row in data['quests']
                if any(edge.get('disputedStatuses') for key in ('mandatory', 'alternatives')
                       for edge in row['knownRequirements'][key])}),
        }],
    }

LANES = {
    'potentially_available': 'Available', 'needs_review': 'Verify', 'upcoming': 'Upcoming',
    'faction_locked': 'Other faction', 'completed': 'Completed', 'active': 'Active', 'failed': 'Failed',
}


def _quest_reference(row):
    return f"{row['name']} (`{row['id']}`)"


def _as_lane(state):
    return LANES.get(state, state)


def render_markdown(report):
    lines = [
        '# My PMC progression audit', '',
        '| Mode | Quests | Calculable counter conditions | Witnessed starts | No witnessed start |'
        ' Missing start references | Missing failure references | Circular references | Proven contradictions |'
        ' Disputed status rules |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',
    ]
    for mode, info in report['modes'].items():
        counts = info['summary']
        lines.append(
            f"| {mode} | {counts['quests']} | {counts['verifiedCounterConditions']}/{counts['counterConditions']} "
            f"| {counts['witnessedQuests']} | {counts['notWitnessedQuests']} "
            f"| {counts['missingStartReferenceQuests']} | {counts['missingFailureReferenceQuests']} "
            f"| {counts['questsWithCircularReference']} | {counts['questsWithProvenCatalogContradiction']} "
            f"| {counts['questsWithDisputedStatus']} |"
        )
    lines.extend([
        '', 'A witnessed start means the production evaluator returned Available with no blockers, missing '
        'quests or uncertainties in at least one run. Verify is the evaluator\'s uncertain state within '
        'the My PMC Upcoming tab.', '',
        'Rebuild the report with `python -m tools.audit_pmc_full_progression`. Use `--plan PATH` '
        'to replay a JSON checkpoint list in the format included in the machine-readable report. '
        'The audit reads the local caches and keeps profiles in memory. The JSON records the input '
        'checksums and counter definitions. Pass a historical evaluator as `reference` to '
        '`build_report` to compare classifications under identical profile inputs.', '',
        '`regular` identifies the PvP catalog and `pve` identifies the PvE catalog.', '',
        '## Simulation inputs and confidence', '',
        'Each faction and mode starts at level 1 with an empty quest history, Tour at Ground Zero and '
        'Therapist, Ragman and Fence at LL1. Other trader access and changes in level, LL, Tour and '
        'Boreas are recorded as explicit checkpoints or catalog trader-unlock rewards. LL checkpoints '
        'apply to already accessible core traders.', '',
        'Available quests can be started. Turn-ins model successfully finishing accepted objectives when '
        'the evaluator reports no uncertainty. An opted-in failure requires a catalog raid failure '
        'condition. Quest objectives, XP, reputation, timed unlocks and all in-game routes are outside '
        'the simulation. A start witnessed in one simulation is conditional on those recorded inputs.', '',
        'The machine-readable report includes exact checkpoints, events, quest status transitions, '
        'alternative prerequisites witnessed, and blocker and uncertainty messages at the start and end of each run.', '',
        '## Simulation results', '',
        '| Mode | Faction | Policy | Starts | Turn-ins | Raid failures | Active at end | Verify at end |'
        ' Quests with witnessed OR options | Engine findings | Event limit |',
        '| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |',
    ])
    for mode, info in report['modes'].items():
        for scenario in info['scenarios']:
            faction, policy = scenario['faction'], scenario['policy']
            events, states = scenario['eventCounts'], scenario['stateCounts']
            alternatives = sum(bool(row['simulations'][faction][policy]['satisfiedAlternativeIds'])
                               for row in info['quests'])
            lines.append(
                f"| {mode} | {faction} | {policy} | {events.get('start', 0)} | {events.get('turnIn', 0)} "
                f"| {events.get('raidFailure', 0)} | {states.get('active', 0)} | {states.get('needs_review', 0)} "
                f"| {alternatives} | {len(scenario['engineFindings'])} "
                f"| {'Reached' if scenario['limitReached'] else 'Within limit'} |"
            )
    lines.extend(['', '### Dependencies and gates', '',
                  'Counts refer to quests in the catalog. A quest can count in several rows.', '',
                  '| Requirement | PvP | PvE |', '| --- | ---: | ---: |'])
    by_requirement = [info['summary']['questsByRequirement'] for info in report['modes'].values()]
    for key, label in (
        ('active', 'Accepts Active'), ('complete', 'Accepts Completed'), ('failed', 'Accepts Failed'),
        ('alternatives', 'Alternative start paths'), ('questFailureTriggers', 'Triggers from another quest'),
        ('raidFailureObjectives', 'Raid failure objectives'), ('tourOrBoreas', 'Tour or Boreas'),
        ('explicitLoyalty', 'Explicit trader LL requirement'), ('faction', 'Faction restriction'),
    ):
        lines.append(f"| {label} | {by_requirement[0][key]} | {by_requirement[1][key]} |")
    mode_differences = report['modeDifferences']
    lines.extend(['', f"{len(mode_differences['onlyPvP'])} quest IDs are PvP-only and "
                  f"{len(mode_differences['onlyPvE'])} are PvE-only. "
                  f"{len(mode_differences['sharedIdsWithDifferentRequirements'])} shared IDs have different "
                  f"recorded requirements. {len(mode_differences['sharedIdsWithDifferentWitnesses'])} "
                  "shared IDs have a witnessed start in only one mode."])
    lines.extend(['', '### Exclusive turn-in paths', '',
                  '| Mode | Faction | Policy | Chemical turn-in | Supply Plans turn-in |',
                  '| --- | --- | --- | --- | --- |'])
    chemical = {'597a0f5686f774273b74f676', '597a171586f77405ba6887d3', '597a160786f77477531d39d2'}
    supply = {'596a0e1686f7741ddf17dbee', '596a101f86f7741ddb481582'}
    for mode, info in report['modes'].items():
        names = {row['id']: row['name'] for row in info['quests']}
        for scenario in info['scenarios']:
            turned_in = {event['questId'] for event in scenario['events'] if event['kind'] == 'turnIn'}
            outcomes = [' / '.join(names[qid] for qid in sorted(group & turned_in)) or 'No turn-in'
                        for group in (chemical, supply)]
            lines.append(f"| {mode} | {scenario['faction']} | {scenario['policy']} | "
                         + ' | '.join(outcomes) + ' |')

    lines.extend(['', '## Confirmed engine defects and before/after comparison', ''])
    for item in report['defectsFixed']:
        sources = ' '.join(f'[Source {number}]({url})'
                           for number, url in enumerate(item['sources'], 1))
        lines.append(f"- {item['rule']} Confidence is {item['confidence']}. {sources}")
    for mode, info in report['modes'].items():
        comparison = info['comparison']
        if comparison is None:
            continue
        by_id = {row['id']: row for row in info['quests']}
        lines.extend(['', f"**{mode}** compared on {comparison['profiles']} identical profile snapshots."])
        for qid, transitions in comparison['changes'].items():
            states = ', '.join(f'{_as_lane(old)} → {_as_lane(new)}' for old, new in transitions)
            lines.append(f"- {_quest_reference(by_id[qid])} changed from {states}.")
        if not comparison['changes']:
            lines.append('- All classifications matched.')
        lines.append(f"- The audit recorded {len(comparison['unexpectedQuestIds'])} unexpected classification changes.")
    if all(data['comparison'] is None for data in report['modes'].values()):
        lines.extend(['', 'This run did not provide a reference evaluator for before/after comparison.'])

    lines.extend(['', '## Missing or conflicting input', '',
                  'The JSON includes a frequency table of end-of-run uncertainties. Counts are per quest. '
                  'Special trader access, unlock delays and prestige requirements require profile data '
                  'outside the simulated inputs.', ''])
    for mode, info in report['modes'].items():
        for row in info['quests']:
            for missing in row['missingReferences']:
                lines.append(f"- {mode} {_quest_reference(row)} references absent `{missing['questId']}` "
                             f"through a {missing['kind']} edge. Confidence is high for the catalog gap.")
            for edge in row['knownRequirements']['mandatory'] + row['knownRequirements']['alternatives']:
                if edge.get('disputedStatuses'):
                    supported = ', '.join(edge['acceptedStatuses']) or 'none'
                    disputed = ', '.join(edge['disputedStatuses'])
                    lines.append(f"- {mode} {_quest_reference(row)} has conflicting requirements for "
                                 f"`{edge['questId']}`. Shared status: {supported}. Disputed status: {disputed}.")
    lines.extend(['', '### External follow-up', ''])
    for item in report['externalChecks']:
        sources = ' '.join(f'[Source {number}]({url})'
                           for number, url in enumerate(item['sources'], 1))
        lines.append(f"- {item['description']} Confidence is {item['confidence']}. {sources}")
    for mode, info in report['modes'].items():
        pending = [f"{_quest_reference(row)} ({gate['comparison']} {gate['threshold']})"
                   for row in info['quests'] for gate in row['knownRequirements']['counterConditions']
                   if not gate['supported']]
        lines.extend(['', f"**{mode} unresolved counters**  " + ', '.join(pending)])

    lines.extend(['', '## Circles, contradictions and scenario limits', ''])
    for mode, info in report['modes'].items():
        cycles = {tuple(cycle) for row in info['quests'] for cycle in row['cycleComponents']}
        contradictions = [row for row in info['quests'] if row['contradictoryDependencies']]
        lines.append(f"- {mode} has {len(cycles)} circular groups and {len(contradictions)} quests "
                     "with a proven contradiction in their catalog start conditions.")
        for cycle in sorted(cycles):
            lines.append('- Circular reference involving ' + ', '.join(f'`{qid}`' for qid in cycle) + '.')
        for row in contradictions:
            kinds = ', '.join(sorted({item['kind'] for item in row['contradictoryDependencies']}))
            lines.append(f'- {_quest_reference(row)} has {kinds}.')
    lines.extend([
        '', 'The per-quest table marks any quest without a witnessed start. Conditions involving story, '
        'LL, faction, unknown counters or exclusive histories can limit a run. The JSON also records '
        'which Completed or Failed upstream states cannot satisfy a specific start edge and keeps '
        'start dependencies separate from raid and exclusivity failure conditions.', '',
        '## Complete catalog results', '',
        'Initial states show USEC / BEAR. Final states show each faction\'s distinct results across all '
        'policies. See the JSON for the full known requirements and explanations per quest and policy.', '',
    ])
    for mode, info in report['modes'].items():
        lines.extend([
            f'### {mode}', '',
            '| Quest | Trader | Initial USEC / BEAR | Final USEC | Final BEAR | Witnessed start |',
            '| --- | --- | --- | --- | --- | --- |',
        ])
        for row in sorted(info['quests'], key=lambda item: (item['trader'], item['name'], item['id'])):
            initial = ' / '.join(_as_lane(row['initial'][faction]['state']) for faction in ('USEC', 'BEAR'))
            final = [' / '.join(sorted({_as_lane(data['final']['state']) for data in policies.values()}))
                     for policies in row['simulations'].values()]
            witnessed = ', '.join(faction for faction, policies in row['simulations'].items()
                                  if any(run['firstAvailableEvent'] is not None for run in policies.values()))
            lines.append(f"| {_quest_reference(row).replace('|', '/')} | {row['trader']} | {initial} "
                         f"| {' | '.join(final)} | {witnessed or 'None in these runs'} |")
        lines.append('')
    return '\n'.join(lines)


def write_report(report, output=ROOT / 'audit'):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'pmc_full_progression_audit.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )
    (output / 'pmc_full_progression_audit.md').write_text(render_markdown(report), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-dir', type=Path, default=ROOT / 'cache', help='read-only input snapshot directory')
    parser.add_argument('--plan', type=Path, help='JSON list of controlled checkpoints')
    parser.add_argument('--max-events', default=1400, type=int, help='event limit for each scenario')
    parser.add_argument('--output', type=Path, default=ROOT / 'audit', help='report directory')
    args = parser.parse_args()
    plan = DEFAULT_PLAN
    if args.plan:
        plan = tuple(Checkpoint(**step) for step in json.loads(args.plan.read_text(encoding='utf-8')))
    try:
        report = build_report(plan=plan, max_events=args.max_events, cache_dir=args.cache_dir)
    except (FileNotFoundError, ValueError) as error:
        parser.error(f'Could not load audit inputs from {args.cache_dir}. {error}')
    write_report(report, args.output)


if __name__ == '__main__':
    main()
