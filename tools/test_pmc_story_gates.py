"""Regression tests for story-only unlocks and initial trader dialogue."""
import unittest

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_story_gates import (
    BOREAS_C1_HANDOFF, STORY_GATES_BY_QUEST, BURNING_RUBBER_ID,
    BURNING_RUBBER_SKIER, FIRST_IN_LINE_ID, SAVING_THE_MOLE_ID,
    story_blockers, resolved_initial_dialogue,
)
from app.services.traders import TRADER_NAMES

TRADER_BY_NAME = {name: tid for tid, name in TRADER_NAMES.items()}


class StoryGateTests(unittest.TestCase):
    def task(self, qid, trader='Therapist', other=None):
        return {
            'id': qid, 'name': qid, 'trader': TRADER_BY_NAME[trader],
            'factionName': 'Any', 'minPlayerLevel': 0,
            'taskRequirements': [], 'traderRequirements': [],
            'otherRequirements': [] if other is None else other,
        }

    def evaluate(self, tasks, trader_levels, story_flags=None, completed=None, tour_stage=8):
        return evaluate_quests(
            tasks, set(completed or ()), 1, 'USEC',
            enriched_by_id={t['id']: {} for t in tasks},
            trader_levels=trader_levels,
            story_flags=story_flags, tour_stage=tour_stage,
        )

    def test_four_boreas_quests_are_blocked_before_handoff(self):
        self.assertEqual(len(STORY_GATES_BY_QUEST), 4)
        tasks = [self.task(qid, trader=trader) for qid, trader in zip(
            STORY_GATES_BY_QUEST,
            ('Jaeger', 'Ragman', 'Prapor', 'Therapist'),
        )]
        levels = {t: 1 for t in ('Jaeger','Ragman','Prapor','Therapist')}
        result = self.evaluate(tasks, levels)
        for task in tasks:
            with self.subTest(quest=task['id']):
                entry = result[task['id']]
                self.assertEqual(entry.state, 'upcoming')
                self.assertIn('Boreas', ' '.join(entry.reasons))

    def test_handoff_opens_four_when_other_gates_pass(self):
        for qid, trader in zip(STORY_GATES_BY_QUEST,
                                ('Jaeger', 'Ragman', 'Prapor', 'Therapist')):
            with self.subTest(quest=qid):
                entry = self.evaluate(
                    [self.task(qid, trader)], {trader: 1}, {BOREAS_C1_HANDOFF}
                )[qid]
                self.assertEqual(entry.state, 'potentially_available')

    def test_story_does_not_override_locked_trader(self):
        qid = next(iter(STORY_GATES_BY_QUEST))
        entry = self.evaluate(
            [self.task(qid, 'Jaeger')], {'Jaeger': 0}, {BOREAS_C1_HANDOFF}
        )[qid]
        self.assertEqual(entry.state, 'upcoming')
        self.assertIn('LL0', ' '.join(entry.reasons))

    def test_completed_story_gated_quest_stays_completed(self):
        qid = next(iter(STORY_GATES_BY_QUEST))
        entry = self.evaluate(
            [self.task(qid, 'Jaeger')], {'Jaeger': 0}, set(), {qid}
        )[qid]
        self.assertEqual(entry.state, 'completed')

    def test_burning_rubber_skier_ll1_is_candidate(self):
        dialogue = [{'type': 'dialogue', 'traders': [BURNING_RUBBER_SKIER]}]
        task = self.task(BURNING_RUBBER_ID, 'Skier', dialogue)
        entry = self.evaluate([task], {'Skier': 1})[BURNING_RUBBER_ID]
        self.assertEqual(entry.state, 'potentially_available')

    def test_first_in_line_therapist_ll1_is_candidate(self):
        trader = TRADER_BY_NAME['Therapist']
        task = self.task(FIRST_IN_LINE_ID, 'Therapist',
                         [{'type': 'dialogue', 'traders': [trader]}])
        entry = self.evaluate([task], {'Therapist': 1})[FIRST_IN_LINE_ID]
        self.assertEqual(entry.state, 'potentially_available')

    def test_saving_mole_mechanic_ll1_is_candidate(self):
        trader = TRADER_BY_NAME['Mechanic']
        task = self.task(SAVING_THE_MOLE_ID, 'Mechanic',
                         [{'type': 'dialogue', 'traders': [trader]}])
        entry = self.evaluate([task], {'Mechanic': 1})[SAVING_THE_MOLE_ID]
        self.assertEqual(entry.state, 'potentially_available')

    def test_burning_rubber_locked_skier_is_not_available(self):
        dialogue = [{'type': 'dialogue', 'traders': [BURNING_RUBBER_SKIER]}]
        task = self.task(BURNING_RUBBER_ID, 'Skier', dialogue)
        entry = self.evaluate([task], {'Skier': 0})[BURNING_RUBBER_ID]
        self.assertEqual(entry.state, 'upcoming')

    def test_other_dialogue_quests_are_not_blindly_unlocked(self):
        dialogue = [{'type': 'dialogue', 'traders': [TRADER_BY_NAME['Skier']]}]
        task = self.task('unknown-dialogue-quest', 'Skier', dialogue)
        entry = self.evaluate([task], {'Skier': 1})[task['id']]
        self.assertEqual(entry.state, 'needs_review')

    def test_malformed_dialogue_does_not_bypass_review(self):
        task = self.task(BURNING_RUBBER_ID, 'Skier', [{'type': 'dialogue'}])
        entry = self.evaluate([task], {'Skier': 1})[task['id']]
        self.assertEqual(entry.state, 'needs_review')

    def test_tour_and_boreas_milestones_and_loyalty_remain_independent(self):
        from unittest.mock import patch

        task = self.task(FIRST_IN_LINE_ID)
        with patch.dict(STORY_GATES_BY_QUEST, {FIRST_IN_LINE_ID: (BOREAS_C1_HANDOFF,)}):
            def result(stage, flags, ll=1):
                return self.evaluate([task], {'Therapist': ll}, flags, tour_stage=stage)[task['id']]

            self.assertEqual(result(None, {BOREAS_C1_HANDOFF}).state, 'needs_review')
            pending = result(1, set(), ll=0)
            for clue in ('Tour', 'Boreas', 'LL0'):
                self.assertIn(clue, ' '.join(pending.reasons))
            self.assertEqual(result(2, set()).state, 'upcoming')
            self.assertEqual(result(1, {BOREAS_C1_HANDOFF}).state, 'upcoming')
            self.assertEqual(result(2, {BOREAS_C1_HANDOFF}, ll=0).state, 'upcoming')
            self.assertEqual(result(2, {BOREAS_C1_HANDOFF}).state, 'potentially_available')

    def test_story_flag_does_not_affect_unrelated_tasks(self):
        qid = 'generic-quest'
        task = self.task(qid, 'Skier')
        before = self.evaluate([task], {'Skier': 1})[qid].state
        after = self.evaluate([task], {'Skier': 1}, {BOREAS_C1_HANDOFF})[qid].state
        self.assertEqual(before, after)
        self.assertEqual(before, 'potentially_available')

    def test_no_story_flags_means_milestone_not_confirmed(self):
        qid = next(iter(STORY_GATES_BY_QUEST))
        self.assertEqual(story_blockers(qid, None), story_blockers(qid, set()))
        self.assertFalse(story_blockers(qid, {BOREAS_C1_HANDOFF}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
