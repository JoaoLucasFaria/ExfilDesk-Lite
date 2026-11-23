"""Run: python -m tools.test_pmc_trader_levels"""
import unittest

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_trader_levels import (
    LOYALTY_TRADERS, configured_levels, evaluate_trader_gates, trader_name,
)

PRAPOR_ID = '54cb50c76803fa8b248b4571'
THERAPIST_ID = '54cb57776803fa99248b456e'


def quest(qid='test', requirements=None):
    return {
        'id': qid, 'name': qid, 'minPlayerLevel': 1,
        'factionName': 'Any', 'taskRequirements': [],
        'traderRequirements': requirements or [],
    }


class TraderLoyaltyTests(unittest.TestCase):
    def test_known_traders(self):
        self.assertIn('Prapor', LOYALTY_TRADERS)
        self.assertIn('Therapist', LOYALTY_TRADERS)
        self.assertEqual(trader_name(PRAPOR_ID), 'Prapor')
        self.assertEqual(trader_name({'id': THERAPIST_ID}), 'Therapist')
        self.assertEqual(trader_name('tHeRaPiSt'), 'Therapist')
        self.assertIsNone(trader_name('mystery'))

    def test_invalid_levels_are_not_accepted(self):
        self.assertEqual(configured_levels({'Prapor': 0, 'Therapist': 5}), {})
        self.assertEqual(configured_levels({'Prapor': 2, 'Fence': 1}),
                         {'Prapor': 2, 'Fence': 1})
        self.assertEqual(configured_levels({'Prapor': True}), {})

    def test_enriched_ll2_unknown_remains_review(self):
        req = [{'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 2}]
        blocked, unknown = evaluate_trader_gates(req, {})
        self.assertFalse(blocked)
        self.assertIn('Verify Prapor LL2', unknown[0])

    def test_enriched_lower_level_is_known_blocker(self):
        req = [{'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 2}]
        blocked, unknown = evaluate_trader_gates(req, {'Prapor': 1})
        self.assertFalse(unknown)
        self.assertEqual(blocked, ('Requires Prapor LL2; configured LL1',))

    def test_enriched_equal_or_higher_passes(self):
        req = [{'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 2}]
        self.assertEqual(evaluate_trader_gates(req, {'Prapor': 2}), ((), ()))
        self.assertEqual(evaluate_trader_gates(req, {'Prapor': 4}), ((), ()))

    def test_base_api_schema_works(self):
        req = [{'trader': THERAPIST_ID, 'requirementType': 'level',
                'compareMethod': '>=', 'value': 3}]
        self.assertEqual(evaluate_trader_gates(req, {'Therapist': 2}),
                         (('Requires Therapist LL3; configured LL2',), ()))
        self.assertEqual(evaluate_trader_gates(req, {THERAPIST_ID: 3}), ((), ()))

    def test_ll1_unset_requires_verification_in_new_profile(self):
        req = [{'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 1}]
        self.assertTrue(evaluate_trader_gates(req, {})[1])
        self.assertEqual(evaluate_trader_gates(req, {'Prapor': 1}), ((), ()))
        self.assertEqual(evaluate_trader_gates(req), ((), ()))

    def test_invalid_trader_schema_unverified(self):
        req = [{'trader': 'Prapor', 'kind': 'reputation', 'compareMethod': '>=', 'value': 2}]
        blockers, warnings = evaluate_trader_gates(req, {'Prapor': 4})
        self.assertFalse(blockers)
        self.assertTrue(warnings)

    def test_exact_high_level_uncertain_not_available(self):
        req = [{'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '==', 'value': 2}]
        self.assertTrue(evaluate_trader_gates(req, {'Prapor': 3})[1])

    def test_full_availability_unknown_to_blocked_to_available(self):
        target = quest('a')
        enriched = {'a': {'traderRequirements': [
            {'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 2}
        ]}}
        def evaluate(levels):
            return evaluate_quests([target], set(), 15, 'USEC', enriched,
                                   trader_levels=levels)['a'].state
        self.assertEqual(evaluate({}), 'needs_review')
        self.assertEqual(evaluate({'Prapor': 1}), 'upcoming')
        self.assertEqual(evaluate({'Prapor': 2}), 'potentially_available')
        self.assertEqual(evaluate({'Prapor': 3}), 'potentially_available')

    def test_completed_quest_is_unchanged(self):
        target = quest('a')
        self.assertEqual(evaluate_quests(
            [target], {'a'}, 15, 'USEC', trader_levels={'Prapor': 2}
        )['a'].state, 'completed')

    def test_conflicting_sources_keep_stricter_gate(self):
        task = quest('a', [{'trader': PRAPOR_ID, 'requirementType': 'level',
                             'compareMethod': '>=', 'value': 4}])
        enriched = {'a': {'traderRequirements': [
            {'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 2}
        ]}}
        entry = evaluate_quests([task], set(), 15, 'USEC', enriched,
                                trader_levels={'Prapor': 2})['a']
        self.assertEqual(entry.state, 'upcoming')
        self.assertIn('LL4', ' '.join(entry.reasons))


if __name__ == '__main__':
    unittest.main(verbosity=2)
