import unittest
from dataclasses import replace
from unittest.mock import patch

from app.models import pmc_main_goals
from app.models.pmc_item_inventory import ItemInventory
from app.models.pmc_main_goals import (
    CampaignObservations, GoalState as State, MainGoalsEvaluator, MainGoalsObservations,
)
from app.models.pmc_needed_items import NeededItemsProfile
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF
from app.models.pmc_visibility import TOUR_STAGES
from app.models.quest_status import ACTIVE, COMPLETED, FAILED, NOT_STARTED


POCKETS = "bigger_pockets"
KAPPA = "kappa_container"
ESCAPE = "escape_tarkov"
POCKET_QUESTS = (
    "6663149cfd5ca9577902e037", "6663149f1d3ec95634095e75", "666314a1920800278d0f6746",
    "666314a31cd52e3d040a2e76", "666314a50aa5c7436c00908a",
)
BITCOIN = "59faff1d86f7746c51718c9c"
COLLECTOR = "5c51aac186f77432ea65c552"
SHOOTER = "5c0bde0986f77479cf22c2f8"
SEW = "5ae4497b86f7744cf402ed00"
TARKOV_SHOOTER = "5bc480a686f7741af0342e29"
CHEMICAL_3 = "597a0e5786f77426d66c0636"
CHEMICAL_4 = "597a0f5686f774273b74f676"
BIG_CUSTOMER = "597a171586f77405ba6887d3"
POSTMAN = "596760e186f7741e11214d58"
LL4 = dict.fromkeys(("Prapor", "Therapist", "Skier", "Peacekeeper", "Mechanic", "Ragman", "Jaeger"), 4)
ENDING_IDS = ("survivor", "savior", "debtor", "fallen")


def objective(objective_id, item_id, quantity, fir):
    return {"id": objective_id, "type": "giveItem", "items": [item_id],
            "description": objective_id, "count": quantity, "foundInRaid": fir, "optional": False}


def pockets_tasks():
    names = ("The Invisible Hand", "Circulate", "Special Offer", "Combat Proven", "Old Patterns")
    rows = []
    for index, (qid, name) in enumerate(zip(POCKET_QUESTS, names)):
        tasks = [{"task": POCKET_QUESTS[index - 1], "status": ["complete"]}] if index else []
        levels = [{"trader": "Ragman", "requirementType": "level", "compareMethod": ">=", "value": 4}]
        rows.append({"id": qid, "name": name, "trader": "Ragman", "minPlayerLevel": 42,
                     "taskRequirements": tasks, "traderRequirements": [] if index else levels})
    rows[-1]["objectives"] = [objective("bitcoin-hand-in", BITCOIN, 15, False)]
    return rows


def collector_tasks():
    return [
        {"id": COLLECTOR, "name": "Collector", "trader": "Fence", "minPlayerLevel": 42,
         "objectives": [objective(f"collector-{i}", f"{i:024x}", 1, True) for i in range(1, 45)]},
        {"id": SHOOTER, "name": "Shooter Born in Heaven", "trader": "Mechanic",
         "otherRequirements": [{"type": "globalVariable", "variableId": "6a3d1c0990e9ffe15463e961",
                                "compareMethod": ">=", "value": 1}]},
        {"id": SEW, "name": "Sew it Good - Part 2", "trader": "Ragman"},
        {"id": TARKOV_SHOOTER, "name": "The Tarkov Shooter - Part 4", "trader": "Jaeger"},
        {"id": CHEMICAL_3, "name": "Chemical - Part 3", "trader": "Skier"},
        {"id": CHEMICAL_4, "name": "Chemical - Part 4", "trader": "Skier",
         "failConditions": [{"type": "taskStatus", "task": BIG_CUSTOMER, "status": ["complete"]}]},
        {"id": POSTMAN, "name": "Postman Pat - Part 2", "trader": "Therapist"},
    ]


def only(goal_id, profile=None, rows=(), **kwargs):
    profile = profile or NeededItemsProfile("regular")
    return MainGoalsEvaluator(profile.mode, rows).evaluate(profile, goals=(goal_id,), **kwargs)[0]


def item_by_id(items, item_id):
    return next(item for item in items if item.id == item_id)


class BiggerPocketsTests(unittest.TestCase):
    def setUp(self):
        self.rows = pockets_tasks()
        self.profile = NeededItemsProfile("regular", level=42, trader_levels={"Ragman": 4})

    def test_all_quests_pending_with_known_blockers(self):
        profile = NeededItemsProfile("regular", level=1, trader_levels={"Ragman": 1})
        result = only(POCKETS, profile, self.rows)
        self.assertEqual(result.state, State.BLOCKED)
        self.assertEqual([row.quest_id for row in result.stages], list(POCKET_QUESTS))
        self.assertTrue(all(row.recorded_status == NOT_STARTED for row in result.stages))
        self.assertTrue(any("Requires level 42" in row for row in result.stages[0].reasons))
        self.assertTrue(any("Ragman LL4" in row for row in result.stages[0].reasons))
        self.assertEqual((result.subtotals[0].met, result.subtotals[0].total), (0, 5))
        self.assertIsNone(result.completion.observed)

    def test_existing_evaluator_unlocks_next_quest_and_reversal_blocks_it(self):
        evaluator = MainGoalsEvaluator(self.profile.mode, self.rows)
        for statuses, ready in (({}, POCKET_QUESTS[0]), ({POCKET_QUESTS[0]: COMPLETED}, POCKET_QUESTS[1]),
                                ({POCKET_QUESTS[0]: NOT_STARTED}, POCKET_QUESTS[0])):
            with self.subTest(statuses=statuses):
                result, = evaluator.evaluate(replace(self.profile, quest_statuses=statuses), goals=(POCKETS,))
                action = result.actions[0]
                self.assertEqual((action.state, action.quest_id, action.can_open_quest), (State.AVAILABLE, ready, True))
                self.assertEqual(result.state, State.IN_PROGRESS)
                self.assertEqual(len({row.quest_id for row in result.actions}), len(result.actions))

    def test_active_and_failed_are_distinct_from_completion(self):
        for recorded, expected in ((ACTIVE, State.IN_PROGRESS), (FAILED, State.BLOCKED)):
            with self.subTest(recorded=recorded):
                profile = replace(self.profile, quest_statuses={POCKET_QUESTS[0]: recorded})
                result = only(POCKETS, profile, self.rows)
                first, second = result.stages[:2]
                self.assertEqual((first.state, second.state), (expected, State.BLOCKED))
                self.assertEqual(result.subtotals[0].met, 0)
                self.assertEqual(first.recorded_status, recorded)

    def test_available_old_patterns_does_not_prove_expanded_pockets(self):
        profile = replace(self.profile, quest_statuses=dict.fromkeys(POCKET_QUESTS[:-1], COMPLETED))
        result = only(POCKETS, profile, self.rows, inventory={BITCOIN: ItemInventory(15, 0)})
        self.assertEqual(result.actions[0].quest_id, POCKET_QUESTS[-1])
        self.assertEqual(result.actions[0].state, State.AVAILABLE)
        bitcoin, = result.hand_ins
        self.assertEqual((bitcoin.item_id, bitcoin.required, bitcoin.found_in_raid), (BITCOIN, 15, False))
        self.assertEqual((bitcoin.recorded_owned, bitcoin.recorded_fir, bitcoin.recorded_delivered), (15, 0, None))
        self.assertEqual(result.completion.state, State.UNKNOWN)

    def test_recorded_late_prerequisite_does_not_recommend_replaying_earlier_quests(self):
        profile = replace(self.profile, quest_statuses={POCKET_QUESTS[-2]: COMPLETED})
        result = only(POCKETS, profile, self.rows)
        self.assertEqual([action.quest_id for action in result.actions], [POCKET_QUESTS[-1]])
        self.assertEqual(result.actions[0].state, State.AVAILABLE)
        self.assertEqual(result.subtotals[0].met, 1)
        self.assertEqual(result.stages[0].recorded_status, NOT_STARTED)
        recorded = next(stage for stage in result.stages if stage.quest_id == POCKET_QUESTS[-2])
        self.assertEqual(recorded.state, State.COMPLETED)
        self.assertEqual(recorded.reasons, ())
        self.assertEqual(recorded.uncertainties, ())

    def test_completed_old_patterns_reports_quest_track_and_requests_reward_confirmation(self):
        profile = replace(self.profile, quest_statuses=dict.fromkeys(POCKET_QUESTS, COMPLETED))
        result = only(POCKETS, profile, self.rows)
        self.assertEqual(result.subtotals[0].met, 5)
        self.assertEqual(result.stages[-1].state, State.COMPLETED)
        self.assertEqual(result.state, State.VERIFY)
        self.assertEqual(result.actions[0].id, "confirm_pockets")
        self.assertIsNone(result.percentage)

    def test_expanded_pockets_completes_either_acquisition_route_without_inferred_quests(self):
        for statuses in ({}, dict.fromkeys(POCKET_QUESTS, COMPLETED)):
            with self.subTest(statuses=statuses):
                original = dict(statuses)
                profile = replace(self.profile, quest_statuses=statuses)
                result = only(POCKETS, profile, self.rows,
                              observations=MainGoalsObservations("regular", expanded_pockets=True))
                self.assertEqual(result.state, State.COMPLETED)
                self.assertIs(result.completion.observed, True)
                self.assertEqual(result.actions, ())
                self.assertEqual(result.subtotals[0].met, len(original))
                self.assertEqual(statuses, original)

    def test_missing_trader_data_and_unknown_conditions_cannot_start_a_quest(self):
        self.rows[0]["otherRequirements"] = [{"type": "unmappedCondition"}]
        result = only(POCKETS, self.profile, self.rows)
        self.assertEqual(result.stages[0].state, State.VERIFY)
        self.assertTrue(result.stages[0].uncertainties)
        self.assertNotIn(State.AVAILABLE, {action.state for action in result.actions})
        self.rows[0].pop("otherRequirements")
        unknown_level = replace(self.profile, level=42, level_recorded=False)
        self.assertEqual(only(POCKETS, unknown_level, self.rows).stages[0].state, State.VERIFY)

    def test_missing_supplemental_records_are_reported_by_the_existing_engine(self):
        evaluator = MainGoalsEvaluator("regular", self.rows, enriched_by_id={})
        result, = evaluator.evaluate(self.profile, goals=(POCKETS,))
        self.assertEqual(result.stages[0].state, State.VERIFY)
        self.assertIn("Quest not found in supplemental source", result.stages[0].uncertainties)

    def test_cache_is_optional_and_bitcoin_snapshot_remains_labeled(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("Network access")):
            result = only(POCKETS)
        self.assertEqual(result.state, State.UNKNOWN)
        self.assertFalse(result.actions[0].can_open_quest)
        self.assertEqual(result.hand_ins[0].evidence.confidence, "audited_snapshot")


class KappaTests(unittest.TestCase):
    def setUp(self):
        self.rows = collector_tasks()
        self.profile = NeededItemsProfile("regular", level=42, trader_levels={**LL4, "Fence": 4})

    def test_inventory_fir_and_deliveries_are_independent_of_completion(self):
        active = replace(self.profile, quest_statuses={COLLECTOR: ACTIVE},
                         objective_progress={COLLECTOR: {"collector-2": 1, "collector-3": 0}})
        inventory = {f"{1:024x}": ItemInventory(3, 2), f"{3:024x}": ItemInventory(1, 0)}
        result = only(KAPPA, active, self.rows, inventory=inventory)
        self.assertEqual(result.state, State.IN_PROGRESS)
        self.assertEqual(result.actions[0].quest_id, COLLECTOR)
        self.assertEqual(len({row.item_id for row in result.hand_ins}), 44)
        self.assertTrue(all(row.found_in_raid and row.required == 1 for row in result.hand_ins))
        self.assertEqual(result.hand_ins[0].recorded_fir, 2)
        self.assertIsNone(result.hand_ins[0].recorded_delivered)
        self.assertEqual(result.hand_ins[1].recorded_delivered, 1)
        self.assertIsNone(result.hand_ins[1].recorded_owned)
        self.assertEqual(result.hand_ins[2].recorded_delivered, 0)
        self.assertEqual(result.subtotals[-1].met, 1)
        self.assertEqual(result.subtotals[-1].total, 44)
        self.assertIsNone(result.percentage)

    def test_full_hand_ins_still_require_collector_completed(self):
        recorded = {f"collector-{i}": 1 for i in range(1, 45)}
        active = replace(self.profile, quest_statuses={COLLECTOR: ACTIVE}, objective_progress={COLLECTOR: recorded})
        result = only(KAPPA, active, self.rows)
        self.assertEqual(result.subtotals[-1].met, 44)
        self.assertNotEqual(result.state, State.COMPLETED)
        complete = replace(active, quest_statuses={COLLECTOR: COMPLETED})
        self.assertEqual(only(KAPPA, complete).state, State.COMPLETED)

    def test_disputed_level_postman_and_fence_are_separate_from_verified_counts(self):
        profile = replace(self.profile, level=41,
                          quest_statuses=dict.fromkeys((CHEMICAL_3, SHOOTER, SEW, TARKOV_SHOOTER), COMPLETED))
        result = only(KAPPA, profile, self.rows)
        self.assertEqual(result.state, State.VERIFY)
        self.assertEqual(item_by_id(result.unlock_checks, "collector_level").state, State.VERIFY)
        self.assertEqual(item_by_id(result.unlock_checks, POSTMAN).state, State.VERIFY)
        self.assertEqual(item_by_id(result.unlock_checks, "fence_reputation").state, State.UNKNOWN)
        self.assertEqual((result.subtotals[0].met, result.subtotals[0].total), (4, 4))
        self.assertEqual((result.subtotals[1].met, result.subtotals[1].total), (7, 7))
        self.assertFalse(any(action.quest_id == COLLECTOR and action.state == State.AVAILABLE
                             for action in result.actions))

    def test_explicit_fence_reputation_uses_the_audited_threshold(self):
        for reputation, expected in ((2.9, State.BLOCKED), (3.0, State.COMPLETED)):
            with self.subTest(reputation=reputation):
                facts = MainGoalsObservations("regular", fence_reputation=reputation)
                result = only(KAPPA, self.profile, self.rows, observations=facts)
                check = item_by_id(result.unlock_checks, "fence_reputation")
                self.assertEqual((check.state, check.observed), (expected, reputation))

    def test_pve_chemical_alternative_keeps_observations_and_disagreement(self):
        for status in (ACTIVE, COMPLETED, FAILED):
            with self.subTest(status=status):
                pve = replace(self.profile, mode="pve", quest_statuses={CHEMICAL_4: status, BIG_CUSTOMER: COMPLETED})
                result = only(KAPPA, pve, self.rows)
                check = item_by_id(result.unlock_checks, CHEMICAL_4)
                self.assertEqual(check.accepted_quest_statuses, ("complete", "failed"))
                self.assertEqual(check.matches_published_condition, status in (COMPLETED, FAILED))
                self.assertEqual((check.state, check.observed), (State.VERIFY, status))
                self.assertNotIn(CHEMICAL_3, {row.id for row in result.unlock_checks})
                self.assertEqual(result.subtotals[0].total, 3)
                self.assertTrue(item_by_id(result.stages, CHEMICAL_4).failure_triggers)
        regular = only(KAPPA, self.profile, self.rows)
        self.assertIn(CHEMICAL_3, {row.id for row in regular.unlock_checks})
        self.assertNotIn(CHEMICAL_4, {row.id for row in regular.unlock_checks})

    def test_rival_completion_does_not_record_chemical_failed(self):
        pve = replace(self.profile, mode="pve", quest_statuses={BIG_CUSTOMER: COMPLETED})
        check = item_by_id(only(KAPPA, pve, self.rows).unlock_checks, CHEMICAL_4)
        self.assertEqual(check.observed, NOT_STARTED)
        self.assertFalse(check.matches_published_condition)

    def test_unresolved_shooter_counter_stays_verify_at_mechanic_ll4(self):
        result = only(KAPPA, self.profile, self.rows)
        shooter = item_by_id(result.stages, SHOOTER)
        self.assertEqual(shooter.state, State.VERIFY)
        self.assertTrue(any("counter" in reason for reason in shooter.uncertainties))
        self.assertEqual(item_by_id(result.actions, SHOOTER).state, State.VERIFY)

    def test_changed_or_incomplete_catalog_cannot_offer_an_exact_fir_total(self):
        self.rows[0]["objectives"][-1]["foundInRaid"] = False
        result = only(KAPPA, self.profile, self.rows)
        self.assertEqual(len(result.hand_ins), 43)
        self.assertIsNone(result.subtotals[-1].total)
        self.assertIsNone(result.percentage)
        self.assertTrue(any(action.id == "verify_collector_items" for action in result.actions))


class EscapeTarkovTests(unittest.TestCase):
    def test_all_chapters_have_ids_and_optional_predecessors(self):
        result = only(ESCAPE)
        self.assertEqual(len({stage.id for stage in result.stages}), 10)
        self.assertEqual(len({stage.chapter_template_id for stage in result.stages}), 10)
        self.assertEqual(item_by_id(result.stages, "the-ticket").chapter_template_id, "68da33fe00868edcb6025ac4")
        self.assertEqual(item_by_id(result.stages, "falling-skies").requires_chapters, ("tour",))
        self.assertEqual(item_by_id(result.stages, "the-ticket").requires_chapters, ("falling-skies",))
        self.assertTrue(all(not stage.requires_chapters for stage in result.stages
                            if stage.id not in ("falling-skies", "the-ticket")))
        self.assertEqual(result.state, State.UNKNOWN)
        self.assertIsNone(result.percentage)

    def test_tour_and_boreas_are_observed_at_different_granularity(self):
        profile = NeededItemsProfile("regular", tour_stage=len(TOUR_STAGES) - 1,
                                     story_flags={BOREAS_C1_HANDOFF})
        result = only(ESCAPE, profile)
        self.assertEqual(item_by_id(result.stages, "tour").state, State.COMPLETED)
        self.assertEqual(item_by_id(result.stages, "boreas").state, State.IN_PROGRESS)
        self.assertEqual(item_by_id(result.stages, "falling-skies").state, State.UNKNOWN)
        self.assertEqual(result.subtotals[0].met, 1)
        self.assertIsNone(result.subtotals[0].total)
        self.assertEqual(result.state, State.IN_PROGRESS)

    def test_a_target_and_chapter_completion_cannot_prove_an_ending(self):
        campaign = CampaignObservations(
            completed_chapters=frozenset({"tour", "falling-skies", "the-ticket"}),
            target_ending="savior", armored_case="gave_to_prapor", kerman_offer="refused",
        )
        result = only(ESCAPE, observations=MainGoalsObservations("regular", campaign=campaign))
        self.assertEqual(result.state, State.IN_PROGRESS)
        target = item_by_id(result.ending_routes, "savior")
        self.assertEqual(target.state, State.VERIFY)
        self.assertTrue(target.selected)
        self.assertIn("differs", target.detail)
        self.assertIsNone(result.percentage)
        self.assertNotIn(State.COMPLETED, {route.state for route in result.ending_routes})

    def test_each_observed_ending_completes_one_exclusive_route(self):
        for ending in ENDING_IDS:
            with self.subTest(ending=ending):
                facts = MainGoalsObservations("pve", campaign=CampaignObservations(achieved_ending=ending))
                result = only(ESCAPE, NeededItemsProfile("pve"), observations=facts)
                self.assertEqual(result.state, State.COMPLETED)
                self.assertEqual(result.completion.observed, ending)
                self.assertEqual({row.exclusive_group for row in result.ending_routes}, {"campaign_ending"})
                self.assertEqual([row.id for row in result.ending_routes if row.state == State.COMPLETED], [ending])
                self.assertEqual(sum(row.state == State.BLOCKED for row in result.ending_routes), 3)
                self.assertEqual(result.actions, ())


class MainGoalsIntegrationTests(unittest.TestCase):
    def test_one_quest_pass_per_snapshot_and_campaign_only_needs_none(self):
        evaluator = MainGoalsEvaluator("regular", pockets_tasks() + collector_tasks())
        with patch.object(pmc_main_goals, "evaluate_quests", wraps=pmc_main_goals.evaluate_quests) as engine:
            profile = NeededItemsProfile("regular")
            self.assertEqual(len(evaluator.evaluate(profile)), 3)
            self.assertEqual(engine.call_count, 1)
            evaluator.evaluate(profile, goals=(ESCAPE,))
            self.assertEqual(engine.call_count, 1)

    def test_foreign_mode_observation_and_profile_are_rejected(self):
        evaluator = MainGoalsEvaluator("regular")
        with self.assertRaisesRegex(ValueError, "share a game mode"):
            evaluator.evaluate(NeededItemsProfile("pve"))
        with self.assertRaisesRegex(ValueError, "share a game mode"):
            evaluator.evaluate(NeededItemsProfile("regular"),
                               observations=MainGoalsObservations("pve", expanded_pockets=True))

    def test_alternative_quest_edges_use_the_engine_and_deduplicate_actions(self):
        rows = pockets_tasks()
        extra = {
            q["id"]: {"requires": q["taskRequirements"]} for q in rows
        }
        alternatives = ["choice-a", "choice-b"]
        rows.extend({"id": choice, "name": choice, "trader": "Ragman"} for choice in alternatives)
        rows[0]["taskRequirements"] = [{"task": qid, "status": ["complete"]} for qid in alternatives]
        extra[rows[0]["id"]] = {"requires": rows[0]["taskRequirements"], "requiresAnyOf": alternatives}
        extra.update({qid: {} for qid in alternatives})
        evaluator = MainGoalsEvaluator("regular", rows, enriched_by_id=extra)
        profile = NeededItemsProfile("regular", level=42, trader_levels={"Ragman": 4},
                                     quest_statuses={"choice-a": COMPLETED})
        result, = evaluator.evaluate(profile, goals=(POCKETS,))
        stage = result.stages[0]
        self.assertEqual(set(edge.quest_id for edge in stage.any_of), set(alternatives))
        self.assertEqual(stage.state, State.AVAILABLE)
        self.assertEqual(result.actions[0].quest_id, POCKET_QUESTS[0])
        self.assertNotIn("choice-b", {row.quest_id for row in result.actions})


if __name__ == "__main__":
    unittest.main()
