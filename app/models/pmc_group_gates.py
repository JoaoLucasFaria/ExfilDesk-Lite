"""Evaluate explicitly supported quest counters against a progress snapshot."""
from __future__ import annotations

import json
import operator
from pathlib import Path

from app.models.pmc_trader_levels import evaluate_trader_gates


try:
    COUNTERS = json.loads(Path(__file__).with_name("pmc_group_counters.json").read_text(encoding="utf-8"))
except FileNotFoundError:
    # A build without curated rules cannot infer completion of these counters.
    COUNTERS = {}
COUNTER_TRADERS = {variable: data["trader"] for variable, data in COUNTERS.items()}
# A list requires every member. An "anyOf" object represents alternatives
# that together can contribute at most one point.
PRODUCER_GROUPS = {
    variable: tuple(
        (frozenset(group["anyOf"]), True) if isinstance(group, dict)
        else (frozenset(group), False)
        for group in data["producerGroups"]
    )
    for variable, data in COUNTERS.items()
    if "producerGroups" in data
}
PRODUCERS = {
    variable: frozenset(data["producers"])
    for variable, data in COUNTERS.items()
    if "producers" in data
}
PRODUCERS.update({
    variable: frozenset().union(*(members for members, _ in groups))
    for variable, groups in PRODUCER_GROUPS.items()
})
CONDITIONS = {
    (variable, condition["comparison"], condition["threshold"])
    for variable, data in COUNTERS.items()
    for condition in data.get("conditions", ())
}
COMPARISONS = {">=": operator.ge, ">": operator.gt, "==": operator.eq,
               "<=": operator.le, "<": operator.lt}


def _producer_count(variable: str, completed_ids: set[str], faction: str | None) -> int:
    eligible = PRODUCERS[variable].intersection(completed_ids)
    restrictions = COUNTERS[variable].get("producerFactions", {})
    if faction is not None and restrictions:
        eligible = eligible.difference(qid for qid, side in restrictions.items() if side != faction)
    if variable not in PRODUCER_GROUPS:
        return len(eligible)
    return sum(
        not members.isdisjoint(eligible) if any_of else members <= eligible
        for members, any_of in PRODUCER_GROUPS[variable]
    )


def count_group_completions(
    completed_ids: set[str], mode: str | None = None, faction: str | None = None,
) -> dict[str, int]:
    """Count allowlisted completions from the current mode's progress history."""
    return {
        variable: _producer_count(variable, completed_ids, faction)
        for variable in PRODUCERS
        if mode is None or mode in COUNTERS[variable]["modes"]
    }


def verified_producer_factions(mode: str | None) -> dict[str, str]:
    """Return the overlay's faction evidence for contributors in this mode."""
    return {
        quest_id: faction
        for rule in COUNTERS.values()
        if rule.get('evidence') == 'overlay_verified' and (mode is None or mode in rule['modes'])
        for quest_id, faction in rule.get('producerFactions', {}).items()
    }


def evaluate_global_variable(requirement: dict, completed_ids: set[str],
                             quest_id: str | None = None, *,
                             counts: dict[str, int] | None = None) -> tuple[str, str]:
    """Evaluate an allowlisted comparison. Other thresholds remain unknown."""
    if not isinstance(requirement, dict):
        return 'unknown', 'Invalid batch requirement'
    variable = requirement.get('variableId')
    comparison = requirement.get('compareMethod')
    threshold = requirement.get('value')
    if not isinstance(variable, str) or not variable:
        return 'unknown', 'Batch requirement has no variable ID'
    if (not isinstance(comparison, str) or comparison not in COMPARISONS
            or type(threshold) not in (int, float)):
        return 'unknown', f'Unrecognized batch requirement: {variable}'
    if not -100000 <= threshold <= 100000:
        return 'unknown', f'Unreasonable batch threshold: {variable}'

    key = (variable, comparison, threshold)
    if key in CONDITIONS and (counts is None or variable in counts):
        rule = COUNTERS[variable]
        done = _producer_count(variable, completed_ids, None) if counts is None else counts[variable]
        label = rule["label"]
        unit = 'task group(s)' if variable in PRODUCER_GROUPS else 'qualifying quest(s)'
        progress = f'{done}/{threshold:g} {unit} completed'
        if COMPARISONS[comparison](done, threshold):
            return 'satisfied', f'{label}: {progress}'
        return 'blocked', f'{label}: {progress}; requires {comparison} {threshold:g}'

    trader = COUNTER_TRADERS.get(variable)
    if trader:
        return ('unknown',
                f'{trader} group unlock requires counter {comparison} {threshold:g}; '
                'contributing quests not verified')
    return 'unknown', f'Unmapped quest progress variable ({variable})'


def evaluate_other_gates(task: dict, completed_ids: set[str], trader_levels: dict | None,
                         dialogue_resolver, *, counts: dict[str, int] | None = None,
                         mode: str | None = None) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Evaluate every extra condition as AND, preserving unknowns.

    A dialogue bypass is valid ONLY for a previously confirmed opening-dialogue
    task with exactly the expected single dialogue requirement.
    """
    raw = task.get('otherRequirements')
    if raw is None or raw == []:
        return (), ()
    if not isinstance(raw, list):
        return (), ('Other requirements have an invalid format',)
    blockers, unknown = [], []
    for item in raw:
        if not isinstance(item, dict):
            unknown.append('Unrecognized other requirement entry')
            continue
        kind = item.get('type')
        if kind == 'globalVariable':
            state, reason = evaluate_global_variable(
                item, completed_ids, task.get('id'), counts=counts
            )
            if state == 'blocked':
                blockers.append(reason)
            elif state == 'unknown':
                unknown.append(reason)
                variable = item.get('variableId')
                rule = COUNTERS.get(variable, {}) if isinstance(variable, str) else {}
                observed_modes = rule.get('observedModes', ())
                observation = {'comparison': item.get('compareMethod'), 'threshold': item.get('value')}
                if (not (mode is None or mode in observed_modes)
                        or type(item.get('value')) not in (int, float)
                        or observation not in rule.get('observedConditions', ())):
                    continue

            rule = COUNTERS[item['variableId']]
            minimum = rule.get('loyaltyLevel')
            if minimum is not None:
                ll_blockers, ll_unknown = evaluate_trader_gates([{
                    'trader': rule['trader'], 'kind': 'loyalty',
                    'compareMethod': '>=', 'value': minimum,
                }], trader_levels)
                blockers.extend(ll_blockers)
                unknown.extend(ll_unknown)
        elif kind == 'dialogue':
            if not dialogue_resolver(task, trader_levels):
                unknown.append('Trader dialogue prerequisite is not verified')
        else:
            unknown.append(f'Unverified requirement type: {kind or "missing"}')
    return tuple(dict.fromkeys(blockers)), tuple(dict.fromkeys(unknown))
