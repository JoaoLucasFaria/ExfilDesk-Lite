"""Regression coverage for conservative source ranking and quantity buckets."""

from hashlib import sha256
from unittest import TestCase

from app.models.pmc_item_inventory import ItemInventory, item_shortage
from app.models.pmc_item_priorities import prioritize_item_needs
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.models.pmc_item_verification import primary_reason
from app.models.quest_status import ACTIVE, COMPLETED, FAILED
from app.models.pmc_hideout import HideoutPlanner
from app.services.item_hideout_requirements import ItemHideoutRequirements
from app.services.pmc_enriched import load_requirements
from tools.audit_pmc_counters import ROOT, load_catalog
from tools.audit_pmc_item_priorities import HOSE, profiles
from tools.test_pmc_needed_items import (
    DEPENDENCY, ITEM, OTHER_ITEM, STATION, THIRD_ITEM, failure, objective, planner, prerequisite, quest, tier,
)


def plan(tasks, *, state=None, hideout=None, enriched=None):
    return prioritize_item_needs(calculate_needed_items(
        state or NeededItemsProfile("regular"), tasks, hideout=hideout, enriched_by_id=enriched,
    ))


class ItemPriorityTests(TestCase):
    def test_quest_priority_by_confirmed_distance_and_quantity(self):
        tasks = [quest("q0", objective("done", 3, fir=True))]
        for i in range(1, 6):
            item_id = ITEM if i == 2 else f"{i:024x}"
            tasks.append(quest(f"q{i}", objective(f"deliver{i}", 1 + i, (item_id,)),
                               taskRequirements=[prerequisite(f"q{i-1}")]))
        profile = NeededItemsProfile("regular", quest_statuses={"q0": ACTIVE},
                                     objective_progress={"q0": {"done": 2}})
        results = plan(tasks, state=profile)
        current = results[ITEM]
        self.assertEqual(current.priority, 1)
        self.assertEqual([row.priority for row in current.sources], [1, 3])
        self.assertEqual(current.for_priority(1).remaining.exact, 1)
        self.assertEqual(current.for_priority(3).remaining.exact, 3)
        self.assertEqual(current.known.remaining.exact, 4)
        self.assertEqual(current.known.remaining_fir.exact, 1)
        counts = ItemInventory(2, 1)
        self.assertEqual(item_shortage(counts, current.for_priority(1)).units, 0)
        self.assertEqual(item_shortage(counts, current.known).units, 2)
        self.assertEqual(results[f"{1:024x}"].priority, 2)
        self.assertEqual(results[f"{4:024x}"].priority, 4)
        completed = plan(tasks, state=NeededItemsProfile("regular", quest_statuses={"q0": COMPLETED}))
        self.assertEqual(completed[ITEM].priority, 2)
        self.assertEqual(completed[ITEM].known.remaining.exact, 3)

    def test_quest_blockers_or_cycle_require_a_verified_outlet(self):
        tasks = [
            quest("ready"),
            quest("p2", objective("one", 1, (ITEM,))),
            quest("self_loop", taskRequirements=[prerequisite("self_loop")]),
            quest("either", objective("two", 1, (OTHER_ITEM,)),
                  taskRequirements=[prerequisite("self_loop"), prerequisite("ready")]),
            quest("gated", objective("three", 1, (THIRD_ITEM,)), minPlayerLevel=60,
                  taskRequirements=[prerequisite("ready")]),
        ]
        enriched = {row["id"]: {} for row in tasks}
        enriched["either"] = {"requiresAnyOf": ["self_loop", "ready"]}
        results = plan(tasks, enriched=enriched)
        self.assertEqual(results[ITEM].priority, 2)
        self.assertEqual(results[OTHER_ITEM].sources[0].distance, 1)
        self.assertEqual(results[THIRD_ITEM].priority, 4)
        failed = plan(tasks, state=NeededItemsProfile("regular", quest_statuses={"ready": FAILED}), enriched=enriched)
        self.assertIsNone(failed[OTHER_ITEM].priority)

    def test_recorded_pmc_level_is_shared_across_route_and_unrecorded_is_neutral(self):
        tasks = [
            quest("lower", minPlayerLevel=11),
            quest("upper", objective("upper"), minPlayerLevel=12, taskRequirements=[prerequisite("lower")]),
            quest("near", objective("near", items=(OTHER_ITEM,)), minPlayerLevel=11),
            quest("trader", objective("trader", items=(THIRD_ITEM,)), trader="Prapor", minPlayerLevel=11),
        ]
        recorded = plan(tasks, state=NeededItemsProfile("regular", level=10))
        self.assertEqual(recorded[ITEM].sources[0].distance, 2)
        self.assertEqual(recorded[ITEM].priority, 3)
        self.assertEqual(recorded[OTHER_ITEM].priority, 2)
        self.assertIsNone(recorded[THIRD_ITEM].priority)
        self.assertIn("trader", recorded[THIRD_ITEM].verification_reasons)
        absent = plan(tasks, state=NeededItemsProfile("regular", level=10, level_recorded=False))
        self.assertIsNone(absent[ITEM].priority)
        self.assertEqual(primary_reason(absent[ITEM].verification_reasons), "profile")

    def test_verified_tour_stage_projects_only_from_recorded_state(self):
        supplier = "596b36c586f77450d6045ad2"
        task = quest(supplier, objective("give"))
        for tour, expected in ((None, None), (0, 4), (2, 3), (4, 2), (5, 2)):
            with self.subTest(tour=tour):
                result = plan([task], state=NeededItemsProfile("regular", tour_stage=tour))[ITEM]
                self.assertEqual(result.priority, expected)
                if tour is None:
                    self.assertEqual(result.verification_reasons, {"story"})

    def test_verification_reasons_are_specific_and_consumable_cause_wins_over_context(self):
        rows = plan([
            quest("unknown-trader", objective("delivery"), trader="Prapor"),
            quest("read-context", objective("found", kind="findItem")),
            quest("equipment", {"id": "shoot", "type": "shoot", "usingWeapon": [ITEM, OTHER_ITEM]}),
        ])
        self.assertEqual(rows[ITEM].verification_reasons, {"trader", "context", "reusable"})
        self.assertEqual(primary_reason(rows[ITEM].verification_reasons), "trader")
        self.assertEqual(rows[OTHER_ITEM].verification_reasons, {"reusable"})

    def test_parallel_missing_quests_count_as_distinct_prerequisites(self):
        results = plan([
            quest("a"), quest("b"),
            quest("gate", objective("give"), taskRequirements=[prerequisite("a"), prerequisite("b")]),
        ])
        self.assertEqual(results[ITEM].priority, 3)
        self.assertEqual(results[ITEM].sources[0].distance, 2)

    def test_route_does_not_require_a_quest_to_stay_active_after_completion(self):
        state = NeededItemsProfile("regular", quest_statuses={"active": ACTIVE})
        result = plan([
            quest("active"),
            quest("after", taskRequirements=[prerequisite("active")]),
            quest("contradiction", objective("give"), taskRequirements=[
                prerequisite("after"), {"task": "active", "status": ["active"]},
            ]),
        ], state=state)[ITEM]
        self.assertIsNone(result.priority)

    def test_hideout_reclassifies_after_upgrade_on_published_path(self):
        hideout = planner(tier(1, 3, dependencies=[{"station": DEPENDENCY, "level": 1}]),
                          tier(2, 5), tier(3, 7), tier(4, 9), tier(5, 11))
        state = NeededItemsProfile("regular", station_levels={STATION: 0, DEPENDENCY: 0})
        results = plan([], hideout=hideout, state=state)[ITEM]
        self.assertEqual([source.priority for source in results.sources], [2, 3, 3, 4, 4])
        unlocked = plan([], hideout=hideout, state=NeededItemsProfile(
            "regular", station_levels={STATION: 0, DEPENDENCY: 1}))[ITEM]
        self.assertEqual([source.priority for source in unlocked.sources], [1, 2, 3, 3, 4])
        recorded = plan([], hideout=hideout, state=NeededItemsProfile(
            "regular", station_levels={STATION: 1, DEPENDENCY: 1}))[ITEM]
        self.assertEqual(recorded.for_priority(1).remaining.exact, 5)
        self.assertEqual(recorded.known.remaining.exact, 32)

    def test_hideout_unknown_missing_tiers_and_single_verified_ll(self):
        trader = [{"trader": "Mechanic", "level": 2}]
        hideout = planner(tier(1, 2, traderRequirements=trader), tier(3, 4))
        for level, traders, expected in ((None, {"Mechanic": 2}, [None, None]),
                                         (0, {}, [None, None]),
                                         (0, {"Mechanic": 1}, [2, None]),
                                         (0, {"Mechanic": 2}, [1, None])):
            with self.subTest(level=level, traders=traders):
                recorded = {STATION: level} if level is not None else {}
                state = NeededItemsProfile("regular", station_levels=recorded, trader_levels=traders)
                actual = plan([], state=state, hideout=hideout)[ITEM]
                self.assertEqual([source.priority for source in actual.sources], expected)

    def test_hideout_milestone_cannot_invalidate_later_exact_gate(self):
        workstation = planner(
            tier(1, 2, traderRequirements=[{"trader": "Mechanic", "level": 2}]),
            tier(2, 4, traderRequirements=[{"trader": "Mechanic", "requirementType": "level",
                                          "compareMethod": "==", "value": 1}]),
        )
        state = NeededItemsProfile("regular", station_levels={STATION: 0}, trader_levels={"Mechanic": 1})
        actual = plan([], state=state, hideout=workstation)[ITEM]
        self.assertEqual([source.priority for source in actual.sources], [2, None])

    def test_exclusions_are_neutral_even_with_one_verified_source_for_same_item(self):
        profile = NeededItemsProfile("pve", quest_statuses={"ambiguous": ACTIVE, "failed": FAILED},
                                     objective_progress={"ambiguous": {"duplicate": 3}})
        actual = plan([
            quest("pool", objective("pool", 5, (ITEM, OTHER_ITEM))),
            quest("left", objective("a", 4), failConditions=[failure("right")]),
            quest("right", objective("b", 4)),
            quest("ambiguous", objective("duplicate", 3), objective("duplicate", 4, (OTHER_ITEM,))),
            quest("real", objective("give", 2)),
            quest("failed", objective("give", 8, (THIRD_ITEM,))),
            quest("loadout", {"id": "shoot", "type": "shoot", "usingWeapon": [ITEM]}),
        ], state=profile)
        item = actual[ITEM]
        self.assertEqual(item.priority, 2)
        self.assertEqual(item.known.remaining.exact, 2)
        self.assertEqual(sum(source.priority is None for source in item.sources), 5)
        self.assertIsNone(actual[OTHER_ITEM].priority)
        self.assertNotIn(THIRD_ITEM, actual)

    def test_hose_audit_profiles_keep_original_quantities(self):
        cache = ROOT / "cache"
        snapshots = {
            "tasks_regular.json": "da8c8cf8200942de73945a8764d6869aa7ddb8190bb3447b612fb12f2886949c",
            "item_hideout_requirements_regular.json": "fe4a79085ecc3c6b98af03aae2c1a87ac3eab3e694b4426134500e33f814604f",
            "pmc_requirements.json": "bd03b33ff0d13312bb0ed4c93cbc19a1ea03940574527c925c6a0bee5cf1983a",
        }
        for file, digest in snapshots.items():
            snapshot = cache / file
            if not snapshot.is_file() or sha256(snapshot.read_bytes()).hexdigest() != digest:
                self.skipTest(f"The audit snapshot {file} was replaced or is absent.")
        tasks = load_catalog("regular")
        hideout = HideoutPlanner(ItemHideoutRequirements(None, cache).stations("regular"))
        supplements = load_requirements()
        cases = profiles("regular", hideout, tasks, supplements)
        for name, expected in (("only_hideout_initialized", [4, 0, 6, 4]),
                               ("screenshot_candidate", [4, 0, 6, 6]),
                               ("historical_33", [4, 1, 12, 16])):
            with self.subTest(profile=name):
                actual = plan(tasks, state=cases[name], hideout=hideout, enriched=supplements)[HOSE]
                self.assertEqual([bucket.remaining.exact for bucket in actual.totals], expected)
                self.assertEqual(actual.known.remaining.exact, sum(expected))
