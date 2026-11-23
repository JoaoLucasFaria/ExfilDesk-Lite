"""Explain downstream quest impacts of completing a given quest.

These are *potential* direct impacts, not automatic in-game unlocks. The
source may omit trader LL, Tour, group-batch and status dependencies.
"""
from __future__ import annotations
from dataclasses import dataclass

from app.models.pmc_special_rules import (
    COMPLETE, read_failed_by, read_prerequisite_groups, resolve_variant_requirements,
)


@dataclass(frozen=True)
class QuestImpact:
    possible_unlocks: tuple[str, ...] = ()
    possible_failures: tuple[str, ...] = ()
    other_effects: tuple[str, ...] = ()


def build_quest_impacts(
    tasks: list[dict],
    enriched_by_id: dict[str, dict] | None = None,
) -> dict[str, QuestImpact]:
    """Build reverse links for all quests by ID (no name matching)."""
    enriched_by_id = resolve_variant_requirements(tasks, enriched_by_id) or {}
    possible_unlocks: dict[str, set[str]] = {}
    possible_failures: dict[str, set[str]] = {}
    other_effects: dict[str, set[str]] = {}
    for task in tasks:
        if not isinstance(task, dict):
            continue
        qid = task.get('id')
        if not isinstance(qid, str) or not qid:
            continue
        enriched = enriched_by_id.get(qid, {})
        required, alternatives, _ = read_prerequisite_groups(task, enriched)
        for edge in (*required, *alternatives):
            dest = possible_unlocks if edge.statuses & COMPLETE else other_effects
            dest.setdefault(edge.quest_id, set()).add(qid)
        rival_ids, _ = read_failed_by(enriched, task)
        for competitor_id in rival_ids:
            possible_failures.setdefault(competitor_id, set()).add(qid)

    ids = possible_unlocks.keys() | possible_failures.keys() | other_effects.keys()
    return {
        qid: QuestImpact(
            tuple(sorted(possible_unlocks.get(qid, ()))),
            tuple(sorted(possible_failures.get(qid, ()))),
            tuple(sorted(other_effects.get(qid, ()))),
        )
        for qid in ids
    }
