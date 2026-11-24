"""Classify individual item sources using verified progression routes."""

from collections import defaultdict
from dataclasses import dataclass, replace

from app.models.pmc_needed_items import CONSUMABLE_KINDS, ConsumableTotals, ItemNeed, consumable_totals
from app.models.pmc_item_verification import VERIFICATION_LABELS, VerificationDiagnostics
from app.models.pmc_main_goals import tracked_goal_hand_ins
from app.models.pmc_special_rules import read_prerequisite_groups
from app.models.pmc_trader_levels import configured_levels, trader_name
from app.models.quest_status import ACTIVE, COMPLETE, COMPLETED, NOT_STARTED, status_matches


PRIORITIES = (1, 2, 3, 4)


@dataclass(frozen=True)
class PrioritizedNeed:
    need: ItemNeed
    priority: int | None
    reason: str
    distance: int | None = None
    verification: tuple[str, ...] = ()
    base_priority: int | None = None
    tracked_goals: tuple[str, ...] = ()


@dataclass(frozen=True)
class ItemPriority:
    item_id: str
    sources: tuple[PrioritizedNeed, ...]
    priority: int | None
    distance: int | None
    totals: tuple[ConsumableTotals, ...]
    known: ConsumableTotals

    def for_priority(self, priority):
        return self.totals[priority - 1]

    @property
    def fir_required(self):
        return any(source.need.found_in_raid is True for source in self.sources)

    @property
    def verification_reasons(self):
        return frozenset(code for source in self.sources for code in source.verification)

    @property
    def tracked_goals(self):
        return tuple(dict.fromkeys(name for source in self.sources for name in source.tracked_goals))


@dataclass(frozen=True)
class QuestDistance:
    completions: int
    levels: int
    tour_steps: int

    @property
    def distance(self):
        # XP can be gained while completing quests. Both requirements can be
        # outstanding even when each is only one step away.
        return max(self.completions, self.levels, self.tour_steps,
                   sum(bool(value) for value in (self.completions, self.levels, self.tour_steps)))


def _quest_routes(report, *, project_profile_gates):
    """Find finite routes through tracked states and the existing availability evaluation."""
    statuses = report.profile.quest_statuses
    evaluations = report.quest_evaluations
    level = report.profile.level
    tour = report.profile.tour_stage or 0
    project_pmc_levels = project_profile_gates and report.profile.level_recorded
    routes, pending = {}, {}
    for quest_id, entry in evaluations.items():
        if entry.incompatible or report.quest_rivals.get(quest_id):
            continue
        if entry.state in {ACTIVE, COMPLETED, "potentially_available"}:
            routes[quest_id] = (frozenset(), level, tour)
        elif entry.state == "upcoming" and not (entry.uncertainties or entry.non_prerequisite_blockers):
            if entry.pending_pmc_level is not None and not (
                project_pmc_levels and entry.pending_pmc_level <= 79
            ):
                continue
            if entry.pending_tour_stage is not None and not project_profile_gates:
                continue
            required, alternatives, _ = read_prerequisite_groups(
                report._tasks[quest_id], (report._enriched or {}).get(quest_id, {}),
            )
            if required or alternatives or entry.pending_pmc_level or entry.pending_tour_stage:
                pending[quest_id] = required, alternatives, entry.pending_pmc_level or level, entry.pending_tour_stage or tour

    def unresolved(edge):
        current = statuses.get(edge.quest_id, NOT_STARTED)
        if status_matches(current, edge.statuses):
            return frozenset(), level, tour
        if (current not in {NOT_STARTED, ACTIVE} or edge.quest_id not in routes
                or not edge.statuses & COMPLETE):
            return None
        prior, required_level, required_tour = routes[edge.quest_id]
        return prior | {edge.quest_id}, required_level, required_tour

    def sort_key(route):
        ids, requirement, stage = route
        distance = QuestDistance(len(ids), requirement - level, stage - tour)
        return distance.distance, len(ids), requirement, stage, tuple(sorted(ids))

    def still_satisfies(edge, route):
        return edge.quest_id not in route or bool(edge.statuses & COMPLETE)

    # A verified OR outlet can resolve a path even if another branch cycles.
    changed = True
    while changed:
        changed = False
        for quest_id, (required, alternatives, minimum, stage) in pending.items():
            pieces = tuple(unresolved(edge) for edge in required)
            if any(piece is None for piece in pieces):
                continue
            route = frozenset().union(*(piece[0] for piece in pieces))
            floor = max((minimum, *(piece[1] for piece in pieces)))
            tour_floor = max((stage, *(piece[2] for piece in pieces)))
            if quest_id in route or not all(still_satisfies(edge, route) for edge in required):
                continue
            if alternatives:
                options = []
                for edge in alternatives:
                    piece = unresolved(edge)
                    if piece is None or quest_id in piece[0]:
                        continue
                    candidate = route | piece[0]
                    if still_satisfies(edge, candidate) and all(still_satisfies(req, candidate) for req in required):
                        options.append((candidate, max(floor, piece[1]), max(tour_floor, piece[2])))
                if not options:
                    continue
                route, floor, tour_floor = min(options, key=sort_key)
            result = (route, floor, tour_floor)
            if quest_id not in routes or sort_key(result) < sort_key(routes[quest_id]):
                routes[quest_id] = result
                changed = True
    return {quest_id: QuestDistance(len(route), minimum - level, stage - tour)
            for quest_id, (route, minimum, stage) in routes.items()}


def _hideout_routes(report, quest_distances):
    """Count distinct unfinished station upgrades and individually verified near milestones."""
    planner = report.hideout
    if planner is None:
        return {}, {}
    profile = report.profile
    levels = profile.station_levels
    upgrades = {(station_id, upgrade["level"]): upgrade
                for station_id, remaining in planner.remaining_upgrades(levels).items()
                for upgrade in remaining or ()}
    inputs = {"pmc_level": profile.level, "skill_levels": profile.skill_levels,
              "quest_statuses": profile.quest_statuses}
    readiness = {key: planner.evaluate(upgrade, levels, profile.trader_levels, **inputs)
                 for key, upgrade in upgrades.items()}
    routes = {}
    milestone_settings = {}

    def one_milestone(upgrade):
        candidates = [
            (("pmc", profile.level + 1), profile.trader_levels, {**inputs, "pmc_level": profile.level + 1}),
        ]
        for name, value in configured_levels(profile.trader_levels).items():
            if value < 4:
                updated = {key: current for key, current in profile.trader_levels.items() if trader_name(key) != name}
                updated[name] = value + 1
                candidates.append((("trader", name, value + 1), updated, inputs))
        for name, value in profile.skill_levels.items():
            candidates.append((("skill", name, value + 1), profile.trader_levels,
                               {**inputs, "skill_levels": {**profile.skill_levels, name: value + 1}}))
        required, _, _ = read_prerequisite_groups(
            {"taskRequirements": upgrade.get("other", {}).get("task", [])}, {},
        )
        for edge in required:
            distance = quest_distances.get(edge.quest_id)
            if distance is None or distance.distance != 0:
                continue
            current = profile.quest_statuses.get(edge.quest_id, NOT_STARTED)
            for target in (ACTIVE, COMPLETED):
                if (current in {NOT_STARTED, ACTIVE} and not status_matches(current, edge.statuses)
                        and status_matches(target, edge.statuses)):
                    candidates.append((("quest", edge.quest_id, target), profile.trader_levels,
                                       {**inputs, "quest_statuses": {**profile.quest_statuses, edge.quest_id: target}}))
        for milestone, traders, changes in candidates:
            result = planner.evaluate(upgrade, levels, traders, **changes)
            if not (result.verify or result.other_blockers):
                milestone_settings[milestone] = traders, changes
                return milestone
        return None

    def visit(key, trail):
        if key in routes:
            return routes[key]
        if key in trail or key not in readiness:
            return None
        evaluation = readiness[key]
        if evaluation.verify:
            return None
        tier_route = set()
        if evaluation.other_blockers:
            milestone = one_milestone(upgrades[key])
            if milestone is None:
                return None
            tier_route.add(milestone)
        station_id, tier = key
        dependencies = set(evaluation.station_blockers)
        if levels[station_id] < tier - 1:
            dependencies.add((station_id, tier - 1))
        for prereq in dependencies:
            path = visit(prereq, trail | {key})
            if path is None:
                return None
            tier_route.update(path)
            tier_route.add(("station", *prereq))
        milestones = {entry for entry in tier_route if entry[0] != "station"}
        if len(milestones) > 1:
            return None
        if milestones:
            traders, changes = milestone_settings[next(iter(milestones))]
            after = planner.evaluate(upgrades[key], levels, traders, **changes)
            if after.verify or after.other_blockers:
                return None
        routes[key] = frozenset(tier_route)
        return routes[key]

    return {key: len(path) for key in readiness if (path := visit(key, set())) is not None}, readiness


def _from_distance(need, distance, milestone, explanation=None):
    priority = 2 if distance <= 1 else 3 if distance <= 3 else 4
    label = milestone if distance == 1 else f"{milestone}s"
    return PrioritizedNeed(need, priority, explanation or f"{distance} verified {label} before access.", distance)


def _unranked(need, diagnostics):
    codes = diagnostics.for_need(need)
    return PrioritizedNeed(need, None, VERIFICATION_LABELS[codes[0]], verification=codes)


def _classify(need, report, quest_distances, hideout_distances, diagnostics):
    source = need.source
    if need.kind not in CONSUMABLE_KINDS:
        return _unranked(need, diagnostics)
    if need.conditions or need.uncertainty or need.remaining is None or need.found_in_raid is None:
        return _unranked(need, diagnostics)
    if source.source_type == "quest":
        entry = report.quest_evaluations[source.source_id]
        if entry.incompatible:
            return _unranked(need, diagnostics)
        if source.availability == ACTIVE and need.kind == "handover" and need.remaining > 0:
            return PrioritizedNeed(need, 1, "Active quest with a confirmed pending delivery.", 0)
        if source.availability == "potentially_available":
            return PrioritizedNeed(need, 2, "Quest available to accept.", 0)
        if source.availability == "upcoming":
            route = quest_distances.get(source.source_id)
            if route is not None:
                explanation = None
                if route.levels or route.tour_steps:
                    milestones = []
                    if route.levels:
                        milestones.append(f"PMC +{route.levels}")
                    if route.tour_steps:
                        milestones.append(f"Tour +{route.tour_steps}")
                    if route.completions:
                        milestones.append(f"Quest completions {route.completions}")
                    explanation = " · ".join(milestones)
                return _from_distance(need, route.distance, "quest milestone", explanation)
        return _unranked(need, diagnostics)
    if source.availability == "met" and source.upgrade_steps == 1:
        return PrioritizedNeed(need, 1, "Next upgrade with known requirements met.", 0)
    distance = hideout_distances.get((source.source_id, source.upgrade_level))
    return (_unranked(need, diagnostics) if distance is None
            else _from_distance(need, distance, "Hideout prerequisite"))


def _goal_priority(entry, demands):
    if not demands:
        return entry
    need = entry.need
    key = (need.source.source_id, need.objective_id, need.item_id)
    if (need.source.source_type != "quest" or need.kind != "handover"
            or set(need.conditions) - {"quest_unlock_unverified"} or need.uncertainty or need.choices):
        return entry
    matched = [(name, item) for name, item in demands.get(key, ())
               if item.required == need.required and item.found_in_raid is need.found_in_raid]
    if not matched:
        return entry
    delivered = matched[0][1].recorded_delivered
    remaining = need.remaining if delivered is None else need.required - delivered
    if remaining is None:
        return entry
    if remaining == 0:
        return None
    if remaining != need.remaining:
        entry = replace(entry, need=replace(need, remaining=remaining))
    if entry.priority in (1, 2):
        return entry
    goals = tuple(dict.fromkeys(name for name, _ in matched))
    return replace(entry, priority=2, base_priority=entry.priority, tracked_goals=goals,
                   reason="P2 — Tracked Goal: " + ", ".join(goals))


def prioritize_item_needs(report, *, project_profile_gates=True, goal_selection=None):
    """Return per-source priorities, then aggregate verified consumables per item."""
    quest_distances = _quest_routes(report, project_profile_gates=project_profile_gates)
    hideout_distances, readiness = _hideout_routes(report, quest_distances)
    diagnostics = VerificationDiagnostics(report, readiness)
    empty = consumable_totals(())
    goal_demands = defaultdict(list)
    for name, item in tracked_goal_hand_ins(report, goal_selection):
        goal_demands[item.quest_id, item.objective_id, item.item_id].append((name, item))
    result = {}
    for item_id, needs in report.by_item.items():
        sources = tuple(source for need in needs if (source := _goal_priority(
            _classify(need, report, quest_distances, hideout_distances, diagnostics), goal_demands,
        )) is not None)
        if not sources:
            continue
        buckets = defaultdict(list)
        for source in sources:
            if source.priority is not None:
                buckets[source.priority].append(source.need)
        priority = min(buckets, default=None)
        result[item_id] = ItemPriority(
            item_id, sources, priority,
            min((source.distance for source in sources if source.priority == priority
                 and source.distance is not None), default=None),
            tuple(consumable_totals(buckets[p]) if p in buckets else empty for p in PRIORITIES),
            consumable_totals(need for bucket in buckets.values() for need in bucket) if priority else empty,
        )
    return result
