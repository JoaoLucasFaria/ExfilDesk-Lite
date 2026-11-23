"""Regression tests for evidence-scoped globalVariable group unlocks."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from app.models.pmc_availability import evaluate_quests
from app.models.pmc_group_gates import (
    COUNTERS, COUNTER_TRADERS, CONDITIONS, PRODUCERS, count_group_completions,
    evaluate_global_variable,
)
from app.models.pmc_story_gates import BOREAS_C1_HANDOFF, STORY_GATES_BY_QUEST
from app.models.pmc_visibility import lane_for
from app.services.pmc_enriched import load_requirements
from app.services.progress_manager import ProgressManager
from tools.audit_pmc_counters import ROOT, load_catalog

PRAPOR_ID = '54cb50c76803fa8b248b4571'
PRAPOR_LL1_GROUP_COUNTER = '6a20540cf1b67a977cc5a088'
PRAPOR_LL2_GROUP_COUNTER = '6a2688488bba18e0b0187a04'
PRAPOR_LL3_GROUP_COUNTER = '6a32651a811905ed0cac0973'
PRAPOR_LL4_GROUP_COUNTER = '6a326525789ae12ecb0b2807'
BAD_REP = '5967530a86f77462ba22226b'
SHOOTOUT = '59674cd986f7744ab26e32f2'
BACKGROUND = '5936da9e86f7742d65037edf'
POWER = '63a5cf262964a7488f5243ce'
DEBUT = '5936d90786f7742b1420ba5b'
SHOOTING_CANS = '657315df034d76585f032e01'
SEARCH_MISSION = '5fd9fad9c1ce6b1a3b486d00'
OIL_CHANGE = '69ce1de03e15cd80bd06f6c9'
PUNISHER = '59c512ad86f7741f0d09de9b'
OIL_RUN = '59c124d686f774189b3c843f'
TELLER = '5967725e86f774601a446662'
ANESTHESIA = '5eda19f0edce541157209cee'
DELIVERY = '59674eb386f774539f14813a'
DOCUMENTS = '60896b7bfa70fc097863b8f5'
OUR_OWN_LAND = '6179b5b06e9dd54ac275e409'

FIRST_GROUP_VARIABLES = {
    rule['trader']: variable
    for variable, rule in COUNTERS.items()
    if rule['trader'] in {'Jaeger', 'Ragman', 'Peacekeeper'} and rule.get('loyaltyLevel') == 1
}
FIRST_GROUP_OPENING_IDS = {
    trader: PRODUCERS[variable] - COUNTERS[variable].get('producerFactions', {}).keys()
    for trader, variable in FIRST_GROUP_VARIABLES.items()
}



def task(qid, threshold=None, variable=PRAPOR_LL1_GROUP_COUNTER):
    return {'id': qid, 'name': qid, 'trader': PRAPOR_ID,
            'factionName': 'Any', 'minPlayerLevel': 0,
            'taskRequirements': [], 'traderRequirements': [],
            'otherRequirements': [] if threshold is None else [{
                'type': 'globalVariable', 'variableId': variable,
                'compareMethod': '>=', 'value': threshold}]}


class GroupGateTests(unittest.TestCase):
    def run_engine(self, completed, ll=1, threshold=1, qid=BAD_REP, var=PRAPOR_LL1_GROUP_COUNTER):
        tasks = [task(DEBUT), task(qid, threshold, var)]
        return evaluate_quests(tasks, set(completed), 1, 'USEC',
                               enriched_by_id={t['id']: {} for t in tasks},
                               trader_levels={'Prapor': ll})[qid]

    def test_verified_ll1_pool_includes_debut_and_excludes_story_and_chain_tasks(self):
        members = PRODUCERS[PRAPOR_LL1_GROUP_COUNTER]
        self.assertIn(DEBUT, members)
        self.assertNotIn(OIL_CHANGE, members)
        self.assertNotIn(PUNISHER, members)

    def test_group_one_initially_upcoming_not_verify(self):
        result = self.run_engine(set())
        self.assertEqual(result.state, 'upcoming')
        self.assertIn('0/1', ' '.join(result.reasons))

    def test_group_one_opens_after_debut(self):
        result = self.run_engine({DEBUT})
        self.assertEqual(result.state, 'potentially_available')

    def test_second_quest_in_batch_opens_too(self):
        self.assertEqual(self.run_engine({DEBUT}, qid=SHOOTOUT).state,
                         'potentially_available')

    def test_no_completion_from_other_trader_counts(self):
        self.assertEqual(self.run_engine({'random-id'}).state, 'upcoming')

    def test_group_three_is_blocked_after_only_debut(self):
        result = self.run_engine({DEBUT}, threshold=3, qid=BACKGROUND)
        self.assertEqual(result.state, 'upcoming')
        self.assertIn('1/3', ' '.join(result.reasons))

    def test_unknown_variable_is_not_satisfied(self):
        result = self.run_engine({DEBUT},var='not-in-catalog')
        self.assertEqual(result.state, 'needs_review')

    def test_locked_issuer_does_not_open(self):
        result = self.run_engine({DEBUT}, ll=0)
        self.assertEqual(result.state, 'upcoming')

    def test_completing_bad_rep_stays_completed(self):
        result = self.run_engine({BAD_REP},ll=1)
        self.assertEqual(result.state, 'completed')

    def test_invalid_schema_fails_closed(self):
        result = evaluate_global_variable({'variableId': PRAPOR_LL1_GROUP_COUNTER,
                                           'value': '1', 'compareMethod': '>='},
                                          {DEBUT})
        self.assertEqual(result[0], 'unknown')

    def test_all_27_counters_classified(self):
        self.assertEqual(len(COUNTER_TRADERS), 27)

    def test_full_snapshot_references_no_missing_counter(self):
        path = Path(__file__).resolve().parents[1] / 'cache/tasks_regular.json'
        if not path.exists():
            self.skipTest('PvP cache absent')
        rows = json.loads(path.read_text(encoding='utf8'))
        variables = {r.get('variableId') for t in rows for r in t.get('otherRequirements', [])
                     if r.get('type')=='globalVariable'}
        self.assertEqual(variables, set(COUNTER_TRADERS))

    def test_other_gate_not_erased_by_group_unlock(self):
        # LL2 is a separate condition; one group completion cannot bypass it.
        tasks = [task(DEBUT), task(BAD_REP, 1)]
        tasks[1]['traderRequirements'] = [{
            'trader': PRAPOR_ID, 'requirementType': 'level',
            'compareMethod': '>=', 'value': 2}]
        results = evaluate_quests(tasks, {DEBUT}, 1, 'USEC',
            enriched_by_id={t['id']:{} for t in tasks}, trader_levels={'Prapor':1})
        self.assertEqual(results[BAD_REP].state,'upcoming')

    def test_multiple_and_conditions_do_not_collapse(self):
        t=task(BAD_REP,1)
        t['otherRequirements'].append({'type':'globalVariable','variableId':'unknown','compareMethod':'>=','value':1})
        results=evaluate_quests([task(DEBUT),t],{DEBUT},1,'USEC',
             enriched_by_id={DEBUT:{},BAD_REP:{}},trader_levels={'Prapor':1})
        self.assertEqual(results[BAD_REP].state,'needs_review')


class MultiTraderFirstGroupTests(unittest.TestCase):
    def test_verified_opening_groups(self):
        self.assertEqual(len(FIRST_GROUP_VARIABLES), 3)
        for variable in FIRST_GROUP_VARIABLES.values():
            self.assertIn((variable, '>=', 1), CONDITIONS)
            self.assertEqual(COUNTERS[variable]['evidence'], 'overlay_verified')
        self.assertTrue(set(FIRST_GROUP_OPENING_IDS).issubset(COUNTER_TRADERS.values()))

    def test_separate_starter_sets_and_no_empty_groups(self):
        all_ids = [qid for members in FIRST_GROUP_OPENING_IDS.values() for qid in members]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        for members in FIRST_GROUP_OPENING_IDS.values():
            self.assertGreaterEqual(len(members), 3)

    def test_each_trader_unlocks_own_first_group_only(self):
        for trader, variable in FIRST_GROUP_VARIABLES.items():
            with self.subTest(trader=trader):
                seed = sorted(FIRST_GROUP_OPENING_IDS[trader])[0]
                req = {'variableId': variable, 'compareMethod': '>=', 'value': 1}
                self.assertEqual(evaluate_global_variable(req, set())[0], 'blocked')
                self.assertEqual(evaluate_global_variable(req, {seed})[0], 'satisfied')
                for other, ids in FIRST_GROUP_OPENING_IDS.items():
                    if other != trader:
                        self.assertEqual(evaluate_global_variable(req, {sorted(ids)[0]})[0], 'blocked')

    def test_unlisted_thresholds_are_still_unknown(self):
        for trader, variable in FIRST_GROUP_VARIABLES.items():
            with self.subTest(trader=trader):
                req = {'variableId': variable, 'compareMethod': '>=', 'value': 99}
                self.assertEqual(evaluate_global_variable(req, FIRST_GROUP_OPENING_IDS[trader])[0], 'unknown')

    def test_other_ll_group_counters_still_unknown(self):
        for variable in set(COUNTER_TRADERS) - PRODUCERS.keys():
            req = {'variableId': variable, 'compareMethod': '>=', 'value': 1}
            self.assertEqual(evaluate_global_variable(req, {'random'})[0], 'unknown')

    def test_real_cache_ids_and_expected_consumers_match(self):
        path = Path(__file__).resolve().parents[1] / 'cache/tasks_regular.json'
        if not path.exists():
            self.skipTest('PvP cache absent')
        rows = json.loads(path.read_text(encoding='utf8'))
        indexed = {r['id']: r for r in rows}
        for trader, variable in FIRST_GROUP_VARIABLES.items():
            with self.subTest(trader=trader):
                self.assertTrue(FIRST_GROUP_OPENING_IDS[trader].issubset(indexed))
                consumers = [r for r in rows if any(
                    req.get('variableId') == variable
                    and req.get('compareMethod') == '>='
                    and req.get('value') == 1
                    for req in r.get('otherRequirements', []) or []
                )]
                self.assertGreater(len(consumers), 0)

    def test_engine_respects_other_gates_and_issuer_access(self):
        for trader, variable in FIRST_GROUP_VARIABLES.items():
            with self.subTest(trader=trader):
                seed = sorted(FIRST_GROUP_OPENING_IDS[trader])[0]
                # Valid issuer IDs from public task cache, normalized by locale.
                issuers = {
                    'Jaeger': '5c0647fdd443bc2504c2d371',
                    'Ragman': '5ac3b934156ae10c4430e83c',
                    'Peacekeeper': '5935c25fb3acc3127c3d8cd9',
                }
                qid = f'test-{trader.lower()}-group-one'
                tasks = [
                    {'id': seed, 'name': seed, 'trader': issuers[trader],
                     'factionName': 'Any', 'minPlayerLevel': 0, 'otherRequirements': []},
                    {'id': qid, 'name': qid, 'trader': issuers[trader],
                     'factionName': 'Any', 'minPlayerLevel': 0,
                     'otherRequirements': [{'type': 'globalVariable',
                                            'variableId': variable,
                                            'compareMethod': '>=', 'value': 1}]},
                ]
                enriched = {seed: {}, qid: {}}
                predicted = evaluate_quests(tasks, {seed}, 1, 'BEAR', enriched,
                                            {trader: 1})[qid]
                self.assertEqual(predicted.state, 'potentially_available', predicted.reasons)
                locked = evaluate_quests(tasks, {seed}, 1, 'BEAR', enriched,
                                         {trader: 0})[qid]
                self.assertEqual(locked.state, 'upcoming')


class PraporVerifiedCounterTests(unittest.TestCase):
    def test_ll1_thresholds_and_reversal(self):
        tasks = [task(BAD_REP, 1), task(BACKGROUND, 3), task(POWER, 5)]

        def check(completed, quest, lane, progress=None):
            entry = evaluate_quests(
                tasks, completed, 50, 'USEC', trader_levels={'Prapor': 1}, mode='regular',
            )[quest]
            self.assertEqual(lane_for(entry), lane)
            if progress is not None:
                self.assertIn(progress, ' '.join(entry.reasons))

        check(set(), BAD_REP, 'Upcoming', '0/1')
        check({DEBUT}, BAD_REP, 'Available')
        check({DEBUT, SEARCH_MISSION}, BACKGROUND, 'Upcoming', '2/3')
        opening = {DEBUT, SEARCH_MISSION, SHOOTING_CANS}
        check(opening, BACKGROUND, 'Available')
        check(opening | {BAD_REP}, POWER, 'Upcoming', '4/5')
        check(opening | {BAD_REP, SHOOTOUT}, POWER, 'Available')
        check(opening | {SHOOTOUT}, POWER, 'Upcoming', '4/5')
        check(opening - {DEBUT}, BACKGROUND, 'Upcoming', '2/3')

    def test_ll2_thresholds_use_only_ll2_producers(self):
        tasks = [task(ANESTHESIA, 3, PRAPOR_LL2_GROUP_COUNTER),
                 task(DELIVERY, 5, PRAPOR_LL2_GROUP_COUNTER)]
        ll2_openers = {'60e71b9bbd90872cb85440f3', '64e7b9bffd30422ed03dad38',
                       '669fa399033a3ce9870338a8'}

        def evaluate(completed, ll=2):
            return evaluate_quests(
                tasks, completed, 50, 'USEC', trader_levels={'Prapor': ll}, mode='pve',
            )

        self.assertIn('0/3', ' '.join(evaluate({DEBUT, SEARCH_MISSION, SHOOTING_CANS})[ANESTHESIA].reasons))
        locked = evaluate(ll2_openers, ll=1)[ANESTHESIA]
        self.assertEqual(lane_for(locked), 'Upcoming')
        self.assertIn('Requires Prapor LL2', ' '.join(locked.reasons))
        self.assertEqual(lane_for(evaluate(ll2_openers)[ANESTHESIA]), 'Available')
        self.assertEqual(lane_for(evaluate(ll2_openers | {ANESTHESIA})[DELIVERY]), 'Upcoming')
        self.assertEqual(lane_for(evaluate(ll2_openers | {ANESTHESIA, '59675ea386f77414b32bded2'})[DELIVERY]),
                         'Available')

    def test_ll3_thresholds_and_issuer_level_apply_together(self):
        tasks = [task(DOCUMENTS, 1, PRAPOR_LL3_GROUP_COUNTER),
                 task(OUR_OWN_LAND, 3, PRAPOR_LL3_GROUP_COUNTER)]
        tasks[1]['factionName'] = 'BEAR'
        bunker = '5ede55112c95834b583f052a'
        easy_job = '6179ac7511973d018217d0b9'

        def evaluate(completed, ll):
            return evaluate_quests(
                tasks, completed, 50, 'BEAR', trader_levels={'Prapor': ll}, mode='pve',
            )

        self.assertEqual(lane_for(evaluate(set(), 3)[DOCUMENTS]), 'Upcoming')
        self.assertEqual(lane_for(evaluate({bunker}, 3)[DOCUMENTS]), 'Available')
        self.assertEqual(lane_for(evaluate({bunker, DOCUMENTS}, 3)[OUR_OWN_LAND]), 'Upcoming')
        three = {bunker, DOCUMENTS, easy_job}
        self.assertIn('Requires Prapor LL3', ' '.join(evaluate(three, 2)[OUR_OWN_LAND].reasons))
        self.assertEqual(lane_for(evaluate(three, 3)[OUR_OWN_LAND]), 'Available')

    def test_ll4_partial_pool_remains_unknown_even_with_completions(self):
        tasks = [task('ll4-one', 1, PRAPOR_LL4_GROUP_COUNTER),
                 task('ll4-two', 2, PRAPOR_LL4_GROUP_COUNTER)]
        completed = {'5d4bec3486f7743cac246665', '6574e0dedc0d635f633a5805',
                     '67b45467814ab0ffa000c7e7'}
        for entry in evaluate_quests(tasks, completed, 50, 'USEC',
                                     trader_levels={'Prapor': 4}, mode='regular').values():
            self.assertEqual(entry.state, 'needs_review')
            self.assertIn('not verified', ' '.join(entry.reasons))

    def test_faction_variants_only_count_in_their_own_faction(self):
        for faction, own, other in (('BEAR', OIL_RUN, TELLER), ('USEC', TELLER, OIL_RUN)):
            with self.subTest(faction=faction):
                self.assertEqual(count_group_completions({own}, 'regular', faction)[PRAPOR_LL1_GROUP_COUNTER], 1)
                self.assertEqual(count_group_completions({other}, 'regular', faction)[PRAPOR_LL1_GROUP_COUNTER], 0)


class CounterSnapshotTests(unittest.TestCase):
    def test_same_mode_saved_completion_survives_missing_cache_entry_and_reversal(self):
        if not all((ROOT / 'cache' / f'tasks_{mode}.json').exists() for mode in ('regular', 'pve')):
            self.skipTest('Both task caches are required')
        catalogs = {mode: [row for row in load_catalog(mode) if row['id'] != DEBUT]
                    for mode in ('regular', 'pve')}
        enriched = load_requirements() or None
        with TemporaryDirectory() as directory:
            progress = ProgressManager(Path(directory) / 'test_progress.sqlite')

            def lane(mode, ll=1):
                return lane_for(evaluate_quests(
                    catalogs[mode], progress.get_completed_quest_ids(mode), 50, 'USEC',
                    enriched, trader_levels={'Prapor': ll}, mode=mode,
                )[BAD_REP])

            for active, other in (('regular', 'pve'), ('pve', 'regular')):
                with self.subTest(mode=active):
                    self.assertEqual(lane(active), 'Upcoming')
                    progress.set_completed(active, DEBUT, True)
                    self.assertEqual(lane(active), 'Available')
                    self.assertEqual(lane(active, ll=0), 'Upcoming')
                    self.assertEqual(lane(other), 'Upcoming')
                    progress.set_completed(active, DEBUT, False)
                    self.assertEqual(lane(active), 'Upcoming')

    def test_unknown_and_nonproducer_saved_ids_do_not_count(self):
        tasks = [task(BAD_REP, 1), task(PUNISHER)]
        result = evaluate_quests(
            tasks, {'nonexistent-id', PUNISHER}, 50, 'USEC',
            trader_levels={'Prapor': 1}, mode='pve',
        )[BAD_REP]
        self.assertEqual(lane_for(result), 'Upcoming')
        self.assertIn('0/1', ' '.join(result.reasons))

    def test_rule_for_another_mode_cannot_use_saved_completion(self):
        rule = COUNTERS[PRAPOR_LL1_GROUP_COUNTER]
        with patch.dict(rule, {'modes': ['regular']}):
            for mode, state in (('regular', 'potentially_available'), ('pve', 'needs_review')):
                with self.subTest(mode=mode):
                    entry = evaluate_quests(
                        [task(BAD_REP, 1)], {DEBUT}, 50, 'USEC',
                        trader_levels={'Prapor': 1}, mode=mode,
                    )[BAD_REP]
                    self.assertEqual(entry.state, state)

    def test_story_checkpoint_ll_and_counter_are_independent(self):
        tasks = [task(OIL_CHANGE), task(ANESTHESIA, 3, PRAPOR_LL2_GROUP_COUNTER)]
        three = {'60e71b9bbd90872cb85440f3', '64e7b9bffd30422ed03dad38',
                 '669fa399033a3ce9870338a8'}

        def evaluate(completed, flags, ll=2):
            return evaluate_quests(tasks, completed, 50, 'USEC',
                                   trader_levels={'Prapor': ll}, story_flags=flags, mode='pve')

        self.assertEqual(lane_for(evaluate(three, set())[OIL_CHANGE]), 'Upcoming')
        self.assertEqual(lane_for(evaluate(three, {BOREAS_C1_HANDOFF})[OIL_CHANGE]), 'Available')
        with patch.dict(STORY_GATES_BY_QUEST, {ANESTHESIA: (BOREAS_C1_HANDOFF,)}):
            self.assertEqual(lane_for(evaluate(set(), {BOREAS_C1_HANDOFF})[ANESTHESIA]), 'Upcoming')
            self.assertIn('Boreas', ' '.join(evaluate(three, set())[ANESTHESIA].reasons))
            self.assertIn('Requires Prapor LL2', ' '.join(evaluate(three, {BOREAS_C1_HANDOFF}, 1)[ANESTHESIA].reasons))
            self.assertEqual(lane_for(evaluate(three, {BOREAS_C1_HANDOFF})[ANESTHESIA]), 'Available')


if __name__ == '__main__':
    unittest.main(verbosity=2)
