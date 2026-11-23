"""Estimated unlock sequence for AND, OR and non-completion requirements.

This is an ordering heuristic, not a guarantee of in-game availability.
"""

from __future__ import annotations

from app.models.pmc_special_rules import COMPLETE, read_prerequisite_groups, read_requirements


def confirmed_completion_requirements(task: dict, enriched: dict | None = None) -> tuple[str, ...]:
    and_reqs, _, _ = read_requirements(task, enriched or {})
    return tuple(dict.fromkeys(
        req.quest_id for req in and_reqs if req.statuses and req.statuses <= COMPLETE
    ))


def estimated_unlock_depth(
    quest_id: str,
    tasks_by_id: dict[str, dict],
    completed_ids: set[str],
    enriched_by_id: dict[str, dict] | None = None,
) -> int:
    """Long path across AND gates, shortest known path across OR gates.

    Unknown status gates are not modeled. Cycles/unknown IDs are bounded.
    """
    memo = {}
    visiting = set()
    enriched_by_id = enriched_by_id or {}

    def visit(qid):
        if qid in completed_ids:
            return 0
        if qid in memo:
            return memo[qid]
        if qid in visiting:
            return 0
        task = tasks_by_id.get(qid)
        if not isinstance(task, dict):
            return 0
        visiting.add(qid)
        and_reqs, alternatives, _ = read_prerequisite_groups(task, enriched_by_id.get(qid, {}))
        depth = 0
        for req in and_reqs:
            if req.statuses and req.statuses <= COMPLETE and req.quest_id not in completed_ids:
                depth = max(depth, 1 + visit(req.quest_id))
        if alternatives and all(edge.statuses and edge.statuses <= COMPLETE for edge in alternatives):
            paths = [edge.quest_id for edge in alternatives if edge.quest_id in tasks_by_id]
            if paths and not any(rid in completed_ids for rid in paths):
                depth = max(depth, min(1 + visit(rid) for rid in paths))
        visiting.remove(qid)
        memo[qid] = depth
        return depth

    return visit(quest_id)


def immediate_prerequisites(
    task: dict, enriched: dict | None = None
) -> tuple[tuple[str, tuple[str, ...]], ...]:
    and_reqs, _, _ = read_requirements(task, enriched or {})
    return tuple((item.quest_id, tuple(sorted(item.statuses))) for item in and_reqs)


def alternative_prerequisites(task: dict, enriched: dict | None = None) -> tuple[str, ...]:
    _, alternatives, _ = read_requirements(task, enriched or {})
    return alternatives
