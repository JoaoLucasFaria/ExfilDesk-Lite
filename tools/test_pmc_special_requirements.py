"""Run: python -m tools.test_pmc_special_requirements"""
import unittest

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_progression import (
    alternative_prerequisites,
    confirmed_completion_requirements,
    estimated_unlock_depth,
    immediate_prerequisites,
)
from app.models.pmc_special_rules import read_requirements


def quest(qid, requires=None, level=1):
    return {
        'id': qid, 'name': qid, 'minPlayerLevel': level,
        'factionName': 'Any', 'taskRequirements': [
            {'task': {'id': other}, 'status': statuses}
            for other, statuses in (requires or [])
        ]
    }


class SpecialRequirementTests(unittest.TestCase):
    def setUp(self):
        self.a = quest('a')
        self.b = quest('b')
        self.c = quest('c')
        self.base = [self.a, self.b, self.c]

    def evaluate(self, tasks, completed=(), enriched=None):
        return evaluate_quests(tasks, set(completed), 15, 'USEC', enriched)

    def test_or_not_and_and_uncompleted_branches(self):
        target = quest('target', [('a', ['complete'])])
        enriched = {'target': {'requires': [{'task': 'a', 'status': ['complete']}],
                               'requiresAnyOf': ['a', 'b']}}
        entry = self.evaluate(self.base + [target], enriched=enriched)['target']
        self.assertEqual(entry.state, 'upcoming')
        self.assertEqual(entry.missing_quests, ())
        self.assertEqual(entry.alternative_quests, ('a', 'b'))
        self.assertEqual(immediate_prerequisites(target, enriched['target']), ())
        self.assertEqual(alternative_prerequisites(target, enriched['target']), ('a', 'b'))

    def test_second_or_path_opens_quest(self):
        target = quest('target', [('a', ['complete'])])
        enriched = {'target': {'requires': [{'task': 'a', 'status': ['complete']}],
                               'requiresAnyOf': ['a', 'b']}}
        entry = self.evaluate(self.base + [target], {'b'}, enriched)['target']
        self.assertEqual(entry.state, 'potentially_available')

    def test_or_and_other_and_gate(self):
        target = quest('target', [('a', ['complete']), ('c', ['complete'])])
        enriched = {'target': {'requires': [
            {'task': 'a', 'status': ['complete']},
            {'task': 'c', 'status': ['complete']}], 'requiresAnyOf': ['a', 'b']}}
        entry = self.evaluate(self.base + [target], {'b'}, enriched)['target']
        self.assertEqual(entry.state, 'upcoming')
        self.assertEqual(entry.missing_quests, ('c',))

    def test_mixed_failed_or_complete_alternatives_need_review(self):
        target = quest('target', [('a', ['failed'])])
        enriched = {'target': {'requires': [{'task': 'a', 'status': ['failed']}],
                               'requiresAnyOf': ['a', 'b']}}
        entry = self.evaluate(self.base + [target], {'b'}, enriched)['target']
        self.assertEqual(entry.state, 'needs_review')
        self.assertIn('alternate prerequisite status', ' '.join(entry.reasons))

    def test_failed_status_is_never_satisfied_by_completed(self):
        target = quest('target', [('a', ['failed'])])
        entry = self.evaluate(self.base + [target])['target']
        self.assertEqual(entry.state, 'needs_review')
        self.assertEqual(self.evaluate(self.base + [target], {'a'})['target'].state,
                         'needs_review')

    def test_active_only_cannot_be_verified_from_completed(self):
        target = quest('target', [('a', ['active'])])
        self.assertEqual(self.evaluate(self.base + [target])['target'].state, 'needs_review')
        self.assertEqual(self.evaluate(self.base + [target], {'a'})['target'].state, 'needs_review')

    def test_active_or_completed_accepts_recorded_completed(self):
        target = quest('target', [('a', ['active', 'complete'])])
        self.assertEqual(self.evaluate(self.base + [target], {'a'})['target'].state,
                         'potentially_available')
        self.assertEqual(self.evaluate(self.base + [target])['target'].state,
                         'needs_review')

    def test_conflict_requires_review_if_rival_completed(self):
        target = quest('target')
        enr = {'target': {'failedBy': ['a']}}
        entry = self.evaluate(self.base + [target], {'a'}, enr)['target']
        self.assertEqual(entry.state, 'needs_review')
        self.assertIn('a', entry.conflicting_quests)
        self.assertIn('exclusive branch', ' '.join(entry.reasons))

    def test_conflict_not_silently_marks_uncompleted_rival_as_failed(self):
        target = quest('target')
        enr = {'target': {'failedBy': ['a']}}
        entry = self.evaluate(self.base + [target], enriched=enr)['target']
        self.assertEqual(entry.state, 'potentially_available')
        self.assertEqual(entry.conflicting_quests, ('a',))

    def test_ll1_baseline_and_ll2_requires_review(self):
        target = quest('target')
        ll1 = {'target': {'traderRequirements': [
            {'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 1}]}}
        ll2 = {'target': {'traderRequirements': [
            {'trader': 'Prapor', 'kind': 'loyalty', 'compareMethod': '>=', 'value': 2}]}}
        self.assertEqual(self.evaluate(self.base+[target], enriched=ll1)['target'].state,
                         'potentially_available')
        self.assertEqual(self.evaluate(self.base+[target], enriched=ll2)['target'].state,
                         'needs_review')

    def test_completed_override(self):
        target = quest('target', [('a', ['failed'])])
        self.assertEqual(self.evaluate(self.base+[target], {'target'})['target'].state,
                         'completed')

    def test_invalid_schemas_are_review_not_available(self):
        target = quest('target')
        for enr in ({'requires': 'nonsense'}, {'requiresAnyOf': {'a': 1}},
                    {'failedBy': 'nonsense'}):
            with self.subTest(enr=enr):
                self.assertEqual(self.evaluate(self.base+[target], enriched={'target': enr})['target'].state,
                                 'needs_review')

    def test_depth_chooses_shortest_or_branch(self):
        a = quest('a')
        b = quest('b', [('a', ['complete'])])
        c = quest('c', [('b', ['complete'])])
        final = quest('final', [('c', ['complete'])])
        by_id = {t['id']: t for t in [a, b, c, final]}
        enr = {'final': {'requiresAnyOf': ['c', 'a']}}
        self.assertEqual(estimated_unlock_depth('final', by_id, set(), enr), 1)
        self.assertEqual(estimated_unlock_depth('final', by_id, {'a'}, enr), 0)

    def test_level_requirement_from_enriched(self):
        target = quest('target')
        enr = {'target': {'minPlayerLevel': 17}}
        self.assertEqual(self.evaluate(self.base+[target], enriched=enr)['target'].state,
                         'upcoming')

    def test_unrecognized_status_never_passes(self):
        target = quest('target', [('a', ['available-for-finish'])])
        self.assertEqual(self.evaluate(self.base+[target], {'a'})['target'].state,
                         'needs_review')

    def test_enriched_requires_overrides_outdated_base_edge(self):
        target = quest('target', [('a', ['complete'])])
        enriched = {'target': {'requires': [{'task': 'b', 'status': ['complete']}]}}
        self.assertEqual(self.evaluate(self.base+[target], {'b'}, enriched)['target'].state,
                         'potentially_available')

    def test_one_failed_branch_not_assumed_complete(self):
        target = quest('target')
        enr = {'target': {'onlyAfterFailure': True}}
        self.assertEqual(self.evaluate(self.base+[target], enriched=enr)['target'].state,
                         'needs_review')

    def test_confirmed_completion_satisfies_one_mixed_status_alternative(self):
        target = quest('target', [('a', ['active', 'complete']), ('b', ['failed'])])
        enriched = {'target': {'requiresAnyOf': ['a', 'b']}}
        for completed, expected in ((set(), 'needs_review'), ({'a'}, 'potentially_available'),
                                    ({'b'}, 'needs_review'), (set(), 'needs_review')):
            with self.subTest(completed=completed):
                self.assertEqual(self.evaluate(self.base + [target], completed, enriched)['target'].state,
                                 expected)

    def test_satisfied_alternative_resolves_group_with_absent_other_branch(self):
        target = quest('target', [('a', ['complete'])])
        enriched = {'target': {'requiresAnyOf': ['a', 'other-mode']}}
        result = self.evaluate(self.base + [target], {'a'}, enriched)['target']
        self.assertEqual(result.state, 'potentially_available')

    def test_in_raid_fail_condition_is_distinct_from_accepting_a_quest(self):
        target = quest('target')
        for kind in ('extract', 'shoot', 'plantItem', 'useItem', 'visit'):
            with self.subTest(kind=kind):
                target['failConditions'] = [{'type': kind}]
                self.assertEqual(self.evaluate(self.base + [target])['target'].state,
                                 'potentially_available')
        target['failConditions'] = [{'type': 'unparsed'}]
        self.assertEqual(self.evaluate(self.base + [target])['target'].state, 'needs_review')

    def test_base_failure_branch_uses_the_recorded_rival_completion(self):
        target = quest('target')
        target['failConditions'] = [{'type': 'taskStatus', 'task': 'a', 'status': ['complete']}]
        for completed, expected in ((set(), 'potentially_available'), ({'a'}, 'needs_review'),
                                    (set(), 'potentially_available')):
            entry = self.evaluate(self.base + [target], completed)['target']
            self.assertEqual(entry.state, expected)
            self.assertEqual(entry.conflicting_quests, ('a',))
        target['failConditions'][0]['status'] = ['failed']
        self.assertEqual(self.evaluate(self.base + [target], {'a'})['target'].state, 'needs_review')

    def test_separate_mutually_exclusive_templates_keep_their_own_prerequisites(self):
        left = quest('left', [('a', ['complete'])])
        right = quest('right', [('b', ['complete'])])
        left['failConditions'] = [{'type': 'taskStatus', 'task': 'right', 'status': ['complete']}]
        enriched = {key: {'requiresAnyOf': ['a', 'b']} for key in ('left', 'right')}
        tasks = self.base + [left, right]
        result = self.evaluate(tasks, {'b'}, enriched)
        self.assertEqual(result['left'].state, 'upcoming')
        self.assertEqual(result['left'].missing_quests, ('a',))
        self.assertEqual(result['right'].state, 'potentially_available')
        self.assertEqual(self.evaluate(tasks, {'a', 'right'}, enriched)['left'].state, 'needs_review')

    def test_real_battery_change_templates_keep_each_path(self):
        from app.models.pmc_special_rules import resolve_variant_requirements
        from app.services.pmc_enriched import load_requirements
        from tools.audit_pmc_counters import ROOT, MODES, load_catalog

        supplemental = load_requirements()
        if not supplemental or not all((ROOT / 'cache' / f'tasks_{mode}.json').exists() for mode in MODES):
            self.skipTest('Both task caches and the supplemental snapshot are required')
        for mode in MODES:
            tasks = load_catalog(mode)
            resolved = resolve_variant_requirements(tasks, supplemental)
            rows = [task for task in tasks if task['name'] == 'Battery Change']
            self.assertEqual(len(rows), 2)
            for row in rows:
                with self.subTest(mode=mode, quest=row['id']):
                    required, alternatives, warnings = read_requirements(row, resolved[row['id']])
                    self.assertEqual(tuple(edge.quest_id for edge in required),
                                     (row['taskRequirements'][0]['task'],))
                    self.assertEqual((alternatives, warnings), ((), ()))

    def test_ll4_consumers_require_loyalty_but_never_use_partial_producers(self):
        from app.models.pmc_group_gates import COUNTERS
        from tools.audit_pmc_counters import ROOT, MODES, load_catalog

        if not all((ROOT / 'cache' / f'tasks_{mode}.json').exists() for mode in MODES):
            self.skipTest('Both task caches are required')
        for mode in MODES:
            tasks = load_catalog(mode)
            for row in tasks:
                for condition in row.get('otherRequirements') or ():
                    rule = COUNTERS.get(condition.get('variableId'), {})
                    if rule.get('evidence') != 'overlay_partial':
                        continue
                    with self.subTest(mode=mode, quest=row['name']):
                        completed = set(rule['candidateProducers']) - {row['id']}
                        for ll, state in ((3, 'upcoming'), (4, 'needs_review')):
                            result = evaluate_quests(
                                tasks, completed, 50, 'USEC',
                                trader_levels={rule['trader']: ll}, mode=mode, tour_stage=8,
                            )[row['id']]
                            self.assertEqual(result.state, state)
                            self.assertIn('not verified', ' '.join(result.uncertainties))
                            if ll == 3:
                                self.assertIn('LL4', ' '.join(result.reasons))

    def test_disputed_start_requirement_stays_in_verify(self):
        target = quest('6752f6d83038f7df520c83e8')
        result = self.evaluate([target])[target['id']]
        self.assertEqual(result.state, 'needs_review')
        self.assertIn('sources disagree', ' '.join(result.uncertainties))

    def test_synthetic_500_quests_remain_bounded(self):
        many = [quest(f'q{i}') for i in range(503)]
        self.assertEqual(len(self.evaluate(many)), 503)


if __name__ == '__main__':
    unittest.main(verbosity=2)
