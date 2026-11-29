"""Read-only evaluation of the canonical My PMC goals for one mode."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import Enum
from functools import cache, cached_property
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING

from app.models.game_modes import is_seasonal, valid_profile_mode
from app.models.pmc_availability import evaluate_quests
from app.models.pmc_special_rules import (
    Requirement, read_failure_requirements, read_prerequisite_groups,
    resolve_variant_requirements,
)
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.pmc_trader_levels import evaluate_trader_gates, trader_name
from app.models.pmc_visibility import TOUR_STAGES
from app.models.quest import name_of
from app.models.quest_dependencies import get_quest_id
from app.models.quest_status import ACTIVE, COMPLETE, COMPLETED, FAILED, NOT_STARTED, status_matches
from app.services.item_recipe_catalog import _valid_id

if TYPE_CHECKING:
    from app.models.pmc_item_inventory import ItemInventory
    from app.models.pmc_needed_items import NeededItemsProfile


MAIN_GOAL_IDS = ("kappa_container", "bigger_pockets", "escape_tarkov")
GOAL_NAMES = dict(zip(MAIN_GOAL_IDS, ("Kappa Container", "Bigger Pockets", "Escape Tarkov")))
COLLECTOR = "5c51aac186f77432ea65c552"
KAPPA_ITEM = "5c093ca986f7740a1867ab12"
OLD_PATTERNS = "666314a50aa5c7436c00908a"
SEASONAL_TASKS_URL = "https://json.tarkov.dev/pvp-season/tasks"
KORD_BREACH = "pvp-season-69e232a764dfe95549003f0f"
SEASONAL_PERKS_URL = "https://json.tarkov.dev/pvp-season/season_en"
SEASONAL_TOUR_SOURCE = "https://escapefromtarkov.party/en/guides/tour-quest-walkthrough/"
ENDING_IDS = ("survivor", "savior", "debtor", "fallen")


class GoalState(str, Enum):
    COMPLETED = "completed"
    IN_PROGRESS = "in_progress"
    AVAILABLE = "available"  # An actionable step, never an overall goal state.
    BLOCKED = "blocked"
    VERIFY = "verify"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"
    LOADING = "loading"
    LOAD_ERROR = "load_error"


@dataclass(frozen=True)
class CampaignObservations:
    """Player observations from the current campaign run, separate from a target."""

    completed_chapters: frozenset[str] = frozenset()
    target_ending: str | None = None
    achieved_ending: str | None = None
    armored_case: str | None = None  # kept / gave_to_prapor
    kerman_offer: str | None = None  # accepted / refused
    tour_checklist_started: bool = False


@dataclass(frozen=True)
class MainGoalsObservations:
    mode: str
    expanded_pockets: bool | None = None
    fence_reputation: float | None = None
    campaign: CampaignObservations = field(default_factory=CampaignObservations)


@dataclass(frozen=True)
class MainGoalsSelection:
    tracked: frozenset[str]
    observations: MainGoalsObservations


@dataclass(frozen=True)
class Evidence:
    confidence: str
    sources: tuple[str, ...]
    audited_on: str | None = None


@dataclass(frozen=True)
class GoalCheck:
    id: str
    name: str
    state: GoalState
    detail: str
    evidence: Evidence
    observed: bool | int | float | str | None = None
    quest_id: str | None = None
    accepted_quest_statuses: tuple[str, ...] = ()
    matches_published_condition: bool | None = None


@dataclass(frozen=True)
class GoalStage:
    id: str
    name: str
    state: GoalState
    evidence: Evidence
    reasons: tuple[str, ...] = ()
    quest_id: str | None = None
    chapter_id: str | None = None
    chapter_template_id: str | None = None
    recorded_status: str | None = None
    catalog_present: bool = False
    all_of: tuple[Requirement, ...] = ()
    any_of: tuple[Requirement, ...] = ()
    failure_triggers: tuple[Requirement, ...] = ()
    requires_chapters: tuple[str, ...] = ()
    uncertainties: tuple[str, ...] = ()


@dataclass(frozen=True)
class EndingRoute:
    id: str
    name: str
    state: GoalState
    detail: str
    evidence: Evidence
    selected: bool
    exclusive_group: str = "campaign_ending"


@dataclass(frozen=True)
class GoalAction:
    id: str
    text: str
    state: GoalState
    quest_id: str | None = None
    chapter_id: str | None = None
    can_open_quest: bool = False


@dataclass(frozen=True)
class HandIn:
    quest_id: str
    objective_id: str | None
    item_id: str
    description: str
    required: int
    found_in_raid: bool
    recorded_delivered: int | None
    recorded_owned: int | None
    recorded_fir: int | None
    evidence: Evidence


@dataclass(frozen=True)
class GoalSubtotal:
    id: str
    met: int
    total: int | None


@dataclass(frozen=True)
class GoalEvaluation:
    id: str
    name: str
    description: str
    mode: str
    state: GoalState
    evidence: Evidence
    stages: tuple[GoalStage, ...]
    actions: tuple[GoalAction, ...]
    subtotals: tuple[GoalSubtotal, ...]
    completion: GoalCheck
    # Unlock checks are AND within a goal. Each check may admit alternative states.
    unlock_checks: tuple[GoalCheck, ...] = ()
    hand_ins: tuple[HandIn, ...] = ()
    ending_routes: tuple[EndingRoute, ...] = ()
    campaign_observations: CampaignObservations | None = None
    percentage: int | None = None
    progress_limit: str = ""
    status_only: bool = False


_CATALOG_PATH = Path(__file__).with_name("pmc_main_goals_catalog.json")


_INSTALLED_CATALOG = None
_CATALOG_SHA256 = "eb96c4cf403a205129d560203c867b713dbb9a5d0bdf4b443d4ea4fd1b957308"


def main_goals_catalog_bytes(path):
    with path.open("rb") as source:
        raw = source.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Main Goals catalog exceeds the supported size.")
    raw = raw.replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != _CATALOG_SHA256:
        raise ValueError("This Main Goals catalog revision is unsupported.")
    return raw


def configure_main_goals_catalog(profile):
    global _INSTALLED_CATALOG
    _INSTALLED_CATALOG = profile / _CATALOG_PATH.name
    _load_catalog.cache_clear()


def main_goals_catalog_available():
    try:
        _load_catalog()
    except (OSError, ValueError):
        return False
    return True


@cache
def _load_catalog():
    if _CATALOG_PATH.is_file():
        return json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    if _INSTALLED_CATALOG is None:
        raise FileNotFoundError(_CATALOG_PATH)
    return json.loads(main_goals_catalog_bytes(_INSTALLED_CATALOG))


def main_goal_names() -> dict[str, str]:
    return {goal_id: _load_catalog()[goal_id]["name"] for goal_id in MAIN_GOAL_IDS}


def campaign_ending_names() -> dict[str, str]:
    return {ending["id"]: ending["name"] for ending in _load_catalog()["escape_tarkov"]["endings"]}


def main_goal_hand_in_quests(mode=None) -> frozenset[str]:
    if is_seasonal(mode):
        return frozenset((COLLECTOR, OLD_PATTERNS))
    catalog = _load_catalog()
    return frozenset((catalog["kappa_container"]["quest_id"], catalog["bigger_pockets"]["turn_in"]["quest_id"]))


def _evidence(confidence, *keys):
    catalog = _load_catalog()
    return Evidence(confidence, tuple(catalog["sources"][key] for key in keys),
                    catalog["audited_on"] if "audit" in keys else None)


def _validate_observations(observations, catalog):
    if observations.expanded_pockets is not None and type(observations.expanded_pockets) is not bool:
        raise ValueError("The expanded pockets observation must be True, False or None.")
    reputation = observations.fence_reputation
    if reputation is not None and (type(reputation) not in (int, float) or not isfinite(reputation)):
        raise ValueError("Fence reputation must be a finite number.")
    campaign = observations.campaign
    endings = {ending["id"] for ending in catalog["endings"]}
    chapters = {chapter["id"] for chapter in catalog["chapters"]}
    if ({campaign.target_ending, campaign.achieved_ending} - endings - {None}
            or campaign.completed_chapters - chapters
            or campaign.armored_case not in (None, "kept", "gave_to_prapor")
            or campaign.kerman_offer not in (None, "accepted", "refused")):
        raise ValueError("Unknown campaign chapter, ending or decision.")


class MainGoalsEvaluator:
    """Reuse this mode's catalog across evaluations of successive profile snapshots."""

    def __init__(self, mode: str, tasks: Sequence[dict] = (), *, enriched_by_id: dict | None = None):
        if not valid_profile_mode(mode):
            raise ValueError("Invalid Main Goals mode.")
        self.mode = mode
        self._tasks = list(tasks)
        self._by_id = {get_quest_id(task.get("id")): task for task in self._tasks if isinstance(task, dict)}
        self._enriched = resolve_variant_requirements(self._tasks, None if is_seasonal(mode) else enriched_by_id)

    def evaluate(
        self, profile: NeededItemsProfile, *,
        observations: MainGoalsObservations | None = None,
        inventory: Mapping[str, ItemInventory] | None = None,
        goals: Collection[str] | None = None,
    ) -> tuple[GoalEvaluation, ...]:
        """Evaluate same-mode records. Callers supply inventory and observations for that mode."""
        observations = observations or MainGoalsObservations(self.mode)
        if profile.mode != self.mode or observations.mode != self.mode:
            raise ValueError("Profile, observations and quest catalog must share a game mode.")
        if goals is not None and set(goals) - set(MAIN_GOAL_IDS):
            raise ValueError("Unknown Main Goal ID.")
        if is_seasonal(self.mode):
            context = _Evaluation(self, profile, observations, inventory or {})
            return tuple(evaluator(context) for key, evaluator in (
                ("kappa_container", _seasonal_collector),
                ("bigger_pockets", _seasonal_pockets),
                ("escape_tarkov", _seasonal_escape),
            ) if goals is None or key in goals)
        catalog = _load_catalog()
        _validate_observations(observations, catalog["escape_tarkov"])
        context = _Evaluation(self, profile, observations, inventory or {})
        evaluators = (
            ("bigger_pockets", _bigger_pockets),
            ("kappa_container", _kappa),
            ("escape_tarkov", _escape_tarkov),
        )
        return tuple(evaluate(key, catalog[key], context) for key, evaluate in evaluators
                     if goals is None or key in goals)


class _Evaluation:
    def __init__(self, catalog, profile, observations, inventory):
        self.catalog = catalog
        self.profile = profile
        self.observations = observations
        self.inventory = inventory
        self.stage_cache: dict[str, GoalStage] = {}

    @cached_property
    def quests(self):
        # The full catalog supplies valid IDs, exclusive variants and counter producers.
        # One evaluation pass is shared by both quest goals.
        tasks = self.catalog._tasks
        if is_seasonal(self.profile.mode):
            tasks = [
                {**task, "traderRequirements": [row for row in task["traderRequirements"]
                                               if not _seasonal_fence_requirement(row)]}
                if isinstance(task, dict) and get_quest_id(task.get("id")) == COLLECTOR
                and isinstance(task.get("traderRequirements"), list) else task
                for task in tasks
            ]
        return evaluate_quests(
            tasks, None, self.evaluation_level, self.profile.faction,
            self.catalog._enriched, self.profile.trader_levels, self.profile.story_flags,
            mode=self.profile.mode, tour_stage=self.profile.tour_stage,
            quest_statuses=self.profile.quest_statuses,
        )

    @property
    def evaluation_level(self):
        return self.profile.level if self.profile.level_recorded else 1

    def status(self, quest_id):
        return self.profile.quest_statuses.get(quest_id, NOT_STARTED)

    def quest_stage(self, quest_id, fallback=None):
        if quest_id in self.stage_cache:
            return self.stage_cache[quest_id]
        task = self.catalog._by_id.get(quest_id)
        status = self.status(quest_id)
        name = name_of(task.get("name")) if task else fallback or quest_id
        if is_seasonal(self.profile.mode):
            evidence = (Evidence("recorded", ("Same-season recorded My PMC progress",))
                        if status != NOT_STARTED else Evidence("catalog", (SEASONAL_TASKS_URL,)))
        else:
            evidence = _evidence("recorded", "profile") if status != NOT_STARTED else _evidence("catalog", "quests")
        if task is None:
            state, reasons = {
                COMPLETED: (GoalState.COMPLETED, ()),
                ACTIVE: (GoalState.IN_PROGRESS, ("Quest is active in the recorded profile.",)),
                FAILED: (GoalState.BLOCKED, ("Quest is recorded as Failed. Verify whether it can be retried.",)),
            }.get(status, (GoalState.UNKNOWN, ("Quest is missing from this mode's local catalog.",)))
            if state == GoalState.UNKNOWN:
                evidence = (Evidence("unknown", (SEASONAL_TASKS_URL,)) if is_seasonal(self.profile.mode)
                            else _evidence("unknown", "quests"))
            stage = GoalStage(quest_id, name, state, evidence, reasons, quest_id, recorded_status=status)
        else:
            extra = (self.catalog._enriched or {}).get(quest_id, {})
            required, alternatives, _ = read_prerequisite_groups(task, extra)
            failure, _ = read_failure_requirements(task, extra)
            evaluation = self.quests[quest_id]
            reasons = evaluation.reasons
            uncertainties = evaluation.uncertainties
            state = {
                COMPLETED: GoalState.COMPLETED,
                ACTIVE: GoalState.IN_PROGRESS,
                FAILED: GoalState.BLOCKED,
                "potentially_available": GoalState.AVAILABLE,
                "faction_locked": GoalState.BLOCKED,
                "upcoming": GoalState.BLOCKED,
                "needs_review": GoalState.VERIFY,
            }[evaluation.state]
            if not self.profile.level_recorded and evaluation.pending_pmc_level is not None:
                level_reason = f"Requires level {evaluation.pending_pmc_level}; current level {self.evaluation_level}"
                other_reasons = tuple(reason for reason in reasons if reason != level_reason)
                if state == GoalState.BLOCKED and not evaluation.missing_quests and all(
                    reason in evaluation.uncertainties for reason in other_reasons
                ):
                    state = GoalState.VERIFY
                verify_level = f"Confirm PMC level for the level {evaluation.pending_pmc_level} requirement."
                reasons = (verify_level, *other_reasons)
                uncertainties = (verify_level, *uncertainties)
            if status == FAILED:
                reasons = ("Quest is recorded as Failed. Verify whether it can be retried.", *reasons)
            if evaluation.missing_quests:
                reasons = (*reasons, *(f"Complete prerequisite {rid}." for rid in evaluation.missing_quests))
            if status == COMPLETED:
                # Start predictions still matter in Tasks when correcting a status.
                # A completed stage in Main Goals has no outstanding start steps.
                reasons = uncertainties = ()
            stage = GoalStage(quest_id, name, state, evidence, reasons, quest_id,
                              recorded_status=status, catalog_present=True, all_of=required,
                              any_of=alternatives, failure_triggers=failure, uncertainties=uncertainties)
        self.stage_cache[quest_id] = stage
        return stage

    def quest_path(self, roots):
        """List pertinent start prerequisites without expanding satisfied branches."""
        stages = {}

        def visit(quest_id, fallback=None, expand=True):
            if quest_id in stages:
                return
            stage = self.quest_stage(quest_id, fallback)
            stages[quest_id] = stage
            if not expand or stage.recorded_status != NOT_STARTED:
                return
            edges = stage.all_of
            if not any(status_matches(self.status(edge.quest_id), edge.statuses) for edge in stage.any_of):
                edges += stage.any_of
            for edge in edges:
                if edge.statuses & (COMPLETE | {ACTIVE}) and not status_matches(self.status(edge.quest_id), edge.statuses):
                    visit(edge.quest_id)

        for quest_id, fallback in roots.items():
            visit(quest_id, fallback)
        return tuple(stages.values())


_ACTION_ORDER = {
    GoalState.AVAILABLE: 0, GoalState.IN_PROGRESS: 1, GoalState.VERIFY: 2,
    GoalState.BLOCKED: 3, GoalState.UNKNOWN: 4,
}


def _quest_actions(stages):
    for stage in stages:
        if stage.state == GoalState.COMPLETED:
            continue
        verb = {
            GoalState.AVAILABLE: "Open", GoalState.IN_PROGRESS: "Complete",
            GoalState.VERIFY: "Verify requirements for", GoalState.BLOCKED: "Check blockers for",
            GoalState.UNKNOWN: "Check catalog coverage for",
        }[stage.state]
        yield GoalAction(stage.id, f"{verb} {stage.name}.", stage.state,
                         quest_id=stage.quest_id, can_open_quest=stage.catalog_present)


def _ordered_actions(actions):
    ordered = {}
    for action in sorted(actions, key=lambda row: _ACTION_ORDER[row.state]):
        ordered.setdefault(action.quest_id or action.id, action)
    return tuple(ordered.values())


def _quest_goal_state(stages):
    states = {stage.state for stage in stages}
    if states & {GoalState.AVAILABLE, GoalState.IN_PROGRESS}:
        return GoalState.IN_PROGRESS
    for state in (GoalState.BLOCKED, GoalState.VERIFY, GoalState.UNKNOWN):
        if state in states:
            return state
    return GoalState.VERIFY


def _hand_ins(quest_id, task, saved, inventory, expected_count, audited_item=None, *, evidence=None):
    """Read exactly identified giveItem steps and preserve recorded counts separately."""
    objectives = task.get("objectives")
    if isinstance(objectives, dict):
        objectives = list(objectives.values())
    raw_count = len(objectives) if isinstance(objectives, list) else 0
    objectives = [row for row in objectives if isinstance(row, dict)] if isinstance(objectives, list) else []
    ids = Counter(row["id"] for row in objectives if isinstance(row.get("id"), str))
    verified, seen_items = [], set()
    for row in objectives:
        if row.get("type") != "giveItem" or row.get("optional") is not False:
            continue
        items, count, fir = row.get("items"), row.get("count"), row.get("foundInRaid")
        item_id = get_quest_id(items[0]) if isinstance(items, list) and len(items) == 1 else ""
        if not _valid_id(item_id) or type(count) is not int or count <= 0 or type(fir) is not bool:
            continue
        item_id = item_id.lower()
        if audited_item:
            if (item_id, count, fir) != (
                audited_item["item_id"], audited_item["count"], audited_item["found_in_raid"],
            ):
                continue
        elif not fir and evidence is None:
            continue
        objective_id = row.get("id")
        objective_id = objective_id if isinstance(objective_id, str) and objective_id and ids[objective_id] == 1 else None
        recorded = saved.get(objective_id) if objective_id else None
        delivered = recorded if type(recorded) is int and 0 <= recorded <= count else None
        counts = inventory.get(item_id)
        description = row.get("description")
        verified.append(HandIn(quest_id, objective_id, item_id, description if isinstance(description, str) else item_id,
                               count, fir, delivered, counts.owned if counts else None,
                               counts.fir if counts else None, evidence or _evidence("catalog", "quests")))
        seen_items.add(item_id)
    covered = (len(verified) == len(seen_items) == expected_count
               and raw_count == expected_count and all(row.objective_id for row in verified))
    if audited_item and not verified:
        counts = inventory.get(audited_item["item_id"])
        verified.append(HandIn(quest_id, None, audited_item["item_id"], audited_item["description"],
                               audited_item["count"], audited_item["found_in_raid"], None,
                               counts.owned if counts else None, counts.fir if counts else None,
                               _evidence("audited_snapshot", "audit")))
    # Repeated item constraints cannot support a verified progress subtotal.
    return tuple(verified), covered


def _goal_hand_ins(ctx, quest_id, expected_count, audited_item=None):
    return _hand_ins(quest_id, ctx.catalog._by_id.get(quest_id, {}),
                     ctx.profile.objective_progress.get(quest_id, {}), ctx.inventory,
                     expected_count, audited_item)


def tracked_goal_hand_ins(report, selection):
    """Yield current goal demands from exact catalog rows, without quest-route forecasts."""
    if selection is None or selection.observations.mode != report.mode:
        return
    if is_seasonal(report.mode):
        for goal_id, quest_id in (("kappa_container", COLLECTOR), ("bigger_pockets", OLD_PATTERNS)):
            entry = report.quest_evaluations.get(quest_id)
            if goal_id not in selection.tracked or entry is None or entry.incompatible:
                continue
            if entry.state in (COMPLETED, FAILED, "faction_locked"):
                continue
            task = report._tasks[quest_id]
            if quest_id == COLLECTOR and not _publishes_kappa_reward(task):
                continue
            if quest_id == OLD_PATTERNS and selection.observations.expanded_pockets:
                continue
            hands, _ = _seasonal_hand_ins(quest_id, task, report.profile.objective_progress, {})
            yield from ((GOAL_NAMES[goal_id], item) for item in hands if item.objective_id)
        return
    if not main_goals_catalog_available():
        return
    catalog = _load_catalog()
    for goal_id in ("kappa_container", "bigger_pockets"):
        if goal_id not in selection.tracked:
            continue
        spec = catalog[goal_id]
        if goal_id == "bigger_pockets":
            if selection.observations.expanded_pockets is True:
                continue
            fixed = spec["turn_in"]
            quest_id, expected = fixed["quest_id"], 1
        else:
            fixed = None
            quest_id, expected = spec["quest_id"], spec["audited_hand_ins"]
        entry = report.quest_evaluations.get(quest_id)
        if entry is None or entry.state in (COMPLETED, FAILED, "faction_locked") or entry.incompatible:
            continue
        hands, _ = _hand_ins(quest_id, report._tasks[quest_id],
                             report.profile.objective_progress.get(quest_id, {}), {}, expected, fixed)
        for item in hands:
            if item.objective_id:
                yield spec["name"], item


def _bigger_pockets(goal_id, spec, ctx):
    root = spec["turn_in"]["quest_id"]
    chain = tuple(ctx.quest_stage(qid, name) for qid, name in spec["quests"].items())
    route = ctx.quest_path({root: spec["quests"][root]})
    stages = (*chain, *(stage for stage in route if stage.id not in spec["quests"]))
    # A later recorded completion can satisfy the next start gate even when
    # earlier statuses are missing. Keep those observations out of the actions.
    needed = {stage.id for stage in route}
    actionable_path = tuple(stage for stage in stages if stage.id in needed) if chain[-1].catalog_present else stages
    hands, covered = _goal_hand_ins(ctx, root, 1, spec["turn_in"])
    observed = ctx.observations.expanded_pockets
    rewards_done = ctx.status(root) == COMPLETED
    if observed is True:
        state = GoalState.COMPLETED
        detail = "Expanded PMC pockets were confirmed on this character."
    elif rewards_done:
        state = GoalState.VERIFY
        detail = "Old Patterns is recorded as Completed. Confirm expanded pockets on this character."
    else:
        state = _quest_goal_state(actionable_path)
        detail = ("This character's pockets were reported as unexpanded." if observed is False
                  else "Pocket expansion has not been recorded for this character.")
    completion = GoalCheck(
        "expanded_pockets", "Expanded PMC pockets",
        GoalState.COMPLETED if observed is True else GoalState.VERIFY if rewards_done else GoalState.UNKNOWN,
        detail, _evidence("recorded", "manual") if observed is not None else _evidence("audited", "audit", "pockets"),
        observed, root,
    )
    actions = tuple(_quest_actions(actionable_path))
    if rewards_done:
        actions = (GoalAction("confirm_pockets", detail, GoalState.VERIFY),)
    if not covered and ctx.catalog._by_id.get(root) and not rewards_done:
        actions += (GoalAction("verify_old_patterns_items", "Verify the Old Patterns hand-in shown in game.",
                              GoalState.VERIFY, root, can_open_quest=True),)
    done = sum(ctx.status(quest_id) == COMPLETED for quest_id in spec["quests"])
    return GoalEvaluation(
        goal_id, spec["name"], spec["description"], ctx.profile.mode, state,
        _evidence("audited", "audit", "pockets"), stages,
        () if state == GoalState.COMPLETED else _ordered_actions(actions),
        (GoalSubtotal("ragman_quests_completed", done, len(spec["quests"])),),
        completion, hand_ins=hands,
        progress_limit=("Quest-chain progress and expanded pockets are tracked separately."
                        + ("" if covered else " The audited Bitcoin requirement has no verified local objective match.")),
    )


def _quest_check(ctx, quest_id, name, accepted, evidence, disputed_detail=None):
    recorded = ctx.status(quest_id)
    matches = status_matches(recorded, frozenset(accepted))
    if disputed_detail:
        state, detail = GoalState.VERIFY, disputed_detail
    elif matches:
        state, detail = GoalState.COMPLETED, f"{name} is recorded as Completed."
    elif quest_id not in ctx.catalog._by_id:
        state, detail = GoalState.UNKNOWN, f"{name} is missing from this mode's local catalog."
    else:
        state, detail = GoalState.BLOCKED, f"Complete {name}."
    return GoalCheck(quest_id, name, state, detail, evidence, recorded, quest_id, tuple(accepted), matches)


def _collector_checks(ctx, spec, roots):
    mode = ctx.profile.mode
    corroborated = _evidence("corroborated", "audit", "quests", mode)
    disputed = _evidence("disputed", "audit", "collector", mode)
    quest_checks = tuple(_quest_check(ctx, qid, name, ("complete",), corroborated)
                         for qid, name in roots.items())
    loyalty_checks = []
    for trader, minimum in spec["loyalty"].items():
        blocked, unknown = evaluate_trader_gates(
            [{"trader": trader, "kind": "loyalty", "compareMethod": ">=", "value": minimum}],
            ctx.profile.trader_levels,
        )
        state = GoalState.BLOCKED if blocked else GoalState.UNKNOWN if unknown else GoalState.COMPLETED
        detail = (blocked or unknown or (f"{trader} LL{minimum} is recorded.",))[0]
        loyalty_checks.append(GoalCheck(
            f"ll_{trader.lower()}", f"{trader} LL{minimum}", state, detail, corroborated,
            ctx.profile.trader_levels.get(trader),
        ))
    reputation = ctx.observations.fence_reputation
    minimum = spec["fence_reputation"]
    rep_state = GoalState.UNKNOWN if reputation is None else (
        GoalState.COMPLETED if reputation >= minimum else GoalState.BLOCKED
    )
    rep_detail = (f"Confirm Fence reputation of at least {minimum:g} in game." if reputation is None else
                  f"Fence reputation recorded as {reputation:g}. Collector requires at least {minimum:g}.")
    low, high = spec["level_candidates"]
    level_detail = f"Published minimum PMC levels differ between {low} and {high}."
    level = ctx.profile.level if ctx.profile.level_recorded else None
    postman = spec["postman_pat"]
    checks = (
        *quest_checks, *loyalty_checks,
        GoalCheck("fence_reputation", "Fence reputation", rep_state, rep_detail, corroborated, reputation),
        GoalCheck("collector_level", "PMC level", GoalState.VERIFY, level_detail, disputed, level),
        _quest_check(ctx, postman["quest_id"], postman["name"], ("complete",), disputed, postman["detail"]),
    )
    if mode == "pve":
        chemical = spec["pve_chemical"]
        checks += (_quest_check(ctx, chemical["quest_id"], chemical["name"], chemical["accepted_statuses"],
                                disputed, chemical["detail"]),)
    return checks, (
        GoalSubtotal("corroborated_quests", sum(row.state == GoalState.COMPLETED for row in quest_checks), len(quest_checks)),
        GoalSubtotal("traders_at_ll4", sum(row.state == GoalState.COMPLETED for row in loyalty_checks), len(loyalty_checks)),
    )


def _kappa(goal_id, spec, ctx):
    root = spec["quest_id"]
    observed = ctx.status(root)
    roots = spec["shared_quests"]
    if ctx.profile.mode == "regular":
        roots = {**roots, **spec["regular_quests"]}
    path = ctx.quest_path(roots)
    checks, subtotals = _collector_checks(ctx, spec, roots)
    disputed_stages = ()
    if ctx.profile.mode == "pve":
        chemical = spec["pve_chemical"]
        quest = ctx.quest_stage(chemical["quest_id"], chemical["name"])
        disputed_stages = (replace(quest, state=GoalState.VERIFY,
                                   reasons=(chemical["detail"], *quest.reasons),
                                   uncertainties=(chemical["detail"], *quest.uncertainties),
                                   evidence=_evidence("disputed", "audit", "pve")),)
    hands, covered = _goal_hand_ins(ctx, root, spec["audited_hand_ins"])
    item_limit = ("Verify Collector's hand-in list against the audited 44 FIR objectives." if not covered else "")
    present = root in ctx.catalog._by_id
    if observed == COMPLETED:
        collector_state, reasons = GoalState.COMPLETED, ()
    elif observed == ACTIVE:
        collector_state, reasons = GoalState.IN_PROGRESS, ()
    elif observed == FAILED:
        collector_state, reasons = GoalState.BLOCKED, ("Collector is recorded as Failed. Verify whether it can be retried.",)
    elif not present:
        collector_state, reasons = GoalState.UNKNOWN, ("Collector is missing from this mode's local catalog.",)
    else:
        collector_state = (GoalState.BLOCKED if any(row.state == GoalState.BLOCKED for row in checks)
                           else GoalState.VERIFY)
        reasons = tuple(row.detail for row in checks if row.state != GoalState.COMPLETED)
    stage = GoalStage(root, "Collector", collector_state, _evidence("audited", "audit"),
                      reasons, root, recorded_status=observed, catalog_present=present,
                      uncertainties=tuple(row.detail for row in checks
                                          if present and observed == NOT_STARTED
                                          and row.state in (GoalState.VERIFY, GoalState.UNKNOWN)))
    actions = list(_quest_actions((*path, stage) if observed == NOT_STARTED else (stage,)))
    if observed == NOT_STARTED:
        for row in checks:
            if row.state in (GoalState.UNKNOWN, GoalState.BLOCKED, GoalState.VERIFY) and row.quest_id not in roots:
                actions.append(GoalAction(row.id, row.detail, row.state, row.quest_id,
                                          can_open_quest=row.quest_id in ctx.catalog._by_id))
    if item_limit and observed != COMPLETED:
        actions.append(GoalAction("verify_collector_items", item_limit, GoalState.VERIFY))
    done = observed == COMPLETED
    state = GoalState.COMPLETED if done else (
        _quest_goal_state((*path, stage)) if present or observed != NOT_STARTED else GoalState.UNKNOWN
    )
    completion = GoalCheck(
        "collector_completed", "Collector completed", GoalState.COMPLETED if done else GoalState.UNKNOWN,
        "Collector is recorded as Completed." if done else "Complete and turn in Collector to Fence.",
        _evidence("recorded", "profile"), observed, root, ("complete",), done,
    )
    hand_ins_done = len({row.item_id for row in hands if row.recorded_delivered == row.required})
    return GoalEvaluation(
        goal_id, spec["name"], spec["description"], ctx.profile.mode, state, _evidence("audited", "audit"),
        (*path, *disputed_stages, stage), () if done else _ordered_actions(actions),
        (*subtotals, GoalSubtotal("recorded_fir_hand_ins", hand_ins_done, len(hands) if covered else None)),
        completion, checks, hands,
        progress_limit="Collector unlock sources disagree. Recorded hand-ins are separate from FIR inventory.",
    )


def _escape_tarkov(goal_id, spec, ctx):
    facts = ctx.observations.campaign
    stages = {}
    actions = []
    tour = ctx.profile.tour_stage
    tour_known = type(tour) is int and 0 <= tour < len(TOUR_STAGES)
    chapter_evidence = _evidence("partial", "audit", "chapters")
    for chapter in spec["chapters"]:
        key, name = chapter["id"], chapter["name"]
        parent = chapter.get("requires")
        evidence = chapter_evidence
        if key in facts.completed_chapters or (key == "tour" and tour == len(TOUR_STAGES) - 1 and tour_known):
            state, detail = GoalState.COMPLETED, "Chapter completion is recorded."
            evidence = _evidence("recorded", "manual" if key in facts.completed_chapters else "profile")
        elif key == "tour" and tour_known:
            state = GoalState.IN_PROGRESS
            detail = TOUR_STAGES[tour][1]
            evidence = _evidence("recorded", "profile")
            actions.append(GoalAction(key, detail, state, chapter_id=key))
        elif key == "boreas" and BOREAS_C1_HANDOFF in ctx.profile.story_flags:
            state, detail = GoalState.IN_PROGRESS, "Compartment C-1 hard-drive hand-in is recorded."
            evidence = _evidence("recorded", "profile")
        elif parent and stages[parent].state == GoalState.IN_PROGRESS:
            state, detail = GoalState.BLOCKED, f"Complete {stages[parent].name} first."
        else:
            state, detail = GoalState.UNKNOWN, "Chapter progress has not been recorded."
        if parent and stages[parent].state == GoalState.COMPLETED and state == GoalState.UNKNOWN:
            actions.append(GoalAction(key, f"Confirm your current {name} milestone in game.",
                                      GoalState.VERIFY, chapter_id=key))
        stages[key] = GoalStage(key, name, state, evidence, (detail,), chapter_id=key,
                                chapter_template_id=chapter["quest_id"],
                                requires_chapters=(parent,) if parent else ())
    routes = []
    for ending in spec["endings"]:
        key, name, detail = ending["id"], ending["name"], ending["detail"]
        evidence = _evidence("partial", "audit", "endings")
        if facts.achieved_ending:
            matched = key == facts.achieved_ending
            state = GoalState.COMPLETED if matched else GoalState.BLOCKED
            detail = ("This ending is confirmed for the current run." if matched else
                      "Another ending is confirmed for the current run.")
            evidence = _evidence("recorded", "manual")
        elif facts.kerman_offer is not None and facts.kerman_offer != ending["kerman_offer"]:
            state = GoalState.VERIFY
            detail = "The recorded Kerman decision differs from the published route. " + detail
        else:
            state = GoalState.VERIFY if facts.target_ending == key else GoalState.UNKNOWN
        routes.append(EndingRoute(key, name, state, detail, evidence, facts.target_ending == key))
        if facts.target_ending == key and not facts.achieved_ending:
            actions.append(GoalAction(f"verify_{key}", detail, GoalState.VERIFY, chapter_id="the-ticket"))
    completed = facts.achieved_ending is not None
    chapter_done = sum(stage.state == GoalState.COMPLETED for stage in stages.values())
    if completed:
        state = GoalState.COMPLETED
    elif chapter_done or facts.armored_case or facts.kerman_offer or any(
        stage.state == GoalState.IN_PROGRESS for stage in stages.values()
    ):
        state = GoalState.IN_PROGRESS
    else:
        state = GoalState.VERIFY if facts.target_ending else GoalState.UNKNOWN
    if not completed:
        actions.append(GoalAction("confirm_ending", "Confirm the ending after the Terminal finale.",
                                  GoalState.VERIFY, chapter_id="the-ticket"))
    completion = GoalCheck(
        "campaign_ending", "Campaign ending", GoalState.COMPLETED if completed else GoalState.UNKNOWN,
        "A current-run ending is confirmed." if completed else "The current run has no confirmed ending.",
        _evidence("recorded", "manual"), facts.achieved_ending,
    )
    return GoalEvaluation(
        goal_id, spec["name"], spec["description"], ctx.profile.mode, state,
        _evidence("partial", "audit", "chapters", "endings"), tuple(stages.values()),
        () if completed else _ordered_actions(actions),
        (GoalSubtotal("recorded_completed_chapters", chapter_done, None),
         GoalSubtotal("confirmed_ending", int(completed), 1)),
        completion, ending_routes=tuple(routes), campaign_observations=facts,
        progress_limit="Chapter coverage is partial. One confirmed outcome completes the campaign goal.",
    )


def seasonal_goal_notice(goal_id, mode, state, detail):
    evidence = Evidence("unknown", (SEASONAL_TASKS_URL,))
    return GoalEvaluation(
        goal_id, GOAL_NAMES[goal_id], detail, mode, state, evidence, (), (), (),
        GoalCheck(goal_id, GOAL_NAMES[goal_id], state, detail, evidence), status_only=True,
    )


def _seasonal_quest_goal(ctx, goal_id, root, description, coverage, *, checks=(), completed=False):
    sources = (SEASONAL_TASKS_URL,)
    if goal_id == "kappa_container" and ctx.profile.mode == KORD_BREACH:
        sources += (SEASONAL_PERKS_URL,)
    evidence = Evidence("catalog", sources)
    # List the published route even when a later quest already has a recorded status.
    roots = {root: None}
    pending = [root]
    while pending:
        quest_id = pending.pop()
        stage = ctx.quest_stage(quest_id)
        for edge in (*stage.all_of, *stage.any_of):
            if edge.quest_id not in roots:
                roots[edge.quest_id] = None
                pending.append(edge.quest_id)
    task = ctx.catalog._by_id[root]
    level = task.get("minPlayerLevel")
    if type(level) is int and level > 0:
        checks = (_seasonal_threshold("PMC level", ctx.profile.level if ctx.profile.level_recorded else None,
                                      level, evidence), *checks)
    hands, covered = _seasonal_hand_ins(root, task, ctx.profile.objective_progress, ctx.inventory)
    recorded = ctx.status(root)
    if recorded == NOT_STARTED:
        stage = ctx.quest_stage(root)
        blockers = tuple(check.detail for check in checks if check.state == GoalState.BLOCKED)
        unresolved = tuple(check.detail for check in checks if check.state == GoalState.VERIFY)
        if blockers or unresolved:
            gate_state = (GoalState.BLOCKED if blockers or stage.state == GoalState.BLOCKED
                          else GoalState.VERIFY)
            ctx.stage_cache[root] = replace(
                stage, state=gate_state, reasons=tuple(dict.fromkeys((*stage.reasons, *blockers, *unresolved))),
                uncertainties=tuple(dict.fromkeys((*stage.uncertainties, *unresolved))),
            )
    stages = tuple(ctx.quest_stage(quest_id) for quest_id in reversed(roots))
    state = GoalState.COMPLETED if completed else _quest_goal_state(stages)
    if recorded == COMPLETED and not completed:
        state = GoalState.VERIFY
    detail = ("Collector completion is recorded for this character." if goal_id == "kappa_container"
              else "Expanded pockets are confirmed for this character.") if completed else description
    if goal_id == "bigger_pockets" and recorded == COMPLETED and not completed:
        detail = "Old Patterns is recorded as completed. Confirm expanded pockets on this character."
    completion = GoalCheck(goal_id, GOAL_NAMES[goal_id], state, detail, evidence, quest_id=root)
    actions = () if completed else _ordered_actions(tuple(_quest_actions(ctx.quest_path({root: None}))))
    if recorded == COMPLETED and not completed:
        actions = (GoalAction("confirm_pockets", detail, GoalState.VERIFY),)
    subtotals = [GoalSubtotal("seasonal_quests_completed", sum(s.state == GoalState.COMPLETED for s in stages),
                              len(stages))]
    if covered and hands:
        subtotals.append(GoalSubtotal("seasonal_hand_ins", sum(
            h.recorded_delivered == h.required for h in hands
        ), len(hands)))
    return GoalEvaluation(
        goal_id, GOAL_NAMES[goal_id], description, ctx.profile.mode, state, evidence,
        stages, actions, tuple(subtotals), completion, unlock_checks=checks, hand_ins=hands,
        progress_limit=coverage,
    )


def _seasonal_fence_requirement(row):
    if not isinstance(row, dict):
        return False
    value = row.get("value")
    return (row.get("compareMethod") == ">=" and row.get("requirementType") == "reputation"
            and trader_name(row.get("trader")) == "Fence" and type(value) in (int, float)
            and isfinite(value))


def _seasonal_hand_ins(quest_id, task, objective_progress, inventory):
    objectives = task.get("objectives")
    expected = len(objectives) if isinstance(objectives, (list, dict)) else 0
    return _hand_ins(quest_id, task, objective_progress.get(quest_id, {}), inventory, expected,
                     evidence=Evidence("catalog", (SEASONAL_TASKS_URL,)))


def _publishes_kappa_reward(task):
    rewards = task.get("finishRewards") or {}
    items = rewards.get("items") if isinstance(rewards, dict) else None
    return isinstance(items, list) and any(
        isinstance(item, dict) and get_quest_id(item.get("item")) == KAPPA_ITEM for item in items
    )


def _seasonal_collector(ctx):
    goal_id = "kappa_container"
    task = ctx.catalog._by_id.get(COLLECTOR, {})
    if not _publishes_kappa_reward(task):
        return seasonal_goal_notice(goal_id, ctx.profile.mode, GoalState.UNKNOWN,
                                    "The Seasonal quest catalog does not confirm Kappa as a Collector reward.")
    evidence = Evidence("catalog", (SEASONAL_TASKS_URL,))
    checks = []
    requirements = task.get("traderRequirements")
    if isinstance(requirements, list):
        for requirement in requirements:
            if not isinstance(requirement, dict) or requirement.get("compareMethod") != ">=":
                continue
            trader = trader_name(requirement.get("trader"))
            kind = requirement.get("requirementType")
            value = requirement.get("value")
            if trader and kind == "level" and type(value) is int and 1 <= value <= 4:
                checks.append(_seasonal_threshold(f"{trader} loyalty", (ctx.profile.trader_levels or {}).get(trader),
                                                  value, evidence))
            elif _seasonal_fence_requirement(requirement):
                checks.append(_seasonal_threshold("Fence reputation", ctx.observations.fence_reputation,
                                                  value, evidence))
    coverage = "This route follows the Seasonal catalog's published Collector prerequisites and item requirements."
    if ctx.profile.mode == KORD_BREACH:
        coverage += " The Kappa Protocol modifier can grant Kappa immediately. Its selection is not tracked."
    return _seasonal_quest_goal(
        ctx, goal_id, COLLECTOR, "Track the Collector route to the Kappa container.", coverage,
        checks=tuple(checks), completed=ctx.status(COLLECTOR) == COMPLETED,
    )


def _seasonal_threshold(name, observed, minimum, evidence):
    state = (GoalState.VERIFY if observed is None else
             GoalState.COMPLETED if observed >= minimum else GoalState.BLOCKED)
    value = "Verify your current value in game." if observed is None else f"Recorded: {observed}."
    return GoalCheck(name, name, state, f"{name} requires {minimum}. {value}", evidence, observed)


def _seasonal_pockets(ctx):
    goal_id = "bigger_pockets"
    observed = ctx.observations.expanded_pockets is True
    if OLD_PATTERNS not in ctx.catalog._by_id:
        return seasonal_goal_notice(
            goal_id, ctx.profile.mode, GoalState.COMPLETED if observed else GoalState.UNKNOWN,
            "Expanded pockets are confirmed for this character." if observed else
            "Old Patterns is missing from the Seasonal quest catalog. Its requirements are unverified.",
        )
    return _seasonal_quest_goal(
        ctx, goal_id, OLD_PATTERNS, "Follow Old Patterns and confirm expanded pockets on this character.",
        "The Seasonal catalog confirms the quest route and hand-in. The pocket reward and edition rules "
        "are not specified in that catalog.",
        completed=observed,
    )


def _seasonal_escape(ctx):
    mode = ctx.profile.mode
    goal_id = "escape_tarkov"
    detail = "Seasonal campaign requirements and ending conditions are unverified."
    if mode != KORD_BREACH:
        return seasonal_goal_notice(goal_id, mode, GoalState.UNKNOWN, detail)
    evidence = Evidence("partial", (SEASONAL_TOUR_SOURCE, SEASONAL_TASKS_URL))
    tour = ctx.profile.tour_stage
    if "tour" in ctx.observations.campaign.completed_chapters or tour == len(TOUR_STAGES) - 1:
        state, reason = GoalState.COMPLETED, "Tour completion is recorded for this character."
    elif ctx.observations.campaign.tour_checklist_started or (type(tour) is int and 0 < tour < len(TOUR_STAGES)):
        state, reason = GoalState.IN_PROGRESS, "Tour progress is recorded in Story Quests."
    else:
        state, reason = GoalState.UNKNOWN, "Record Tour progress in Story Quests."
    return GoalEvaluation(
        goal_id, GOAL_NAMES[goal_id], detail, mode,
        GoalState.IN_PROGRESS if state != GoalState.UNKNOWN else GoalState.VERIFY, evidence,
        (GoalStage("tour", "Tour", state, evidence, (reason,), chapter_id="tour"),), (),
        (GoalSubtotal("recorded_completed_chapters", int(state == GoalState.COMPLETED), None),),
        GoalCheck(goal_id, GOAL_NAMES[goal_id], GoalState.UNKNOWN, detail, evidence),
        progress_limit="Tour is documented for KORD BREACH. Other chapter requirements and endings remain unverified.",
    )
