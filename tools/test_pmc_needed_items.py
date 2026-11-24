"""Exercise item requirements against the real quest and Hideout models."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from app.models.pmc_hideout import HideoutPlanner
from app.models.pmc_needed_items import NeededItemsProfile, QuantityRange, calculate_needed_items
from app.models.quest_status import ACTIVE, COMPLETED, FAILED
from app.services.item_hideout_requirements import parse_hideout_requirements
from app.services.progress_manager import ProgressManager


ITEM = "a" * 24
OTHER_ITEM = "b" * 24
THIRD_ITEM = "c" * 24
STATION = "1" * 24
DEPENDENCY = "2" * 24


def objective(key, count=2, items=(ITEM,), *, fir=False, kind="giveItem", **fields):
    return {"id": key, "type": kind, "count": count, "items": list(items),
            "foundInRaid": fir, **fields}


def quest(quest_id, *objectives, **fields):
    return {"id": quest_id, "name": quest_id, "objectives": list(objectives), **fields}


def prerequisite(quest_id):
    return {"task": quest_id, "status": ["complete"]}


def failure(quest_id):
    return {**prerequisite(quest_id), "type": "taskStatus"}


def tier(level, count=0, *, fir=False, dependencies=(), **fields):
    return {
        "level": level, "stationLevelRequirements": list(dependencies),
        "traderRequirements": [], "skillRequirements": [],
        "itemRequirements": [{"item": ITEM, "count": count, "foundInRaid": fir}] if count else [],
        **fields,
    }


def planner(*levels):
    return HideoutPlanner(parse_hideout_requirements({
        "data": {
            STATION: {"name": "Generator", "levels": list(levels)},
            DEPENDENCY: {"name": "Security", "levels": [tier(1)]},
        },
    }))


class NeededItemsTests(TestCase):
    def test_aggregation_by_item_id_includes_quest_and_hideout_and_fir_subset(self):
        profile = NeededItemsProfile("regular", quest_statuses={"a": ACTIVE, "b": ACTIVE},
                                     objective_progress={"a": {"a1": 0}, "b": {"b1": 0}},
                                     station_levels={STATION: 0, DEPENDENCY: 1})
        report = calculate_needed_items(profile, [
            quest("a", objective("a1", 3, fir=True)),
            quest("b", objective("b1", 2, (ITEM.upper(),)), objective("b2", items=(OTHER_ITEM,))),
        ], hideout=planner(tier(1, 2)), item_names={ITEM: "Wire", OTHER_ITEM: "Wire"})
        item = report.for_item(ITEM.upper())
        self.assertEqual([row.source.source_id for row in item.sources], ["a", "b", STATION])
        self.assertEqual({row.item_name for row in item.sources}, {"Wire"})
        self.assertEqual(item.current.required.exact, 7)
        self.assertEqual(item.current.remaining.exact, 7)
        self.assertEqual(item.current.remaining_fir.exact, 3)
        self.assertEqual(len(report.for_item(OTHER_ITEM).sources), 1)

    def test_completed_failed_and_verified_partial_delivery(self):
        profile = NeededItemsProfile("regular",
                                     quest_statuses={"a": ACTIVE, "b": COMPLETED, "c": FAILED},
                                     objective_progress={"a": {"hand": 2, "already": 1}})
        item = calculate_needed_items(profile, [
            quest("a", objective("hand", 4, fir=True), objective("already", 1)),
            quest("b", objective("b1")), quest("c", objective("c1")),
        ]).for_item(ITEM)
        self.assertEqual(len(item.sources), 1)
        self.assertEqual(item.current.required.exact, 4)
        self.assertEqual(item.current.remaining.exact, 2)
        self.assertEqual(item.current.remaining_fir.exact, 2)

    def test_unrecorded_progress_and_unverified_fir_are_ranges(self):
        state = NeededItemsProfile("pve", quest_statuses={"a": ACTIVE})
        result = calculate_needed_items(state, [quest("a", objective("a", 3, fir=None))]).for_item(ITEM)
        self.assertEqual(result.current.required.exact, 3)
        self.assertEqual(result.current.remaining, QuantityRange(0, 3))
        self.assertEqual(result.current.remaining_fir, QuantityRange(0, 3))
        self.assertIsNone(result.sources[0].remaining)
        self.assertEqual(result.sources[0].confidence, "verify")

    def test_saved_acquisition_and_out_of_bounds_handover_are_not_deducted(self):
        state = NeededItemsProfile("regular", quest_statuses={"a": ACTIVE},
                                   objective_progress={"a": {"find": 3, "give": 4}})
        report = calculate_needed_items(state, [
            quest("a", objective("find", 3, kind="findItem"), objective("give", 3)),
        ])
        item = report.for_item(ITEM)
        self.assertIsNone(item.sources[0].remaining)
        self.assertEqual(item.current.remaining, QuantityRange(0, 3))
        self.assertIn("invalid_delivery_progress", {issue.code for issue in report.issues})

    def test_available_upcoming_verify_and_unlock_depth_use_real_evaluator(self):
        report = calculate_needed_items(NeededItemsProfile("regular", quest_statuses={"a": ACTIVE}), [
            quest("a", objective("a1")), quest("b", objective("b1")),
            quest("c", objective("c1"), taskRequirements=[prerequisite("b")]),
            quest("d", objective("d1"), requiredPrestige=1),
            quest("e", objective("e1"), factionName="BEAR"),
        ])
        item = report.for_item(ITEM)
        self.assertEqual({row.source.name: row.source.availability for row in item.sources},
                         {"a": "active", "b": "potentially_available", "c": "upcoming", "d": "needs_review"})
        self.assertEqual(report.quest_unlock_depth("c"), 1)
        self.assertEqual(item.future.remaining.exact, 4)
        self.assertEqual([row.source.name for row in item.conditional_consumables], ["d"])

    def test_only_inventory_consumption_is_additive(self):
        report = calculate_needed_items(NeededItemsProfile("regular"), [
            quest("a", objective("find", 2, kind="findItem"), objective("give", 2),
                  {"id": "shoot", "type": "shoot", "count": 12, "wearing": [[{"id": ITEM}]]},
                  {"id": "use", "type": "useItem", "count": 8, "useAny": [ITEM]},
                  {"id": "build", "type": "buildWeapon", "count": 1, "item": ITEM},
                  {"id": "visit", "type": "visit", "notWearing": [{"id": OTHER_ITEM}]}),
        ])
        item = report.for_item(ITEM)
        self.assertEqual([row.kind for row in item.sources],
                         ["acquisition", "handover", "equipment", "use", "assembly"])
        self.assertEqual(item.future.required.exact, 2)
        equipment, use = item.sources[2:4]
        self.assertIsNone(equipment.required)
        self.assertIsNone(use.required)
        self.assertEqual(use.objective_action_count, 8)
        self.assertEqual(report.for_item(OTHER_ITEM).sources, ())

    def test_alternative_pool_has_one_required_and_remaining_amount(self):
        state = NeededItemsProfile("regular", quest_statuses={"a": ACTIVE},
                                   objective_progress={"a": {"give": 2}})
        report = calculate_needed_items(state, [
            quest("a", objective("give", 5, (ITEM, OTHER_ITEM, ITEM), fir=True)),
        ])
        first = report.for_item(ITEM)
        second = report.for_item(OTHER_ITEM)
        for item in (first, second):
            row, = item.conditional_consumables
            self.assertEqual(row.choices, ((ITEM,), (OTHER_ITEM,)))
            self.assertEqual((row.required, row.remaining), (5, 3))
            self.assertEqual(item.current.remaining.exact, 0)
        self.assertEqual(first.sources[0].choice_id, second.sources[0].choice_id)

    def test_or_equipment_sets_keep_and_inside_each_variant(self):
        report = calculate_needed_items(NeededItemsProfile("regular"), [
            quest("a", {"id": "kill", "type": "shoot", "usingWeaponMods": [
                [ITEM, OTHER_ITEM], [THIRD_ITEM],
            ]}),
        ])
        for item_id in (ITEM, OTHER_ITEM, THIRD_ITEM):
            need, = report.for_item(item_id).sources
            self.assertEqual(need.choices, ((ITEM, OTHER_ITEM), (THIRD_ITEM,)))
            self.assertIsNone(need.required)

    def test_exclusive_paths_remain_conditional_but_normal_or_is_not_exclusivity(self):
        tasks = [
            quest("left", objective("a", 2), failConditions=[failure("right")]),
            quest("right", objective("b", 3)),
            quest("after_left", objective("c", 5), taskRequirements=[prerequisite("left")]),
            quest("independent", objective("d", 7)),
            quest("after_either", objective("e", 11),
                  taskRequirements=[prerequisite("left"), prerequisite("right")]),
        ]
        enriched = {q["id"]: {} for q in tasks}
        enriched["after_either"] = {"requiresAnyOf": ["left", "right"]}
        state = NeededItemsProfile("pve")
        item = calculate_needed_items(state, tasks, enriched_by_id=enriched).for_item(ITEM)
        self.assertEqual(item.future.required.exact, 18)
        self.assertEqual({row.source.source_id for row in item.conditional_consumables},
                         {"left", "right", "after_left"})
        descendant = next(row for row in item.sources if row.source.source_id == "after_left")
        self.assertEqual(descendant.source.exclusive_with, ("right",))

    def test_hideout_excludes_built_tiers_and_updates_lock_on_reversal(self):
        hideout = planner(tier(1, 9), tier(2, 2, fir=True,
                          dependencies=[{"station": DEPENDENCY, "level": 1}]), tier(3, 4))
        for dependency_level, availability in ((1, "met"), (0, "blocked"), (1, "met")):
            state = NeededItemsProfile("regular", station_levels={STATION: 1, DEPENDENCY: dependency_level})
            item = calculate_needed_items(state, [], hideout=hideout).for_item(ITEM)
            self.assertEqual([row.source.upgrade_level for row in item.sources], [2, 3])
            self.assertEqual([row.source.upgrade_steps for row in item.sources], [1, 2])
            self.assertEqual(item.sources[0].source.availability, availability)
            self.assertEqual(item.sources[1].source.availability, "blocked")
            self.assertEqual(item.current.required.exact, 2 if dependency_level else 0)
            self.assertEqual(item.future.required.exact, 4 if dependency_level else 6)
        state = NeededItemsProfile("regular", station_levels={STATION: 3})
        self.assertEqual(calculate_needed_items(state, [], hideout=hideout).for_item(ITEM).sources, ())

    def test_hideout_trader_and_skill_gates_are_applied_before_current_total(self):
        hideout = planner(tier(1, 2, traderRequirements=[{"trader": "Mechanic", "level": 2}],
                              skillRequirements=[{"skill": "Strength", "level": 2}]))
        for loyalty, skill, availability in ((2, 2, "met"), (1, 2, "blocked"), (2, 1, "blocked")):
            with self.subTest(loyalty=loyalty, skill=skill):
                state = NeededItemsProfile("regular", trader_levels={"Mechanic": loyalty},
                                           skill_levels={"Strength": skill}, station_levels={STATION: 0})
                item = calculate_needed_items(state, [], hideout=hideout).for_item(ITEM)
                self.assertEqual(item.sources[0].source.availability, availability)
                self.assertEqual(item.current.required.exact, 2 if availability == "met" else 0)

    def test_not_recorded_station_and_unknown_gates_are_conditional(self):
        hideout = planner(tier(1, 2, dependencies=[{"station": DEPENDENCY, "level": 1}]), tier(2, 4))
        item = calculate_needed_items(NeededItemsProfile("pve"), [], hideout=hideout).for_item(ITEM)
        self.assertEqual(item.current.required.exact, 0)
        self.assertEqual(item.future.required.exact, 0)
        first, second = item.conditional_consumables
        self.assertIsNone(first.source.station_level)
        self.assertIsNone(first.source.upgrade_steps)
        self.assertIn("station_level_unverified", first.conditions)
        self.assertEqual(first.source.availability, "verify")
        self.assertIn("earlier_upgrade_unverified", second.conditions)

    def test_catalog_gap_does_not_get_resolved_by_later_published_tier(self):
        hideout = planner(tier(1, 1), tier(3, 3), tier(4, 4))
        state = NeededItemsProfile("regular", station_levels={STATION: 0})
        item = calculate_needed_items(state, [], hideout=hideout).for_item(ITEM)
        self.assertEqual(item.current.required.exact, 1)
        self.assertEqual([row.source.upgrade_level for row in item.conditional_consumables], [3, 4])

    def test_colliding_progress_keys_and_duplicate_objective_are_not_summed_blindly(self):
        duplicate = objective("Hand over the items", 2)
        state = NeededItemsProfile("regular", quest_statuses={"a": ACTIVE},
                                   objective_progress={"a": {"Hand over the items": 2}})
        report = calculate_needed_items(state, [
            quest("a", duplicate, dict(duplicate),
                  objective("Hand over the items", 5, (OTHER_ITEM,)), objective("genuine", 3)),
        ])
        first, second = report.for_item(ITEM).sources
        self.assertIsNone(first.remaining)
        self.assertIn("ambiguous_duplicate_item", first.conditions)
        self.assertIsNone(report.for_item(OTHER_ITEM).sources[0].remaining)
        self.assertEqual(second.required, 3)
        self.assertIn("duplicate_objective", {issue.code for issue in report.issues})

    def test_conflicting_records_invalid_counts_and_missing_objectives(self):
        report = calculate_needed_items(NeededItemsProfile("regular"), [
            quest("a", objective("a", 3)), quest("a", objective("a", 4)),
            quest("b", objective("b", True)), quest("c", objectives=None),
        ])
        item = report.for_item(ITEM)
        self.assertEqual(item.sources[0].item_name, f"Item {ITEM}")
        self.assertEqual(item.future.required, QuantityRange(0, None))
        self.assertTrue({"conflicting_quest_records", "unknown_required_quantity", "missing_objectives"}
                        <= {issue.code for issue in report.issues})

    def test_duplicate_hideout_material_carries_no_invented_total(self):
        hideout = planner(tier(1, itemRequirements=[
            {"item": ITEM, "count": 1, "foundInRaid": False},
            {"item": ITEM, "count": 3, "foundInRaid": True},
        ]))
        state = NeededItemsProfile("regular", station_levels={STATION: 0})
        item = calculate_needed_items(state, [], hideout=hideout).for_item(ITEM)
        self.assertEqual(item.current.required, QuantityRange(0, None))
        self.assertIsNone(item.sources[0].found_in_raid)
        self.assertIn("duplicate_hideout_material", item.sources[0].uncertainty)

    def test_mode_specific_sqlite_snapshot_does_not_write_and_reads_saved_zero(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "progress.db"
            progress = ProgressManager(path)
            progress.set_quest_status("regular", "a", ACTIVE)
            progress.set_quest_status("pve", "a", ACTIVE)
            progress.set_objective_progress("regular", "a", "hand", 0)
            progress.set_objective_progress("pve", "a", "hand", 1)
            progress.set_hideout_level("regular", STATION, 1)
            progress.set_hideout_level("pve", STATION, 0)
            saved = path.read_bytes()
            for mode, expected in (("regular", 2), ("pve", 3)):
                with self.subTest(mode=mode):
                    state = NeededItemsProfile.from_progress(progress, mode)
                    tasks = [quest("a", objective("hand"))]
                    result = calculate_needed_items(state, tasks, hideout=planner(tier(1, 2))).for_item(ITEM)
                    self.assertEqual(result.current.remaining.exact, expected)
                    self.assertEqual({row.source.mode for row in result.sources}, {mode})
            self.assertEqual(path.read_bytes(), saved)
