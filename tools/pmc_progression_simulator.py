"""Replay bounded, read-only My PMC scenarios using the production evaluator."""
from dataclasses import dataclass

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_special_rules import RAID_FAILURE_TYPES
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.pmc_trader_levels import LOYALTY_TRADERS, trader_name
from app.models.pmc_visibility import TOUR_STAGES, lane_for
from app.models.quest_dependencies import get_quest_id
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED


CORE_TRADERS = tuple(name for name in LOYALTY_TRADERS if name not in ('Fence', 'Ref'))
INITIAL_LEVELS = {'Therapist': 1, 'Ragman': 1, 'Fence': 1}


@dataclass(frozen=True)
class Checkpoint:
    name: str
    level: int
    tour_stage: int
    unlock: tuple[str, ...] = ()
    unlocked_core_ll: int | None = None
    boreas: bool = False


DEFAULT_PLAN = (
    Checkpoint('First trader contacts done', 1, 2),
    Checkpoint('Skier contact confirmed', 4, 5, ('Skier', 'Mechanic')),
    Checkpoint('Mechanic contact confirmed', 6, 6, ('Prapor',)),
    Checkpoint('Shoreline access confirmed', 10, 7, ('Peacekeeper',)),
    Checkpoint('Tour complete and LL2 checkpoint', 18, 8, unlocked_core_ll=2),
    Checkpoint('LL3 checkpoint', 32, 8, unlocked_core_ll=3),
    Checkpoint('LL4 checkpoint', 50, 8, unlocked_core_ll=4),
    Checkpoint('Boreas checkpoint explicitly confirmed', 50, 8, boreas=True),
)


@dataclass(frozen=True)
class Policy:
    name: str
    prefer_completing: tuple[str, ...] = ()
    raid_failure: str | None = None
    defer_turn_in: tuple[str, ...] = ()


POLICIES = (
    Policy('skier_chemical', ('597a0f5686f774273b74f676', '596a101f86f7741ddb481582'),
           defer_turn_in=('596a0e1686f7741ddf17dbee',)),  # hold Supply Plans for its Skier branch
    Policy('prapor_chemical', ('597a171586f77405ba6887d3', '596a0e1686f7741ddf17dbee')),
    Policy('therapist_chemical', ('597a160786f77477531d39d2', '596a0e1686f7741ddf17dbee'),
           raid_failure='5d25cf2686f77443e75488d4'),  # Tough Guy
)


def _validate_plan(plan):
    previous_level, previous_stage, previous_ll = 1, 0, 1
    for step in plan:
        if (not step.name or type(step.level) is not int or step.level < previous_level
                or type(step.tour_stage) is not int
                or not previous_stage <= step.tour_stage < len(TOUR_STAGES)
                or not all(name in LOYALTY_TRADERS for name in step.unlock)
                or type(step.boreas) is not bool):
            raise ValueError(f'Invalid or non-monotonic checkpoint: {step}')
        if step.unlocked_core_ll is not None:
            if (type(step.unlocked_core_ll) is not int
                    or not previous_ll <= step.unlocked_core_ll <= 4):
                raise ValueError(f'Invalid or decreasing trader LL: {step}')
            previous_ll = step.unlocked_core_ll
        previous_level, previous_stage = step.level, step.tour_stage


def _start_is_proven(entry):
    return (entry.state == 'potentially_available' and entry.recorded_status == NOT_STARTED
            and not (entry.reasons or entry.missing_quests or entry.uncertainties))


def run_scenario(tasks, supplemental, *, mode, faction, policy, plan=DEFAULT_PLAN,
                 max_events=1400, evaluator=evaluate_quests):
    """Start only clean Available quests. Model turn-ins as explicit scenario events."""
    _validate_plan(plan)
    if type(max_events) is not int or max_events < 1:
        raise ValueError('max_events must be a positive integer')
    by_id = {get_quest_id(row.get('id')): row for row in tasks}
    priorities = {qid: index for index, qid in enumerate(policy.prefer_completing)}

    def ordering(qid):
        return priorities.get(qid, len(priorities)), qid

    order = sorted(by_id, key=ordering)
    statuses, events, findings = {}, [], {}
    levels = dict.fromkeys(LOYALTY_TRADERS, 0) | INITIAL_LEVELS
    level, tour, flags = 1, 0, set()

    def evaluate():
        return evaluator(
            tasks, None, level, faction, supplemental, levels, flags,
            mode=mode, tour_stage=tour, quest_statuses=statuses,
        )

    state = evaluate()
    initial = state
    seen = {qid: {entry.state} for qid, entry in state.items()}
    alternatives = {qid: set(entry.satisfied_alternatives) for qid, entry in state.items()}
    first_available = {qid: 0 for qid, entry in state.items() if _start_is_proven(entry)}
    limit_reached = False

    def record_event(event):
        nonlocal state
        updated = evaluate()
        sequence = len(events) + 1
        transitions = []
        for qid, entry in updated.items():
            previous = state[qid].state
            if entry.state != previous:
                transitions.append([qid, previous, entry.state])
                seen[qid].add(entry.state)
            if _start_is_proven(entry):
                first_available.setdefault(qid, sequence)
            alternatives[qid].update(entry.satisfied_alternatives)
        state = updated
        events.append({'sequence': sequence, **event, 'transitions': transitions})

    def settle():
        nonlocal limit_reached
        while True:
            for qid, entry in state.items():
                if entry.state == 'potentially_available' and not _start_is_proven(entry):
                    findings[qid] = {
                        'id': qid, 'reasons': entry.reasons,
                        'missing': entry.missing_quests, 'uncertainties': entry.uncertainties,
                    }
            # Start all currently acceptable quests before choosing a turn-in.
            # This lets one quest's Active state open another real branch.
            start = next((qid for qid in order if _start_is_proven(state[qid])), None)
            finish = None if start else next(
                (qid for qid in order if statuses.get(qid) == ACTIVE
                 and qid not in policy.defer_turn_in and not state[qid].uncertainties),
                None,
            )
            if start is None and finish is None:
                return
            if len(events) >= max_events:
                limit_reached = True
                return
            if start is not None:
                statuses[start] = ACTIVE
                record_event({'kind': 'start', 'questId': start})
                continue

            task = by_id[finish]
            raid_failure = finish == policy.raid_failure and any(
                entry.get('type') in RAID_FAILURE_TYPES for entry in task.get('failConditions') or ()
            )
            statuses[finish] = FAILED if raid_failure else COMPLETED
            unlocked = []
            if not raid_failure:
                for raw in (task.get('finishRewards') or {}).get('traderUnlock') or ():
                    name = trader_name(raw)
                    if name in levels and levels[name] == 0:
                        levels[name] = 1
                        unlocked.append(name)
            record_event({
                'kind': 'raidFailure' if raid_failure else 'turnIn',
                'questId': finish, 'traderUnlocks': unlocked,
            })

    settle()
    for step in plan:
        if limit_reached or len(events) >= max_events:
            limit_reached = True
            break
        level, tour = step.level, step.tour_stage
        for name in step.unlock:
            levels[name] = max(levels[name], 1)
        if step.unlocked_core_ll is not None:
            for name in CORE_TRADERS:
                if levels[name]:
                    levels[name] = max(levels[name], step.unlocked_core_ll)
        if step.boreas:
            flags.add(BOREAS_C1_HANDOFF)
        record_event({
            'kind': 'checkpoint', 'name': step.name,
            'level': level, 'tourStage': tour, 'traderLevels': dict(levels),
            'storyFlags': sorted(flags),
        })
        settle()
    return {
        'policy': policy.name, 'faction': faction, 'mode': mode,
        'initial': initial, 'final': state, 'seen': seen, 'firstAvailable': first_available,
        'satisfiedAlternatives': alternatives, 'events': events, 'findings': list(findings.values()),
        'limitReached': limit_reached, 'finalStatuses': statuses,
    }


def evaluation_record(entry):
    return {
        'state': entry.state, 'lane': lane_for(entry), 'recordedStatus': entry.recorded_status,
        'blockers': [reason for reason in entry.reasons if reason not in entry.uncertainties],
        'missingQuestIds': entry.missing_quests, 'uncertainties': entry.uncertainties,
    }
