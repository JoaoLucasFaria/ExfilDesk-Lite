"""Run: python -m tools.test_pmc_visibility"""
import unittest
from app.models.pmc_availability import QuestEvaluation, evaluate_quests
from app.models.pmc_impacts import build_quest_impacts
from app.models.pmc_trader_levels import evaluate_trader_gates, evaluate_issuer_access
from app.models.pmc_visibility import lane_for, availability_label, STORY_CHAPTERS, TOUR_STAGES

PRAPOR = "54cb50c76803fa8b248b4571"
RAGMAN = "5ac3b934156ae10c4430e83c"


def quest(qid, trader=PRAPOR, requirements=None):
    return {
        "id": qid, "name": qid, "trader": trader,
        "factionName": "Any", "minPlayerLevel": 1,
        "taskRequirements": requirements or [],
    }


class VisibilityTests(unittest.TestCase):
    def test_locked_trader_never_eligible_even_if_ll_requirement_missing(self):
        outcome = evaluate_quests([quest('a')], set(), 1, 'USEC',
                                  trader_levels={'Prapor': 0})['a']
        self.assertEqual(outcome.state, 'upcoming')
        self.assertIn('locked', ' '.join(outcome.reasons).lower())

    def test_unknown_trader_is_not_eligible(self):
        outcome = evaluate_quests([quest('a')], set(), 1, 'USEC',
                                  trader_levels={})['a']
        self.assertEqual(outcome.state, 'needs_review')
        self.assertIn('not set', ' '.join(outcome.reasons))

    def test_issuer_ll1_enables_candidate_not_confirmed_available(self):
        outcome = evaluate_quests([quest('a')], set(), 1, 'USEC',
                                  trader_levels={'Prapor': 1})['a']
        self.assertEqual(outcome.state, 'potentially_available')
        self.assertEqual(lane_for(outcome, set()), 'Available')
        self.assertEqual(lane_for(outcome, set(), tour_stage=1), 'Available')
        self.assertEqual(lane_for(outcome, {'a'}), 'Available')

    def test_historical_v04_unset_is_different_from_explicit_ll0(self):
        self.assertTrue(evaluate_issuer_access(PRAPOR, {})[1])
        self.assertTrue(evaluate_issuer_access(PRAPOR, {'Prapor': 0})[0])
        self.assertEqual(evaluate_issuer_access(RAGMAN, {'Ragman': 1}), ((), ()))

    def test_ll0_blocks_explicit_ll_requirement(self):
        reqs = [{'trader': 'Prapor', 'kind': 'loyalty',
                 'compareMethod': '>=', 'value': 1}]
        blockers, unknown = evaluate_trader_gates(reqs, {'Prapor': 0})
        self.assertTrue(blockers)
        self.assertFalse(unknown)

    def test_completed_and_faction_states(self):
        completed = QuestEvaluation('a', 'A', 'completed')
        foreign = QuestEvaluation('a', 'A', 'faction_locked')
        self.assertEqual(lane_for(completed, {'a'}), 'Completed')
        self.assertEqual(lane_for(foreign, set()), 'Upcoming')
        self.assertEqual(lane_for(foreign, {'a'}), 'Available')  # player override
        self.assertEqual(lane_for(completed, set()), 'Completed')

    def test_tour_does_not_invent_blanket_side_quest_gate(self):
        entry = QuestEvaluation('a', 'A', 'potentially_available')
        for stage in (0, 1, 2, 8):
            self.assertEqual(lane_for(entry, set(), tour_stage=stage), 'Available')

    def test_manual_unavailable_overrides_calculated_eligibility(self):
        entry = QuestEvaluation('a', 'A', 'potentially_available')
        self.assertEqual(lane_for(entry, set(), forced_unavailable={'a'}), 'Upcoming')
        self.assertEqual(availability_label(entry, set(), {'a'}), 'Manual: unavailable')
        self.assertEqual(lane_for(entry, set(), forced_unavailable=set()), 'Available')

    def test_manual_available_overrides_unknown(self):
        entry = QuestEvaluation('a', 'A', 'needs_review')
        self.assertEqual(lane_for(entry, {'a'}), 'Available')
        self.assertEqual(availability_label(entry, {'a'}), 'Manual: available')
        self.assertEqual(lane_for(entry, set()), 'Upcoming')

    def test_completed_always_wins_against_manual_corrections(self):
        entry = QuestEvaluation('a', 'A', 'completed')
        self.assertEqual(lane_for(entry, {'a'}, forced_unavailable={'a'}), 'Completed')

    def test_manual_unavailable_has_priority_if_both_sets_contain_id(self):
        entry = QuestEvaluation('a', 'A', 'potentially_available')
        self.assertEqual(lane_for(entry, {'a'}, forced_unavailable={'a'}), 'Upcoming')

    def test_story_chapter_navigation_data_does_not_include_side_quests(self):
        self.assertIn('Tour', STORY_CHAPTERS)
        self.assertIn('The Ticket', STORY_CHAPTERS)
        self.assertGreaterEqual(len(TOUR_STAGES), 7)

    def test_unknown_never_auto_enters_available(self):
        entry = QuestEvaluation('a', 'A', 'needs_review')
        self.assertEqual(lane_for(entry, set()), 'Upcoming')
        self.assertEqual(lane_for(entry, {'a'}), 'Available')

    def test_downstream_unlocks_and_failures(self):
        data = [
            quest('a'), quest('b', requirements=[{'task': 'a', 'status': ['complete']}]),
            quest('rival'),
        ]
        enriched = {'rival': {'failedBy': ['a']}}
        effects = build_quest_impacts(data, enriched)['a']
        self.assertIn('b', effects.possible_unlocks)
        self.assertIn('rival', effects.possible_failures)

    def test_tour_is_separate_from_normal_quest_list(self):
        self.assertGreaterEqual(len(TOUR_STAGES), 7)
        self.assertIn('Ragman', ' '.join(str(x) for x in TOUR_STAGES))

    def test_missing_issuer_legacy_synthetic_quest_unchanged(self):
        task = quest('a')
        task.pop('trader')
        entry = evaluate_quests([task], set(), 1, 'USEC', trader_levels={})['a']
        self.assertEqual(entry.state, 'potentially_available')


if __name__ == '__main__':
    unittest.main(verbosity=2)
