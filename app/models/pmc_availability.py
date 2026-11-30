"""Evaluate My PMC requirements against a single mode's recorded progress."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from app.models.game_modes import is_seasonal
from app.models.quest import name_of
from app.models.seasonal_questline import seasonal_quest_id, seasonal_questline
from app.models.quest_dependencies import get_quest_id
from app.models.pmc_special_rules import (
    Requirement, read_failed_by, read_failure_requirements, read_prerequisite_groups,
    resolve_variant_requirements,
)
from app.models.quest_status import (
    ACTIVE, COMPLETE, COMPLETED, FAILED, NOT_STARTED, STATUS_LABELS,
    TRACKED_REQUIREMENT_STATUSES, status_matches,
)
from app.models.pmc_trader_levels import evaluate_trader_gates, evaluate_issuer_access, trader_name
from app.models.pmc_story_gates import TOUR_GATES_BY_QUEST, story_blockers, resolved_initial_dialogue, evaluate_tour_gate
from app.models.pmc_requirement_catalog import collect_trader_requirements, UNRESOLVED_START_REQUIREMENTS
from app.models.pmc_group_gates import (
    count_group_completions, evaluate_other_gates, verified_producer_factions,
)
from app.models.pmc_opening_dialogues import (
    is_opening_trader_dialogue,
)


@dataclass(frozen=True)
class QuestEvaluation:
    quest_id: str
    name: str
    state: str
    reasons: tuple[str, ...] = ()
    missing_quests: tuple[str, ...] = ()
    alternative_quests: tuple[str, ...] = ()
    conflicting_quests: tuple[str, ...] = ()
    satisfied_alternatives: tuple[str, ...] = ()
    uncertainties: tuple[str, ...] = ()
    recorded_status: str = NOT_STARTED
    non_prerequisite_blockers: tuple[str, ...] = ()
    incompatible: bool = False
    pending_pmc_level: int | None = None
    pending_tour_stage: int | None = None
    predicted_state: str = 'potentially_available'
    has_known_blockers: bool = False


def _status_blocker(edge: Requirement, recorded: str) -> str:
    accepted = {COMPLETED if status in COMPLETE else status for status in edge.statuses}
    options = ' or '.join(STATUS_LABELS[status] for status in sorted(accepted))
    return f'Prerequisite {edge.quest_id} requires {options}. Recorded: {STATUS_LABELS[recorded]}'


def _has_tracked_requirement(edge: Requirement) -> bool:
    return bool(edge.statuses) and edge.statuses <= TRACKED_REQUIREMENT_STATUSES


def _disputed_requirement(edge: Requirement, recorded: str) -> bool:
    return bool(edge.disputed_statuses) and (
        not edge.statuses or status_matches(recorded, edge.disputed_statuses)
    )


def _disputed_status_message(edge: Requirement) -> str:
    return f'Verify prerequisite {edge.quest_id}: sources disagree on accepted quest status'


def evaluate_quests(
    tasks: list[dict],
    completed_ids: set[str] | None,
    level: int,
    faction: str,
    enriched_by_id: dict[str, dict] | None = None,
    trader_levels: dict[str, int] | None = None,
    story_flags: set[str] | None = None,
    *,
    mode: str | None = None,
    tour_stage: int | None = None,
    quest_statuses: Mapping[str, str] | None = None,
) -> dict[str, QuestEvaluation]:
    """Use one mode's status snapshot, or legacy completion-only information."""
    if type(level) is not int or level < 1:
        raise ValueError('PMC level must be a positive integer.')
    if not isinstance(faction, str) or faction.strip().upper() not in {'USEC', 'BEAR'}:
        raise ValueError('Faction must be USEC or BEAR.')
    faction = faction.strip().upper()
    known = {get_quest_id(t.get('id')) for t in tasks if isinstance(t, dict)} - {''}
    if quest_statuses is None:
        statuses = dict.fromkeys(completed_ids or (), COMPLETED)
    else:
        statuses = quest_statuses
        if any(not isinstance(status, str) or status not in STATUS_LABELS for status in statuses.values()):
            raise ValueError('Invalid recorded quest status.')
    completed = {qid for qid, status in statuses.items() if status == COMPLETED}
    seasonal = is_seasonal(mode)
    enriched_by_id = None if seasonal else resolve_variant_requirements(tasks, enriched_by_id)
    if seasonal:
        trader_levels = dict(trader_levels or {})
        # Published unlock rewards establish access without assuming a higher LL.
        for task in tasks:
            if not isinstance(task, dict):
                continue
            status = statuses.get(get_quest_id(task.get('id')))
            reward_fields = ('startRewards', 'finishRewards') if status == COMPLETED else (
                ('startRewards',) if status == ACTIVE else ()
            )
            for field in reward_fields:
                rewards = task.get(field)
                unlocks = rewards.get('traderUnlock') if isinstance(rewards, dict) else None
                if isinstance(unlocks, list):
                    for trader in unlocks:
                        name = trader_name(trader)
                        if name:
                            trader_levels.setdefault(name, 1)
    # Counter membership comes from the rule catalog. A refreshed quest cache
    # can omit a quest whose same-mode completion is still valid.
    group_counts = count_group_completions(completed, mode, faction)
    overlay_factions = verified_producer_factions(mode)
    results = {}

    for task in tasks:
        if not isinstance(task, dict):
            continue
        qid = get_quest_id(task.get('id'))
        if not qid:
            continue
        name = name_of(task.get('name'))
        enriched = (enriched_by_id or {}).get(qid)
        unknown = []
        blockers = []
        missing = []
        alternatives = ()
        conflicts = ()
        if enriched_by_id is not None and not isinstance(enriched, dict):
            unknown.append('Quest not found in supplemental source')
        if not isinstance(enriched, dict):
            enriched = {}

        recorded_status = statuses.get(qid, NOT_STARTED)
        required_faction = task.get('factionName')
        if isinstance(required_faction, dict):
            required_faction = required_faction.get('name')
        if seasonal and required_faction is None:
            unknown.append('Faction requirement not published')
        if required_faction is None:
            required_faction = 'Any'
        if not isinstance(required_faction, str):
            unknown.append('Unknown faction requirement')
        else:
            required_faction = required_faction.strip().upper()
            if required_faction in {'USEC', 'BEAR'} and required_faction != faction:
                state = recorded_status if recorded_status != NOT_STARTED else 'faction_locked'
                results[qid] = QuestEvaluation(
                    qid, name, state, (f'Requires {required_faction}',), recorded_status=recorded_status,
                    incompatible=True, predicted_state='faction_locked', has_known_blockers=True,
                )
                continue
            if required_faction not in {'USEC', 'BEAR', 'ANY', 'ANY LOCATION', 'ALL', ''}:
                unknown.append(f'Unrecognized faction: {required_faction}')
            overlay_faction = overlay_factions.get(qid)
            if overlay_faction and overlay_faction != faction and required_faction != overlay_faction:
                unknown.append(f'Verify quest faction: overlay requires {overlay_faction}')

        minimum = task.get('minPlayerLevel')
        extra_level = enriched.get('minPlayerLevel')
        if type(extra_level) in (int, float) and extra_level > 0:
            minimum = max(minimum, extra_level) if type(minimum) in (int, float) else extra_level
        if seasonal and minimum is None:
            unknown.append('Minimum PMC level not published')
        if minimum is None:
            minimum = 1
        if type(minimum) not in (int, float):
            unknown.append('Unknown PMC level requirement')
        elif minimum > level:
            blockers.append(f'Requires level {int(minimum)}; current level {level}')

        pending_pmc_level = minimum if type(minimum) is int and minimum > level else None
        level_blockers = tuple(blockers) if pending_pmc_level is None else ()
        if seasonal and not isinstance(task.get('taskRequirements'), list):
            unknown.append('Quest prerequisites not published')
        and_requirements, alternative_edges, parse_errors = read_prerequisite_groups(task, enriched)
        alternatives = tuple(edge.quest_id for edge in alternative_edges)
        unknown.extend(parse_errors)
        for req in and_requirements:
            rid = req.quest_id
            if rid not in known:
                unknown.append(f'Unknown prerequisite quest: {rid}')
                continue
            recorded = statuses.get(rid, NOT_STARTED)
            if status_matches(recorded, req.statuses):
                continue
            if _disputed_requirement(req, recorded):
                unknown.append(_disputed_status_message(req))
                continue
            if quest_statuses is None:
                if rid in completed:
                    unknown.append(f'Prerequisite {rid} needs {", ".join(sorted(req.statuses))}, not completed')
                elif req.statuses <= COMPLETE:
                    missing.append(rid)
                else:
                    unknown.append(f'Prerequisite {rid} needs status {", ".join(sorted(req.statuses))} (not tracked)')
            elif req.statuses <= COMPLETE:
                missing.append(rid)
            elif _has_tracked_requirement(req):
                blockers.append(_status_blocker(req, recorded))
            else:
                unknown.append(f'Verify prerequisite {rid} status: {", ".join(sorted(req.statuses))}')

        satisfied_alternatives = tuple(
            edge.quest_id for edge in alternative_edges
            if edge.quest_id in known and status_matches(
                statuses.get(edge.quest_id, NOT_STARTED), edge.statuses
            )
        )
        if alternative_edges and not satisfied_alternatives:
            disputed = tuple(edge for edge in alternative_edges if edge.quest_id in known
                              and _disputed_requirement(edge, statuses.get(edge.quest_id, NOT_STARTED)))
            unknown.extend(_disputed_status_message(edge) for edge in disputed)
            pending_edges = tuple(edge for edge in alternative_edges if edge not in disputed)
            if quest_statuses is None:
                if any(edge.quest_id in known and edge.statuses and edge.statuses <= COMPLETE
                       for edge in pending_edges):
                    blockers.append('Complete one of the alternative prerequisite quests')
                if any(not edge.statuses or edge.statuses - COMPLETE for edge in pending_edges):
                    unknown.append('Verify alternate prerequisite status in game')
            else:
                pending = [
                    _status_blocker(edge, statuses.get(edge.quest_id, NOT_STARTED))
                    for edge in pending_edges
                    if edge.quest_id in known and _has_tracked_requirement(edge)
                ]
                if pending:
                    blockers.append('One alternative must be met: ' + ' / '.join(pending))
                if any(not _has_tracked_requirement(edge) for edge in pending_edges):
                    unknown.append('Verify alternate prerequisite status in game')
            if any(edge.quest_id not in known for edge in alternative_edges):
                unknown.append('An alternate prerequisite is missing from this mode')

        prerequisite_blockers = len(blockers)
        if quest_statuses is None:
            conflicts, conflict_errors = read_failed_by(enriched, task)
            conflict_matches = {rid: COMPLETED for rid in conflicts if rid in completed}
        else:
            triggers, conflict_errors = read_failure_requirements(task, enriched)
            conflicts = tuple(dict.fromkeys(edge.quest_id for edge in triggers if edge.statuses & COMPLETE))
            conflict_matches = {
                edge.quest_id: statuses[edge.quest_id]
                for edge in triggers
                if status_matches(statuses.get(edge.quest_id, NOT_STARTED), edge.statuses)
            }
        unknown.extend(conflict_errors)
        for rid, status in conflict_matches.items():
            unknown.append(f'{STATUS_LABELS[status]} {rid} may fail this quest (exclusive branch)')

        if enriched.get('onlyAfterFailure'):
            failure_edges = [
                edge for edge in (*and_requirements, *alternative_edges)
                if FAILED in edge.statuses and edge.quest_id in known
            ]
            if quest_statuses is None:
                unknown.append('Requires a failed prerequisite; failure is not tracked')
            elif not failure_edges:
                unknown.append('Verify which prerequisite quest must be Failed')
            elif not any(statuses.get(edge.quest_id) == FAILED for edge in failure_edges):
                if not any(edge.statuses == {FAILED} for edge in and_requirements):
                    blockers.append('One prerequisite must be recorded as Failed')

        # Story milestones are not part of the public side-quest prerequisite
        # schema. Apply only independently verified quest-ID relationships.
        if not seasonal:
            blockers.extend(story_blockers(qid, story_flags))
        tour_blockers, tour_unknown = ((), ()) if seasonal else evaluate_tour_gate(qid, tour_stage)
        pending_tour_stage = TOUR_GATES_BY_QUEST[qid][0] if tour_blockers else None
        blockers.extend(tour_blockers)
        unknown.extend(tour_unknown)

        # Issuing trader must be accessible even when the task omits any
        # explicit LL gate; this was a source of false Available results.
        issuer = task.get('trader')
        issuer_name = trader_name(issuer)
        access_levels = trader_levels
        if seasonal and issuer_name in {'Prapor', 'Therapist', 'Fence', 'Skier',
                                        'Peacekeeper', 'Mechanic', 'Ragman'}:
            # For these issuers, unknown LL alone isn't a published Seasonal gate.
            # Still honor LL0 and evaluate any explicit loyalty/reputation gate.
            if issuer_name not in trader_levels:
                access_levels = None
        access_blockers, access_unknown = evaluate_issuer_access(issuer, access_levels)
        if seasonal and not issuer:
            unknown.append('Issuing trader not published')
        blockers.extend(access_blockers)
        unknown.extend(access_unknown)

        # The public sources represent LL in multiple fields. Evaluate all
        # gates together, including supplemental `loyalty` and curated fixes.
        trader_requirements, requirement_warnings = collect_trader_requirements(
            task, enriched, include_curated=not seasonal
        )
        unknown.extend(requirement_warnings)
        if not seasonal and qid in UNRESOLVED_START_REQUIREMENTS:
            unknown.append(UNRESOLVED_START_REQUIREMENTS[qid])
        trader_blockers, trader_unknown = evaluate_trader_gates(
            trader_requirements, trader_levels
        )
        blockers.extend(trader_blockers)
        unknown.extend(trader_unknown)

        # Reuse the current catalog and profile counter snapshot for every quest.

        extra_blockers, extra_unknown = evaluate_other_gates(
            task, completed, trader_levels,
            (lambda *_: False) if seasonal else resolved_initial_dialogue, counts=group_counts, mode=mode
        )
        blockers.extend(extra_blockers)
        unknown.extend(extra_unknown)

        # Opening trader dialogue exceptions.
        # Other requirements remain unchanged.
        if not seasonal and is_opening_trader_dialogue(task):
            unknown = [
                warning
                for warning in unknown
                if warning
                != 'Trader dialogue prerequisite is not verified'
            ]

        for field, description in (
            ('availableDelaySecondsMin', 'Unlock delay'),
            ('availableDelaySecondsMax', 'Unlock delay'),
            ('requiredPrestige', 'Prestige requirement'),
        ):
            if task.get(field) not in (None, 0, False, '0'):
                unknown.append(description)
        if task.get('lightkeeperRequired'):
            unknown.append('Lightkeeper requirement')

        # A completed rival branch may make the quest impossible, not merely
        # upcoming, so don't let a level gate hide that explicit uncertainty.
        if conflict_matches:
            predicted_state = 'needs_review'
        elif blockers or missing:
            predicted_state = 'upcoming'
        elif unknown:
            predicted_state = 'needs_review'
        else:
            predicted_state = 'potentially_available'
        state = predicted_state if recorded_status == NOT_STARTED else recorded_status

        results[qid] = QuestEvaluation(
            quest_id=qid,
            name=name,
            state=state,
            reasons=tuple(dict.fromkeys(blockers + unknown)),
            missing_quests=tuple(dict.fromkeys(missing)),
            alternative_quests=alternatives,
            conflicting_quests=conflicts,
            satisfied_alternatives=satisfied_alternatives,
            uncertainties=tuple(dict.fromkeys(unknown)),
            recorded_status=recorded_status,
            non_prerequisite_blockers=tuple(dict.fromkeys(
                (*level_blockers, *(reason for reason in blockers[prerequisite_blockers:]
                                    if reason not in tour_blockers))
            )),
            incompatible=bool(conflict_matches),
            pending_pmc_level=pending_pmc_level,
            pending_tour_stage=pending_tour_stage,
            predicted_state=predicted_state,
            has_known_blockers=bool(blockers or missing or conflict_matches),
        )
    return results



def evaluate_seasonal_questline(mode, done, choices, level, statuses):
    """Evaluate the local chain using its verified story keys and laptop choice."""
    catalog = seasonal_questline(mode)
    if not catalog:
        return {}
    routes = dict(catalog.route_options)
    choice = choices.get(catalog.route_key)
    if choice not in routes:
        choice = None
    results = {}
    for quest in catalog.quests.values():
        qid = seasonal_quest_id(mode, quest.key)
        status = statuses.get(qid, NOT_STARTED)
        blockers = catalog.pending_requirements(quest, done, choices, level)
        unknown = []
        wrong_route = bool(quest.route and choice and quest.route != choice)
        if wrong_route:
            blockers.append(f"{catalog.route_prompt}: {routes[choice]}")
        elif quest.route and not choice:
            unknown.append(f"{catalog.route_prompt} is unrecorded")
        if not quest.objectives or quest.uncertain_start:
            unknown.append(quest.note or "Start requirements are not fully verified")
        prediction = "upcoming" if blockers else "needs_review" if unknown else "potentially_available"
        results[qid] = QuestEvaluation(
            qid, quest.title, prediction if status == NOT_STARTED else status,
            reasons=tuple(blockers + unknown), uncertainties=tuple(unknown),
            recorded_status=status, non_prerequisite_blockers=tuple(blockers),
            alternative_quests=tuple(seasonal_quest_id(mode, key) for key in quest.after_any),
            incompatible=wrong_route, predicted_state=prediction, has_known_blockers=bool(blockers),
        )
    return results
