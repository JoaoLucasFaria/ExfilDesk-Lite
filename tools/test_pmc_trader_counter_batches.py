"""Regression tests for verified trader task pools."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_group_gates import COUNTERS, PRODUCERS, count_group_completions
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF, STORY_GATES_BY_QUEST
from app.models.pmc_visibility import lane_for
from app.services.pmc_enriched import load_requirements
from app.services.progress_manager import ProgressManager
from tools.audit_pmc_counters import MODES, ROOT, load_catalog


MECHANIC_LL3 = "6a3cf95c6b35530c4a4f532e"
MECHANIC_LL4 = "6a3d1c0990e9ffe15463e961"
AKM = "5ae3270f86f77445ba41d4dd"
M4A1 = "5ac244eb86f7741356335af1"
MANUAL_CASES = (
    (
        "Therapist", 1, "USEC",
        ("First in Line", "Operation Aquarius", "Shortage", "Blood in the Water"),
        "Shipment Tracking",
    ),
    (
        "Skier", 1, "USEC", ("Supplier", "Burning Rubber", "Informed Means Armed"),
        "Golden Swag",
    ),
    (
        "Mechanic", 3, "BEAR",
        ("Gunsmith - AKM", "Back Door", "Corporate Secrets", "Gunsmith - AKS-74N", "The Door"),
        "Gunsmith - AS VAL",
    ),
    (
        "Jaeger", 1, "USEC", ("Acquaintance", "All This Filth...", "Rough Tarkov"),
        "Work Smarter",
    ),
    (
        "Ragman", 1, "USEC", ("Fuel Crisis", "Make ULTRA Great Again"), "Gratitude",
    ),
    (
        "Peacekeeper", 1, "USEC",
        ("Fuel Shortage", "Chemical Experiments", "Seizing the Initiative"), "Master Key",
    ),
)
TRADERS = {case[0] for case in MANUAL_CASES}
RULES = {
    variable: rule for variable, rule in COUNTERS.items()
    if rule["trader"] in TRADERS and rule.get("evidence") == "overlay_verified"
}


def consumer(variable, threshold, **fields):
    return {
        "id": "test-consumer", "name": "Test consumer", "trader": COUNTERS[variable]["trader"],
        "otherRequirements": [{
            "type": "globalVariable", "variableId": variable, "compareMethod": ">=", "value": threshold,
        }],
        **fields,
    }


def usec_units(rule):
    if "producerGroups" not in rule:
        return [
            {qid} for qid in rule["producers"]
            if rule.get("producerFactions", {}).get(qid) in (None, "USEC")
        ]
    return [
        {next(qid for qid in group["anyOf"] if rule["producerFactions"][qid] == "USEC")}
        if isinstance(group, dict) else set(group)
        for group in rule["producerGroups"]
    ]


class TraderBatchTests(unittest.TestCase):
    def test_every_verified_threshold_and_reversal_at_exact_or_higher_ll(self):
        self.assertEqual(len(RULES), 22)
        self.assertEqual(sum(len(rule["conditions"]) for rule in RULES.values()), 50)
        for variable, rule in RULES.items():
            trader = rule["trader"]
            required_ll = rule["loyaltyLevel"]
            units = usec_units(rule)
            for mode in MODES:
                for condition in rule["conditions"]:
                    threshold = condition["threshold"]
                    with self.subTest(mode=mode, trader=trader, ll=required_ll, threshold=threshold):
                        task = consumer(variable, threshold)

                        def evaluate(completed, ll):
                            return evaluate_quests(
                                [task], completed, 50, "USEC",
                                trader_levels={trader: ll}, mode=mode,
                            )[task["id"]]

                        zero = evaluate(set(), required_ll)
                        self.assertEqual(lane_for(zero), "Upcoming")
                        self.assertIn(f"0/{threshold}", " ".join(zero.reasons))
                        short = set().union(*units[:threshold - 1])
                        enough = short | units[threshold - 1]
                        self.assertEqual(lane_for(evaluate(short, required_ll)), "Upcoming")
                        self.assertEqual(lane_for(evaluate(enough, required_ll)), "Available")
                        self.assertEqual(lane_for(evaluate(short, required_ll)), "Upcoming")
                        locked = evaluate(enough, required_ll - 1)
                        self.assertEqual(lane_for(locked), "Upcoming")
                        self.assertIn(f"Requires {trader} LL{required_ll}", " ".join(locked.reasons))
                        if required_ll < 4:
                            self.assertEqual(lane_for(evaluate(short, required_ll + 1)), "Upcoming")
                            self.assertEqual(lane_for(evaluate(enough, required_ll + 1)), "Available")

    def test_real_catalogs_keep_mode_history_when_a_producer_is_absent(self):
        if not all((ROOT / "cache" / f"tasks_{mode}.json").is_file() for mode in MODES):
            self.skipTest("Both task snapshots are required")
        catalogs = {mode: load_catalog(mode) for mode in MODES}
        enriched = load_requirements() or None
        with TemporaryDirectory() as directory:
            progress = ProgressManager(Path(directory) / "counter-tests.sqlite")
            for trader, ll, faction, completions, target in MANUAL_CASES:
                for mode, opposite in (("regular", "pve"), ("pve", "regular")):
                    with self.subTest(trader=trader, mode=mode):
                        ids = {task["name"]: task["id"] for task in catalogs[mode]}
                        goal = ids[target]
                        omitted = ids[completions[-1]]

                        def lane(profile_mode):
                            tasks = [row for row in catalogs[profile_mode] if row["id"] != omitted]
                            return lane_for(evaluate_quests(
                                tasks, progress.get_completed_quest_ids(profile_mode), 50, faction,
                                enriched, trader_levels={trader: ll}, mode=profile_mode,
                            )[goal])

                        for name in completions[:-1]:
                            progress.set_completed(mode, ids[name], True)
                        self.assertEqual(lane(mode), "Upcoming")
                        self.assertEqual(lane(opposite), "Upcoming")
                        progress.set_completed(mode, omitted, True)
                        self.assertEqual(lane(mode), "Available")
                        self.assertEqual(lane(opposite), "Upcoming")
                        progress.set_completed(mode, omitted, False)
                        self.assertEqual(lane(mode), "Upcoming")

    def test_story_level_faction_and_counter_are_joint_requirements(self):
        for trader in sorted(TRADERS):
            variable = next(var for var, rule in RULES.items()
                            if rule["trader"] == trader and rule["loyaltyLevel"] == 1)
            completion = usec_units(RULES[variable])[0]
            task = consumer(variable, 1, minPlayerLevel=20, factionName="USEC")

            def evaluate(completed, level, faction, flags):
                return evaluate_quests(
                    [task], completed, level, faction, trader_levels={trader: 1},
                    story_flags=flags, mode="regular",
                )[task["id"]]

            with self.subTest(trader=trader), patch.dict(
                STORY_GATES_BY_QUEST, {task["id"]: (BOREAS_C1_HANDOFF,)},
            ):
                flags = {BOREAS_C1_HANDOFF}
                missing = evaluate(set(), 19, "USEC", set())
                for reason in ("0/1", "level 20", "Boreas"):
                    self.assertIn(reason, " ".join(missing.reasons))
                self.assertIn("Boreas", " ".join(evaluate(completion, 20, "USEC", set()).reasons))
                self.assertEqual(lane_for(evaluate(completion, 19, "USEC", flags)), "Upcoming")
                self.assertEqual(evaluate(completion, 20, "BEAR", flags).state, "faction_locked")
                self.assertEqual(lane_for(evaluate(set(), 20, "USEC", flags)), "Upcoming")
                self.assertEqual(lane_for(evaluate(completion, 20, "USEC", flags)), "Available")

    def test_faction_pairs_contribute_one_unit_and_respect_faction(self):
        pairs = {
            MECHANIC_LL3: (M4A1, AKM),
            "6a4b339f18db62e03b4f7ded": ("5ae4493d86f7744b8e15aa8f", "5ae4493486f7744efa289417"),
        }
        for mode in MODES:
            for variable, (usec, bear) in pairs.items():
                for faction, own, other in (("USEC", usec, bear), ("BEAR", bear, usec)):
                    with self.subTest(mode=mode, variable=variable, faction=faction):
                        self.assertEqual(count_group_completions({other}, mode, faction)[variable], 0)
                        self.assertEqual(count_group_completions({own}, mode, faction)[variable], 1)
                        self.assertEqual(count_group_completions({own, other}, mode, faction)[variable], 1)
                self.assertEqual(count_group_completions({usec, bear}, mode)[variable], 1)

    def test_flat_faction_restricted_producers_count_only_for_their_faction(self):
        for variable, rule in RULES.items():
            for qid, faction in rule.get("producerFactions", {}).items():
                other = "BEAR" if faction == "USEC" else "USEC"
                with self.subTest(trader=rule["trader"], producer=qid):
                    self.assertEqual(count_group_completions({qid}, "regular", faction)[variable], 1)
                    self.assertEqual(count_group_completions({qid}, "regular", other)[variable], 0)

    def test_peacekeeper_uses_overlay_faction_for_broad_local_labels(self):
        pairs = (
            ("6a5ba40fe5c4eaef5610f232", "5a27b7a786f774579c3eb376", "USEC", "BEAR"),
            ("6a5ba450a7851e16ce0bde44", "5a27b7d686f77460d847e6a6", "BEAR", "USEC"),
        )
        for mode in MODES:
            for variable, quest, allowed, blocked in pairs:
                with self.subTest(mode=mode, quest=quest):
                    self.assertEqual(count_group_completions({quest}, mode, allowed)[variable], 1)
                    self.assertEqual(count_group_completions({quest}, mode, blocked)[variable], 0)

    def test_partial_mechanic_pool_remains_unknown(self):
        task = consumer(MECHANIC_LL4, 1)
        candidates = set(COUNTERS[MECHANIC_LL4]["candidateProducers"])
        for mode in MODES:
            with self.subTest(mode=mode):
                entry = evaluate_quests(
                    [task], candidates, 50, "USEC", trader_levels={"Mechanic": 4}, mode=mode,
                )[task["id"]]
                self.assertEqual(entry.state, "needs_review")
                self.assertIn("not verified", " ".join(entry.reasons))
                self.assertNotIn(MECHANIC_LL4, PRODUCERS)
