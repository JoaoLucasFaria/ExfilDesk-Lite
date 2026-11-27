"""On-demand item requirements from one mode's catalogs and recorded PMC progress."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from app.models.game_modes import valid_profile_mode
from app.models.pmc_availability import QuestEvaluation, evaluate_quests
from app.models.pmc_hideout import HideoutPlanner
from app.models.pmc_progression import estimated_unlock_depth
from app.models.pmc_special_rules import (
    read_failed_by, read_prerequisite_groups, resolve_variant_requirements,
)
from app.models.quest_dependencies import get_quest_id
from app.models.quest_status import ACTIVE, COMPLETE, COMPLETED, FAILED, NOT_STARTED
from app.services.item_recipe_catalog import _valid_id


CONSUMABLE_KINDS = frozenset({"handover", "placement", "marker", "hideout_material"})


@dataclass(frozen=True)
class NeededItemsProfile:
    mode: str
    level: int = 1
    faction: str = "USEC"
    trader_levels: dict[str, int] = field(default_factory=dict)
    skill_levels: dict[str, int] = field(default_factory=dict)
    story_flags: set[str] = field(default_factory=set)
    tour_stage: int | None = None
    quest_statuses: Mapping[str, str] = field(default_factory=dict)
    objective_progress: Mapping[str, Mapping[str, int]] = field(default_factory=dict)
    station_levels: Mapping[str, int] = field(default_factory=dict)
    level_recorded: bool = True

    @classmethod
    def from_progress(cls, progress, mode, *, station_ids=(), **profile_settings):
        """Read the requested mode from an existing normal or Sandbox progress manager."""
        return cls(mode, **profile_settings,
                   quest_statuses=progress.get_quest_statuses(mode),
                   objective_progress=progress.get_all_quest_objective_progress(mode),
                   station_levels=progress.get_hideout_levels(mode, station_ids=station_ids))


@dataclass(frozen=True)
class NeedIssue:
    source_type: str
    source_id: str
    code: str
    objective_id: str | None = None
    upgrade_level: int | None = None
    detail: str | None = None


@dataclass(frozen=True)
class NeedSource:
    source_type: str
    source_id: str
    name: str
    mode: str
    evidence: str
    availability: str
    quest_status: str | None = None
    station_level: int | None = None
    upgrade_level: int | None = None
    upgrade_steps: int | None = None
    blockers: tuple[str, ...] = ()
    verify: tuple[str, ...] = ()
    exclusive_with: tuple[str, ...] = ()


@dataclass(frozen=True)
class ItemNeed:
    item_id: str
    item_name: str
    kind: str
    source: NeedSource
    required: int | None
    remaining: int | None
    found_in_raid: bool | None = None
    objective_id: str | None = None
    catalog_field: str = ""
    objective_index: int | None = None
    # For choices, required/remaining describe the whole pool. Each candidate
    # can supply up to that amount. A variant is an entire equipment set.
    choices: tuple[tuple[str, ...], ...] = ()
    choice_id: str | None = None
    restrictions: tuple[tuple[str, int], ...] = ()
    conditions: tuple[str, ...] = ()
    uncertainty: tuple[str, ...] = ()
    objective_action_count: int | None = None

    @property
    def confidence(self) -> str:
        if self.uncertainty or self.source.verify:
            return "verify"
        return "conditional" if self.conditions else "published"

    @property
    def is_current(self) -> bool:
        return self.source.availability in {"active", "met"} and (
            self.source.upgrade_steps in {None, 1}
        )


@dataclass(frozen=True)
class QuantityRange:
    minimum: int
    maximum: int | None

    @property
    def exact(self) -> int | None:
        return self.minimum if self.minimum == self.maximum else None


@dataclass(frozen=True)
class ConsumableTotals:
    required: QuantityRange
    remaining: QuantityRange
    required_fir: QuantityRange
    remaining_fir: QuantityRange


@dataclass(frozen=True)
class ItemNeeds:
    """Current and future totals cover additive sources. Review conditional rows alongside them."""

    item_id: str
    sources: tuple[ItemNeed, ...]
    current: ConsumableTotals
    future: ConsumableTotals
    conditional_consumables: tuple[ItemNeed, ...]


@dataclass(frozen=True)
class NeededItemsReport:
    mode: str
    by_item: Mapping[str, tuple[ItemNeed, ...]]
    issues: tuple[NeedIssue, ...]
    quest_evaluations: Mapping[str, QuestEvaluation]
    _tasks: dict[str, dict] = field(repr=False)
    _enriched: dict[str, dict] | None = field(repr=False)
    _completed: set[str] = field(repr=False)
    profile: NeededItemsProfile = field(repr=False)
    hideout: HideoutPlanner | None = field(repr=False)
    quest_rivals: Mapping[str, tuple[str, ...]] = field(repr=False)

    def for_item(self, item_id: str) -> ItemNeeds:
        """Sum compatible catalog demands by horizon. Conditional rows stay separate."""
        item_id = item_id.lower()
        sources = self.by_item.get(item_id, ())
        consumables = [row for row in sources if row.kind in CONSUMABLE_KINDS]
        return ItemNeeds(item_id, sources,
                         consumable_totals(row for row in consumables if row.is_current and not row.conditions),
                         consumable_totals(row for row in consumables if not row.is_current and not row.conditions),
                         tuple(row for row in consumables if row.conditions))

    def quest_unlock_depth(self, quest_id: str) -> int | None:
        """Get the existing completion-chain estimate on demand. See the evaluation for other gates."""
        evaluation = self.quest_evaluations.get(quest_id)
        if evaluation is None or evaluation.state in {"needs_review", "faction_locked", FAILED}:
            return None
        return estimated_unlock_depth(quest_id, self._tasks, self._completed, self._enriched)


def consumable_totals(rows):
    rows = tuple(rows)

    def bounds(remaining, fir):
        minimum, maximum = 0, 0
        for row in rows:
            if fir and row.found_in_raid is False:
                continue
            quantity = row.remaining if remaining else row.required
            upper = row.required if quantity is None else quantity
            if quantity is not None and (not fir or row.found_in_raid is True):
                minimum += quantity
            maximum = None if upper is None or maximum is None else maximum + upper
        return QuantityRange(minimum, maximum)

    return ConsumableTotals(bounds(False, False), bounds(True, False),
                            bounds(False, True), bounds(True, True))


def _item_id(value):
    value = value.get("id") if isinstance(value, dict) else value
    return value.lower() if _valid_id(value) else None


def _qty(value):
    return value if type(value) is int and value > 0 else None


def _fir(value):
    return value if type(value) is bool else None


# Field, requirement kind, whether the catalog count measures inventory units.
_QUEST_ITEMS = {
    "giveItem": ("items", "handover", True),
    "findItem": ("items", "acquisition", True),
    "haveItem": ("items", "possession", True),
    "plantItem": ("items", "placement", True),
    "mark": ("markerItem", "marker", True),
    "useItem": ("useAny", "use", False),
    "findQuestItem": ("questItem", "quest_item", True),
    "giveQuestItem": ("questItem", "quest_item", True),
    "plantQuestItem": ("questItem", "quest_item", True),
    "buildWeapon": ("item", "assembly", True),
}
_KNOWN_NON_ITEM = {
    "dialogue", "experience", "extract", "globalVariable", "shoot", "skill",
    "taskStatus", "traderLevel", "traderStanding", "visit",
}


def _item_name(item_id, names, fallback=None):
    for name in (names.get(item_id), fallback):
        if isinstance(name, str) and name.strip() and name != item_id and not name.endswith(" Name"):
            return name
    return f"Item {item_id}"


def _read_options(raw, *, sets, flag):
    """Retain full OR choices, including AND within an equipment set."""
    if not isinstance(raw, (list, tuple)):
        flag("invalid_item_list")
        return ()
    options = []
    for group in raw:
        if not sets:
            group = (group,)
        if not isinstance(group, (list, tuple)) or not group:
            flag("invalid_item_option")
            continue
        ids = tuple(_item_id(value) for value in group)
        if None in ids:
            flag("invalid_item_id")
            continue
        options.append(tuple(dict.fromkeys(ids)))
    return tuple(dict.fromkeys(options))


def _progress_for(objective_id, count, status, ambiguous, saved, flag):
    if status != ACTIVE:
        return count
    if ambiguous:
        flag("objective_id_collision")
    if ambiguous or not objective_id or objective_id not in saved:
        flag("unverified_delivery_progress")
        return None
    quantity = saved[objective_id]
    if type(quantity) is not int or count is None or not 0 <= quantity <= count:
        flag("invalid_delivery_progress")
        return None
    return count - quantity


def _objective_needs(objective, source, names, objective_id, index, ambiguous, saved, issue):
    result = []
    objective_type = objective.get("type")
    objective_type = objective_type if isinstance(objective_type, str) else ""
    field_name, kind, inventory_units = _QUEST_ITEMS.get(objective_type, ("", "", False))
    if objective_type == "sellItem":
        issue("sale_does_not_establish_item_units")
    elif not kind and objective_type not in _KNOWN_NON_ITEM:
        issue("unsupported_objective_type")
    optional = objective.get("optional") is True
    conditions = ("optional_objective",) if optional else ()
    if not objective_id:
        conditions += ("missing_objective_id",)

    def emit(field, kind, raw, *, sets=False, required=None, fir=None, part="",
             restrictions=(), delivery=False):
        flags = []
        if not objective_id:
            flags.append("missing_objective_id")
        options = _read_options(raw, sets=sets, flag=flags.append)
        if not options:
            flags.append("missing_item_options")
        if required is None and kind in CONSUMABLE_KINDS:
            flags.append("unknown_required_quantity")
        if delivery:
            remaining = _progress_for(objective_id, required, source.quest_status,
                                      ambiguous, saved, flags.append)
        elif source.quest_status == ACTIVE:
            # Raid objectives use counters for actions. A saved count here
            # has no verified mapping to inventory units still needed.
            remaining = None
            if required is not None:
                flags.append("unverified_objective_progress")
        else:
            remaining = required
        if kind in CONSUMABLE_KINDS and fir is None:
            flags.append("unknown_fir")
        for flag in dict.fromkeys(flags):
            issue(flag)
        if remaining == 0 and kind in CONSUMABLE_KINDS:
            return
        row_conditions = conditions
        if len(options) > 1:
            row_conditions += ("item_alternative",)
        if any(flag in flags for flag in ("invalid_item_list", "invalid_item_id", "invalid_item_option")):
            row_conditions += ("incomplete_item_options",)
        choice_id = f"{source.source_id}:{index}:{field}:{part}" if len(options) > 1 else None
        for item_id in dict.fromkeys(item_id for option in options for item_id in option):
            result.append(ItemNeed(
                item_id, _item_name(item_id, names), kind, source, required, remaining, fir,
                objective_id=objective_id, catalog_field=f"{objective_type}.{field}",
                objective_index=index, choices=options if choice_id else (),
                choice_id=choice_id, restrictions=restrictions, conditions=row_conditions,
                uncertainty=tuple(dict.fromkeys(flags)),
                objective_action_count=_qty(objective.get("count")) if kind == "use" else None,
            ))

    if kind:
        value = objective.get(field_name)
        singular = field_name in {"item", "questItem", "markerItem"}
        restrictions = tuple((key, objective[key]) for key in
                             ("dogTagLevel", "minDurability", "maxDurability")
                             if type(objective.get(key)) is int)
        emit(field_name, kind, (value,) if singular else value,
             required=_qty(objective.get("count")) if inventory_units else None,
             fir=_fir(objective.get("foundInRaid")), restrictions=restrictions,
             delivery=kind == "handover")
        if kind == "use":
            issue("use_count_does_not_establish_item_units")

    for field_name, kind, sets in (
        ("usingWeapon", "equipment", False), ("usingWeaponMods", "equipment", True),
        ("wearing", "equipment", True), ("containsAll", "assembly_component", False),
    ):
        if objective.get(field_name):
            if field_name == "containsAll" and isinstance(objective[field_name], list):
                # Each explicit component is required by the assembly.
                for offset, value in enumerate(dict.fromkeys(
                    _item_id(value) for value in objective[field_name]
                )):
                    emit(field_name, kind, (value,), part=str(offset))
            else:
                emit(field_name, kind, objective[field_name], sets=sets)
    if objective.get("containsCategory"):
        issue("assembly_category_without_exact_item")
    keys = objective.get("requiredKeys")
    if isinstance(keys, list):
        for offset, pool in enumerate(keys):
            emit("requiredKeys", "key", pool, part=str(offset))
    elif keys:
        issue("invalid_key_groups")
    return result


def _quest_needs(tasks, evaluations, rivals, profile, names, evidence, issues):
    for quest_id, task in tasks.items():
        evaluation = evaluations[quest_id]
        if evaluation.state in {COMPLETED, FAILED, "faction_locked"}:
            if evaluation.state == FAILED:
                issues.append(NeedIssue("quest", quest_id, "failed_quest_retry_unverified"))
            continue
        source = NeedSource(
            "quest", quest_id, evaluation.name, profile.mode, evidence, evaluation.state,
            quest_status=evaluation.recorded_status, exclusive_with=rivals.get(quest_id, ()),
            blockers=tuple(reason for reason in evaluation.reasons if reason not in evaluation.uncertainties),
            verify=evaluation.uncertainties,
        )
        conditions = ()
        if source.exclusive_with:
            conditions += ("exclusive_quest_path",)
        if evaluation.state != ACTIVE and (source.verify or evaluation.state == "needs_review"):
            conditions += ("quest_unlock_unverified",)

        objectives = task.get("objectives")
        if isinstance(objectives, dict):
            objectives = list(objectives.values())
        if not isinstance(objectives, list):
            issues.append(NeedIssue("quest", quest_id, "missing_objectives"))
            continue
        if any(not isinstance(row, dict) for row in objectives):
            issues.append(NeedIssue("quest", quest_id, "invalid_objective_record"))
        objectives = [row for row in objectives if isinstance(row, dict)]
        objective_ids = Counter(row.get("id") for row in objectives if isinstance(row.get("id"), str))
        seen, rows = {}, []
        for index, objective in enumerate(objectives):
            raw_id = objective.get("id")
            objective_id = raw_id if isinstance(raw_id, str) and raw_id else None

            def issue(code):
                issues.append(NeedIssue("quest", quest_id, code, objective_id))

            ambiguous = objective_ids[objective_id] > 1
            if ambiguous:
                previous = seen.setdefault(objective_id, [])
                if objective in previous:
                    issue("duplicate_objective")
                    continue
                previous.append(objective)
            rows.extend(_objective_needs(
                objective, source, names, objective_id, index, ambiguous,
                profile.objective_progress.get(quest_id, {}), issue,
            ))
        shared_items = Counter((row.objective_id, row.item_id) for row in rows
                               if row.kind in CONSUMABLE_KINDS and objective_ids[row.objective_id] > 1)
        for collision in seen:
            if len(seen[collision]) > 1 and any(row.objective_id == collision for row in rows):
                issues.append(NeedIssue("quest", quest_id, "objective_id_collision", collision))
        for row in rows:
            overlap = shared_items[row.objective_id, row.item_id] > 1 and row.kind in CONSUMABLE_KINDS
            duplicates = seen.get(row.objective_id)
            ambiguous_units = duplicates and objective_ids[row.objective_id] > len(duplicates)
            uncertain = overlap or bool(ambiguous_units and row.kind in CONSUMABLE_KINDS)
            if uncertain:
                issues.append(NeedIssue("quest", quest_id, "ambiguous_duplicate_item", row.objective_id))
            yield replace(row, conditions=(*row.conditions, *conditions,
                                           *(("ambiguous_duplicate_item",) if uncertain else ())))


def _exclusive_paths(tasks, enriched):
    """Inherit proven rival completions through mandatory completion prerequisites."""
    direct, paths, dependencies = defaultdict(set), defaultdict(set), {}
    for quest_id, task in tasks.items():
        supplemental = (enriched or {}).get(quest_id, {})
        rivals, _ = read_failed_by(supplemental, task)
        for rival in rivals:
            if rival != quest_id:
                direct[quest_id].add(rival)
                direct[rival].add(quest_id)
        required, alternatives, _ = read_prerequisite_groups(task, supplemental)
        parents = [edge.quest_id for edge in required if edge.statuses and edge.statuses <= COMPLETE]
        choices = [edge.quest_id for edge in alternatives if edge.statuses and edge.statuses <= COMPLETE]
        dependencies[quest_id] = (parents, choices if len(choices) == len(alternatives) else ())

    for quest_id in direct:
        paths[quest_id].add(quest_id)
    changed = True
    while changed:
        changed = False
        for quest_id, (parents, choices) in dependencies.items():
            branch = paths[quest_id]
            previous = len(branch)
            for parent in parents:
                branch.update(paths[parent])
            if choices:
                branch.update(set.intersection(*(paths[parent] for parent in choices)))
            changed |= len(branch) != previous
    return {quest_id: tuple(sorted({rival for parent in paths[quest_id] for rival in direct[parent]}))
            for quest_id in tasks}


def _hideout_needs(planner, profile, names, evidence, issues):
    if planner is None:
        issues.append(NeedIssue("hideout", "", "missing_hideout_catalog"))
        return
    for station_id, station in planner.stations.items():
        plan = planner.plan(station_id, profile.station_levels)
        upgrades = plan.remaining
        if upgrades is None:
            upgrades = [row for row in station["levels"] if row["level"] > station.get("minimum_level", 0)]
        previous_level = plan.current_level
        earlier_verify = False
        for upgrade in upgrades:
            level = upgrade["level"]
            steps = level - plan.current_level if plan.remaining is not None else None
            readiness = planner.evaluate(
                upgrade, profile.station_levels, profile.trader_levels,
                pmc_level=profile.level, skill_levels=profile.skill_levels, quest_statuses=profile.quest_statuses,
            )
            conditions = ()
            if steps is None:
                conditions = ("station_level_unverified",)
            elif previous_level != level - 1:
                conditions = ("intermediate_upgrade_missing",)
            if conditions:
                issues.append(NeedIssue("hideout", station_id, conditions[0], upgrade_level=level))
            # A gap in the catalog leaves every subsequent tier conditional.
            if previous_level == level - 1:
                previous_level = level
            availability = readiness.status
            blocked = readiness.blocked
            verify = readiness.verify
            if steps is None or conditions:
                availability = "verify"
                verify += (plan.level_issue or "An intermediate upgrade is missing from this snapshot.",)
            elif steps > 1:
                availability = "blocked"
                blocked += (f"Requires {planner.station_name(station_id)} level {level - 1}.",)
            source = NeedSource(
                "hideout", station_id, planner.station_name(station_id), profile.mode, evidence,
                availability, station_level=plan.current_level, upgrade_level=level, upgrade_steps=steps,
                blockers=blocked, verify=verify,
            )
            for message in readiness.verify:
                issues.append(NeedIssue("hideout", station_id, "hideout_requirement_to_verify",
                                        upgrade_level=level, detail=message))
            if earlier_verify:
                conditions += ("earlier_upgrade_unverified",)
            if readiness.verify:
                conditions += ("upgrade_requirements_unverified",)
                earlier_verify = True
            materials = defaultdict(list)
            for material in upgrade["items"]:
                item_id = _item_id(material.get("id"))
                if item_id:
                    materials[item_id].append(material)
                else:
                    issues.append(NeedIssue("hideout", station_id, "invalid_item_id", upgrade_level=level))
            for item_id, records in materials.items():
                material = records[0]
                quantity = _qty(material.get("count"))
                fir = _fir(material.get("found_in_raid"))
                uncertainty = []
                if len(records) > 1:
                    uncertainty.append("duplicate_hideout_material")
                    quantity = None
                    fir = None
                if quantity is None:
                    uncertainty.append("unknown_required_quantity")
                if fir is None:
                    uncertainty.append("unknown_fir")
                if material.get("attributes_to_verify"):
                    uncertainty.append("unknown_material_restriction")
                for code in uncertainty:
                    issues.append(NeedIssue("hideout", station_id, code, upgrade_level=level))
                yield ItemNeed(
                    item_id, _item_name(item_id, names, material.get("name")), "hideout_material",
                    source, quantity, quantity, fir, catalog_field="itemRequirements",
                    conditions=conditions, uncertainty=tuple(uncertainty),
                )


def calculate_needed_items(profile, tasks, *, hideout=None, item_names=None, enriched_by_id=None,
                           quest_evidence=None, hideout_evidence=None):
    """Evaluate one mode's loaded task list and HideoutPlanner without I/O.

    Build a fresh report after a catalog or profile change. Current and future
    totals describe compatible consumable costs, not inventory or guaranteed
    access. Inspect conditional sources separately before choosing a route.
    """
    if not valid_profile_mode(profile.mode):
        raise ValueError("Invalid game mode.")
    if hideout is not None and not isinstance(hideout, HideoutPlanner):
        raise TypeError("Expected a HideoutPlanner for the requested game mode.")
    tasks_by_id = {}
    duplicates = set()
    issues = []
    for task in tasks:
        quest_id = get_quest_id(task.get("id")) if isinstance(task, dict) else ""
        if not quest_id:
            issues.append(NeedIssue("quest", "", "missing_quest_id"))
            continue
        if quest_id in tasks_by_id and tasks_by_id[quest_id] != task:
            duplicates.add(quest_id)
            issues.append(NeedIssue("quest", quest_id, "conflicting_quest_records"))
        tasks_by_id[quest_id] = task
    for quest_id in duplicates:
        del tasks_by_id[quest_id]
    tasks = list(tasks_by_id.values())
    enriched = resolve_variant_requirements(tasks, enriched_by_id)
    evaluations = evaluate_quests(
        tasks, None, profile.level, profile.faction, enriched_by_id, profile.trader_levels,
        profile.story_flags, mode=profile.mode, tour_stage=profile.tour_stage,
        quest_statuses=profile.quest_statuses,
    )
    if enriched is not None:
        enriched = {key: value for key, value in enriched.items() if isinstance(value, dict)}
    rivals = _exclusive_paths(tasks_by_id, enriched)
    names = {key.lower(): value for key, value in (item_names or {}).items() if _valid_id(key)}
    by_item = defaultdict(list)
    for need in _quest_needs(tasks_by_id, evaluations, rivals, profile, names,
                             quest_evidence or f"cache/tasks_{profile.mode}.json", issues):
        by_item[need.item_id].append(need)
    for need in _hideout_needs(hideout, profile, names,
                               hideout_evidence or f"cache/item_hideout_requirements_{profile.mode}.json", issues):
        by_item[need.item_id].append(need)
    return NeededItemsReport(
        profile.mode, {key: tuple(rows) for key, rows in by_item.items()}, tuple(dict.fromkeys(issues)),
        evaluations, tasks_by_id, enriched,
        {quest_id for quest_id, status in profile.quest_statuses.items() if status == COMPLETED},
        profile, hideout, rivals,
    )
