"""Promotion modifies an existing delivery source without changing its timing."""

from unittest import TestCase

from app.models.pmc_item_priorities import prioritize_item_needs
from app.models.pmc_main_goals import CampaignObservations, MainGoalsObservations, MainGoalsSelection
from app.models.pmc_needed_items import NeededItemsProfile, calculate_needed_items
from app.models.quest_status import ACTIVE, COMPLETED
from tools.test_pmc_main_goals import (
    BITCOIN, COLLECTOR, ESCAPE, KAPPA, POCKETS, POCKET_QUESTS, collector_tasks, pockets_tasks,
)


def track(*goals, mode="regular", **facts):
    return MainGoalsSelection(frozenset(goals), MainGoalsObservations(mode, **facts))


def make_report(tasks, mode="regular", statuses=None, delivery=None, level=42):
    profile = NeededItemsProfile(
        mode, level=level, trader_levels={"Fence": 1, "Ragman": 4, "Mechanic": 4, "Jaeger": 4, "Skier": 4,
                                        "Therapist": 4},
        quest_statuses=statuses or {}, objective_progress=delivery or {},
    )
    return calculate_needed_items(profile, tasks)


class TrackedGoalPrioritiesTests(TestCase):
    def test_kappa_promotes_p3_and_p4_without_changing_base_route(self):
        for depth, base in ((2, 3), (4, 4)):
            with self.subTest(depth=depth):
                rows = collector_tasks()
                for index in range(depth):
                    requirements = [{"task": f"step-{index - 1}", "status": ["complete"]}] if index else []
                    rows.append({"id": f"step-{index}", "name": f"Step {index}", "trader": "Fence",
                                 "taskRequirements": requirements})
                rows[0]["taskRequirements"] = [{"task": f"step-{depth - 1}", "status": ["complete"]}]
                report = make_report(rows)
                item_id = rows[0]["objectives"][0]["items"][0]
                original = prioritize_item_needs(report)
                promoted = prioritize_item_needs(report, goal_selection=track(KAPPA))
                restored = prioritize_item_needs(report, goal_selection=track())
                self.assertEqual(original, restored)
                source, = promoted[item_id].sources
                self.assertEqual((original[item_id].priority, source.priority, source.base_priority), (base, 2, base))
                self.assertEqual(source.tracked_goals, ("Kappa Container",))
                self.assertEqual(promoted[item_id].for_priority(1).remaining.exact, 0)
                self.assertEqual(promoted[item_id].known.remaining_fir.exact, 1)
                self.assertEqual(len(promoted[item_id].sources), 1)

    def test_kappa_verified_items_get_p2_even_when_start_conditions_are_unknown(self):
        rows = collector_tasks()
        rows[0]["otherRequirements"] = [{"type": "unverified_start_gate"}]
        report = make_report(rows, level=1)
        base = prioritize_item_needs(report)
        plans = prioritize_item_needs(report, goal_selection=track(KAPPA))
        self.assertEqual(len(plans), 44)
        self.assertTrue(all(row.priority == 2 and row.known.remaining_fir.exact == 1 for row in plans.values()))
        self.assertTrue(all(row.priority is None for row in base.values()))

    def test_p1_is_preserved_and_unrecorded_active_deliveries_stay_unknown(self):
        rows = collector_tasks()
        items = rows[0]["objectives"]
        items[0]["count"] = 3
        first, unknown = [row["items"][0] for row in items[:2]]
        report = make_report(rows, statuses={COLLECTOR: ACTIVE}, delivery={COLLECTOR: {"collector-1": 1}})
        plans = prioritize_item_needs(report, goal_selection=track(KAPPA))
        self.assertEqual((plans[first].priority, plans[first].tracked_goals), (1, ()))
        self.assertEqual(plans[first].for_priority(1).remaining_fir.exact, 2)
        self.assertIsNone(plans[unknown].priority)
        completed = make_report(rows, statuses={COLLECTOR: COMPLETED})
        self.assertEqual(prioritize_item_needs(completed, goal_selection=track(KAPPA)), {})

    def test_published_quantity_and_recorded_deliveries_are_not_replaced_by_one(self):
        rows = collector_tasks()
        rows[0]["objectives"][0]["count"] = 3
        first, delivered = [row["items"][0] for row in rows[0]["objectives"][:2]]
        report = make_report(rows, level=1, delivery={COLLECTOR: {"collector-1": 1, "collector-2": 1}})
        plans = prioritize_item_needs(report, goal_selection=track(KAPPA))
        self.assertEqual((plans[first].known.required_fir.exact, plans[first].known.remaining_fir.exact), (3, 2))
        self.assertNotIn(delivered, plans)

    def test_pockets_owns_no_goal_influence_after_expansion_or_turn_in(self):
        rows = pockets_tasks()
        report = make_report(rows, level=1)
        original = prioritize_item_needs(report)
        boosted = prioritize_item_needs(report, goal_selection=track(POCKETS))
        self.assertEqual(boosted[BITCOIN].priority, 2)
        self.assertEqual(boosted[BITCOIN].known.remaining.exact, 15)
        self.assertEqual(boosted[BITCOIN].known.remaining_fir.exact, 0)
        self.assertEqual(prioritize_item_needs(report, goal_selection=track(POCKETS, expanded_pockets=True)), original)
        complete = make_report(rows, statuses={POCKET_QUESTS[-1]: COMPLETED})
        self.assertNotIn(BITCOIN, prioritize_item_needs(complete, goal_selection=track(POCKETS)))

    def test_two_goals_add_only_independent_deliveries_for_one_shared_item(self):
        rows = collector_tasks()
        rows[0]["objectives"][0]["items"] = [BITCOIN]
        rows.extend(pockets_tasks())
        report = make_report(rows, level=1)
        item = prioritize_item_needs(report, goal_selection=track(KAPPA, POCKETS))[BITCOIN]
        self.assertEqual(len(item.sources), 2)
        self.assertEqual(set(item.tracked_goals), {"Kappa Container", "Bigger Pockets"})
        self.assertEqual((item.known.remaining.exact, item.known.remaining_fir.exact), (16, 1))

    def test_optional_alternative_duplicate_and_fir_unknown_rows_are_not_promoted(self):
        rows = collector_tasks()
        objectives = rows[0]["objectives"]
        objectives[0]["optional"] = True
        objectives[1]["items"].append("f" * 24)
        objectives[2]["foundInRaid"] = None
        objectives.append(dict(objectives[3]))
        report = make_report(rows, level=1)
        plans = prioritize_item_needs(report, goal_selection=track(KAPPA))
        for row in objectives[:4]:
            for item_id in row["items"]:
                self.assertFalse(plans[item_id].tracked_goals)

    def test_escape_alternatives_foreign_modes_and_cold_cache_do_not_promote(self):
        regular = make_report(collector_tasks())
        pve = make_report(collector_tasks(), mode="pve")
        for ending in ("survivor", "savior", "debtor", "fallen"):
            facts = track(ESCAPE, campaign=CampaignObservations(target_ending=ending))
            self.assertEqual(prioritize_item_needs(regular, goal_selection=facts), prioritize_item_needs(regular))
        self.assertEqual(prioritize_item_needs(pve, goal_selection=track(KAPPA)), prioritize_item_needs(pve))
        self.assertEqual(prioritize_item_needs(make_report([]), goal_selection=track(KAPPA, POCKETS)), {})
