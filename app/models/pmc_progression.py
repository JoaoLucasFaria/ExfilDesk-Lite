"""Estimated quest unlock paths using known prerequisite relationships.

This module does not infer missing requirements or write player progress.
Incomplete, alternate, active, failed and unknown status dependencies are
not treated as confirmed completed-gated prerequisites.
"""

from __future__ import annotations

from app.models.quest_dependencies import get_task_requirements

COMPLETION_STATUSES = frozenset({"complete", "completed", "success"})


def confirmed_completion_requirements(task: dict) -> tuple[str, ...]:
    """Return prerequisite IDs which explicitly require completion.

    For mixed/unknown statuses, availability cannot be inferred safely and
    those edges are intentionally excluded from estimated chain depth.
    """
    items = []
    seen = set()
    for prerequisite_id, statuses in get_task_requirements(task):
        accepted = {status.strip().lower() for status in statuses if isinstance(status, str)}
        if not accepted or not accepted.issubset(COMPLETION_STATUSES):
            continue
        if prerequisite_id not in seen:
            items.append(prerequisite_id)
            seen.add(prerequisite_id)
    return tuple(items)


def estimated_unlock_depth(
    quest_id: str,
    tasks_by_id: dict[str, dict],
    completed_ids: set[str],
) -> int:
    """Longest chain of known, unfinished completion prerequisites.

    Zero means no *known* unfinished completion prerequisite. It does NOT
    mean that a quest is available, because data may be incomplete and other
    unlock gates (level, loyalty, active/failed statuses) may exist.
    """
    memo = {}
    visiting = set()

    def visit(current_id: str) -> int:
        if current_id in completed_ids:
            return 0
        if current_id in memo:
            return memo[current_id]
        if current_id in visiting:
            # Avoid infinite recursion in cyclic or malformed source data.
            # This is only an estimate; cycles remain for review elsewhere.
            return 0
        task = tasks_by_id.get(current_id)
        if not isinstance(task, dict):
            return 0
        visiting.add(current_id)
        depth = 0
        for required_id in confirmed_completion_requirements(task):
            if required_id not in completed_ids:
                depth = max(depth, 1 + visit(required_id))
        visiting.discard(current_id)
        memo[current_id] = depth
        return depth

    return visit(quest_id)


def immediate_prerequisites(task: dict) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Return all direct requirements and their accepted status labels."""
    return tuple(
        (quest_id, tuple(statuses))
        for quest_id, statuses in get_task_requirements(task)
    )
