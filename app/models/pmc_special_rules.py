"""Normalize *known* quest prerequisites without guessing player quest status.

All quest refs are identified by id.  An OR group is never flattened to an
AND group.  Unknown schemas return explicit errors for the caller to surface.
"""

from __future__ import annotations

from dataclasses import dataclass
from app.models.quest_dependencies import get_quest_id

from app.models.quest_status import COMPLETE, TRACKED_REQUIREMENT_STATUSES
RAID_FAILURE_TYPES = frozenset({'extract', 'plantItem', 'shoot', 'useItem', 'visit'})


@dataclass(frozen=True)
class Requirement:
    quest_id: str
    statuses: frozenset[str]
    disputed_statuses: frozenset[str] = frozenset()


def normalized_statuses(value: object) -> frozenset[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return frozenset()
    return frozenset(s.strip().lower() for s in value if isinstance(s, str) and s.strip())


def _status_vocabulary(statuses: frozenset[str]) -> frozenset[str]:
    return frozenset('complete' if status in COMPLETE else status for status in statuses)


def _published_statuses(raw: object) -> dict[str, frozenset[str]]:
    """Collect explicit statuses by template ID without replacing supplemental edges."""
    edges: dict[str, frozenset[str]] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            qid = get_quest_id(item.get('task'))
            statuses = _status_vocabulary(normalized_statuses(item.get('status')))
            if qid and statuses:
                edges[qid] = edges.get(qid, statuses) & statuses
    return edges


def read_prerequisite_groups(
    task: dict, enriched: dict,
) -> tuple[tuple[Requirement, ...], tuple[Requirement, ...], tuple[str, ...]]:
    """Return (AND dependencies, OR alternatives, parser warnings).

    The supplemental snapshot selects edges when present. When both sources
    describe the same edge, states accepted by only one remain disputed.
    OR IDs remove corresponding entries from AND.
    """
    base = task.get('taskRequirements', [])
    raw = enriched.get('requires')
    base_statuses = _published_statuses(base) if isinstance(raw, list) else {}
    if raw is None:
        raw = base
    errors = []
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        errors.append('Unrecognized prerequisite list')
        raw = []
    parsed = []
    for item in raw:
        if not isinstance(item, dict):
            errors.append('Unrecognized prerequisite entry')
            continue
        quest_id = get_quest_id(item.get('task'))
        statuses = normalized_statuses(item.get('status'))
        if not quest_id or not statuses:
            errors.append('Prerequisite missing quest id or accepted status')
            continue
        base_states = base_statuses.get(quest_id)
        if base_states is not None:
            supplemental_states = _status_vocabulary(statuses)
            parsed.append(Requirement(quest_id, base_states & supplemental_states,
                                      base_states ^ supplemental_states))
        else:
            parsed.append(Requirement(quest_id, statuses))

    raw_or = enriched.get('requiresAnyOf', [])
    if raw_or is None:
        raw_or = []
    if not isinstance(raw_or, list):
        errors.append('Unrecognized alternate prerequisite group')
        raw_or = []
    or_ids = []
    for candidate in raw_or:
        qid = get_quest_id(candidate)
        if not qid:
            errors.append('Unrecognized alternate prerequisite ID')
        elif qid not in or_ids:
            or_ids.append(qid)

    or_set = set(or_ids)
    and_dependencies = tuple(item for item in parsed if item.quest_id not in or_set)
    by_alternative: dict[str, Requirement] = {}
    for edge in parsed:
        if edge.quest_id not in or_set:
            continue
        previous = by_alternative.get(edge.quest_id)
        if previous is not None:
            edge = Requirement(
                edge.quest_id, _status_vocabulary(previous.statuses) & _status_vocabulary(edge.statuses),
                previous.disputed_statuses | edge.disputed_statuses,
            )
        by_alternative[edge.quest_id] = edge
    # An omitted branch is ambiguous when explicit edges involve other states.
    implicit = (
        frozenset({'complete'})
        if all(edge.statuses and edge.statuses <= COMPLETE and not edge.disputed_statuses
               for edge in by_alternative.values())
        else frozenset()
    )
    alternatives = tuple(by_alternative.get(qid, Requirement(qid, implicit)) for qid in or_ids)
    return and_dependencies, alternatives, tuple(dict.fromkeys(errors))


def read_requirements(
    task: dict, enriched: dict,
) -> tuple[tuple[Requirement, ...], tuple[str, ...], tuple[str, ...]]:
    required, alternatives, warnings = read_prerequisite_groups(task, enriched)
    return required, tuple(edge.quest_id for edge in alternatives), warnings


def _base_failure_requirements(task: dict) -> tuple[tuple[Requirement, ...], tuple[str, ...]]:
    raw = task.get('failConditions')
    if raw is None:
        return (), ()
    if not isinstance(raw, list):
        return (), ('Unrecognized quest failure conditions',)
    triggers, warnings = [], []
    for item in raw:
        kind = item.get('type') if isinstance(item, dict) else None
        if kind == 'taskStatus':
            quest_id = get_quest_id(item.get('task'))
            statuses = normalized_statuses(item.get('status'))
            if quest_id and statuses:
                triggers.append(Requirement(quest_id, statuses))
            if not quest_id or not statuses or statuses - TRACKED_REQUIREMENT_STATUSES:
                warnings.append('Verify a quest failure trigger (status not tracked)')
        elif not isinstance(kind, str) or kind not in RAID_FAILURE_TYPES:
            warnings.append('Unrecognized quest failure condition')
    return tuple(triggers), tuple(dict.fromkeys(warnings))


def read_failure_requirements(
    task: dict, enriched: dict,
) -> tuple[tuple[Requirement, ...], tuple[str, ...]]:
    triggers, warnings = _base_failure_requirements(task)
    raw = enriched.get('failedBy')
    if raw is None:
        return triggers, warnings
    if not isinstance(raw, list):
        return triggers, (*warnings, 'Unrecognized conflicting-quest list')
    parsed, problems = list(triggers), list(warnings)
    for candidate in raw:
        qid = get_quest_id(candidate)
        if not qid:
            problems.append('Unrecognized conflicting quest ID')
        else:
            parsed.append(Requirement(qid, COMPLETE))
    return tuple(parsed), tuple(dict.fromkeys(problems))


def read_failed_by(enriched: dict, task: dict | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return rival completions for the legacy impact and availability views."""
    triggers, warnings = read_failure_requirements(task or {}, enriched)
    rivals = tuple(dict.fromkeys(edge.quest_id for edge in triggers if edge.statuses & COMPLETE))
    if any(edge.statuses - COMPLETE for edge in triggers):
        warnings = tuple(dict.fromkeys((*warnings, 'Verify a quest failure trigger (status not tracked)')))
    return rivals, warnings


def resolve_variant_requirements(
    tasks: list[dict], enriched_by_id: dict[str, dict] | None,
) -> dict[str, dict] | None:
    """Keep per-ID start conditions for mutually exclusive catalog variants."""
    if not enriched_by_id:
        return enriched_by_id
    variants = {}
    for task in tasks:
        if not isinstance(task, dict):
            continue
        qid = get_quest_id(task.get('id'))
        record = enriched_by_id.get(qid)
        if not isinstance(record, dict) or not isinstance(record.get('requiresAnyOf'), list):
            continue
        group = frozenset(get_quest_id(entry) for entry in record['requiresAnyOf'])
        raw = task.get('taskRequirements')
        merged = record.get('requires', raw)
        if (len(group) < 2 or '' in group or not isinstance(raw, list)
                or not isinstance(merged, list)):
            continue
        branch = [
            entry for entry in raw if isinstance(entry, dict)
            and get_quest_id(entry.get('task')) in group and normalized_statuses(entry.get('status'))
        ]
        if branch:
            triggers, _ = _base_failure_requirements(task)
            rivals = tuple(edge.quest_id for edge in triggers if edge.statuses & COMPLETE)
            variants[qid] = (group, branch, merged, rivals)

    changes = {}
    for qid, (group, branch, _, rivals) in variants.items():
        branch_ids = {get_quest_id(entry['task']) for entry in branch}
        for rival_id in rivals:
            if rival_id == qid or rival_id not in variants:
                continue
            rival_group, rival_branch, _, _ = variants[rival_id]
            if group != rival_group or not branch_ids.isdisjoint(
                get_quest_id(entry['task']) for entry in rival_branch
            ):
                continue
            # One recorded failure edge links the two templates. It proves
            # their branches are distinct without implying a reverse failure.
            for variant_id in (qid, rival_id):
                _, own_branch, merged, _ = variants[variant_id]
                replacement = dict(enriched_by_id[variant_id])
                replacement.pop('requiresAnyOf')
                replacement['requires'] = [
                    entry for entry in merged if not isinstance(entry, dict)
                    or get_quest_id(entry.get('task')) not in group
                ] + own_branch
                changes[variant_id] = replacement
    return {**enriched_by_id, **changes} if changes else enriched_by_id
