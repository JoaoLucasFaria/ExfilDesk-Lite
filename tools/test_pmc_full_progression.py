"""Regression coverage for the read-only My PMC progression audit."""
import unittest

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_progression import confirmed_completion_requirements, estimated_unlock_depth
from app.models.quest_status import ACTIVE, COMPLETED, FAILED
from app.services.pmc_enriched import load_requirements
from tools.audit_pmc_counters import load_catalog
from tools.audit_pmc_full_progression import inspect_catalog
from tools.pmc_progression_simulator import Checkpoint, Policy, run_scenario


def edge(qid, *statuses):
    return {'task': {'id': qid}, 'status': list(statuses)}


def quest(qid, *requirements, **fields):
    return {'id': qid, 'name': qid, 'taskRequirements': list(requirements), **fields}


class PublishedStatusConflictTests(unittest.TestCase):
    def evaluate(self, tasks, extra, statuses):
        return evaluate_quests(tasks, None, 10, 'USEC', extra, quest_statuses=statuses)['target']

    def test_disputed_active_is_verify_and_shared_completion_still_opens(self):
        tasks = [quest('first'), quest('target', edge('first', 'complete'))]
        extra = {'target': {'requires': [edge('first', 'active', 'completed')]}}
        active = self.evaluate(tasks, extra, {'first': ACTIVE})
        self.assertEqual(active.state, 'needs_review')
        self.assertIn('sources disagree', ' '.join(active.uncertainties))
        self.assertEqual(self.evaluate(tasks, extra, {}).state, 'upcoming')
        self.assertEqual(self.evaluate(tasks, extra, {'first': COMPLETED}).state, 'potentially_available')

    def test_disjoint_publications_stay_uncertain(self):
        tasks = [quest('first'), quest('target', edge('first', 'failed'))]
        extra = {'target': {'requires': [edge('first', 'active')]}}
        self.assertEqual(confirmed_completion_requirements(tasks[-1], extra['target']), ())
        self.assertEqual(estimated_unlock_depth('target', {task['id']: task for task in tasks},
                                                set(), extra), 0)
        for statuses in ({}, {'first': ACTIVE}, {'first': FAILED}, {'first': COMPLETED}):
            with self.subTest(statuses=statuses):
                self.assertEqual(self.evaluate(tasks, extra, statuses).state, 'needs_review')

    def test_agreement_keeps_active_and_complete_eligible(self):
        tasks = [quest('first'), quest('target', edge('first', 'active', 'complete'))]
        extra = {'target': {'requires': [edge('first', 'success', 'active')]}}
        for status in (ACTIVE, COMPLETED):
            with self.subTest(status=status):
                self.assertEqual(self.evaluate(tasks, extra, {'first': status}).state, 'potentially_available')

    def test_confirmed_alternative_can_resolve_dispute(self):
        tasks = [quest('first'), quest('second'),
                 quest('target', edge('first', 'complete'), edge('second', 'complete'))]
        extra = {'target': {'requires': [edge('first', 'active', 'complete'), edge('second', 'complete')],
                            'requiresAnyOf': ['first', 'second']}}
        active = {'first': ACTIVE}
        pending = self.evaluate(tasks, extra, active)
        self.assertEqual(pending.state, 'upcoming')
        self.assertIn('sources disagree', ' '.join(pending.uncertainties))
        entry = self.evaluate(tasks, extra, dict(active, second=COMPLETED))
        self.assertEqual(entry.state, 'potentially_available')
        self.assertEqual(entry.satisfied_alternatives, ('second',))

    def test_local_catalog_two_disputes_are_pve_only(self):
        try:
            by_mode = {mode: load_catalog(mode) for mode in ('regular', 'pve')}
        except FileNotFoundError:
            self.skipTest('Requires the optional local quest caches')
        supplemental = load_requirements()
        if not supplemental:
            self.skipTest('Requires the optional supplemental snapshot')
        for mode, tasks in by_mode.items():
            names = {task['name'].replace('–', '-'): task['id'] for task in tasks}
            for chain in ('Chemical', 'Hell on Earth'):
                target_number = 3 if chain == 'Chemical' else 2
                target = names[f'{chain} - Part {target_number}']
                required = names[f'{chain} - Part {target_number - 1}']
                with self.subTest(mode=mode, chain=chain):
                    results = {}
                    for status in (ACTIVE, COMPLETED):
                        results[status] = evaluate_quests(
                            tasks, None, 60, 'USEC', supplemental,
                            {name: 4 for name in ('Skier', 'Ragman', 'Prapor', 'Mechanic', 'Therapist',
                                                   'Peacekeeper', 'Jaeger', 'Ref', 'Fence')},
                            tour_stage=8, mode=mode, quest_statuses={required: status},
                        )[target]
                    expected = 'needs_review' if mode == 'pve' else 'potentially_available'
                    self.assertEqual(results[ACTIVE].state, expected)
                    self.assertEqual(results[COMPLETED].state, 'potentially_available')


class ProgressionSimulationTests(unittest.TestCase):
    def run_small(self, tasks, extra=None, policy=None, plan=(), faction='USEC'):
        supplemental = {task['id']: {'minPlayerLevel': task.get('minPlayerLevel', 1)}
                        for task in tasks}
        supplemental.update(extra or {})
        return run_scenario(tasks, supplemental, mode='regular', faction=faction,
                            policy=policy or Policy('default'), plan=plan)

    def test_no_unverified_or_missing_edge_is_started(self):
        tasks = [quest('open'), quest('verify', edge('missing', 'complete')),
                 quest('gated', edge('open', 'complete'), minPlayerLevel=3),
                 quest('bear', factionName='BEAR')]
        run = self.run_small(tasks, plan=(Checkpoint('level 3 observed', 3, 0),))
        self.assertEqual(run['initial']['gated'].state, 'upcoming')
        self.assertEqual(run['final']['gated'].state, COMPLETED)
        self.assertEqual(run['final']['verify'].state, 'needs_review')
        self.assertNotIn('verify', run['finalStatuses'])
        self.assertNotIn('bear', run['finalStatuses'])
        self.assertEqual(run['findings'], [])
        bear = self.run_small(tasks, faction='BEAR')
        self.assertEqual(bear['finalStatuses']['bear'], COMPLETED)
        self.assertNotIn('gated', bear['finalStatuses'])

    def test_exclusive_paths_depend_on_actual_turn_in(self):
        tasks = [quest('first'), quest('left', edge('first', 'active')),
                 quest('right', edge('first', 'active')), quest('either')]
        extra = {'left': {'failedBy': ['right']}, 'right': {'failedBy': ['left']},
                 'either': {'requiresAnyOf': ['left', 'right']}}
        for choice, rival in (('left', 'right'), ('right', 'left')):
            with self.subTest(choice=choice):
                run = self.run_small(tasks, extra, Policy(choice, (choice,)))
                self.assertEqual(run['finalStatuses'][choice], COMPLETED)
                self.assertEqual(run['finalStatuses'][rival], ACTIVE)
                self.assertTrue(run['final'][rival].uncertainties)
                self.assertEqual(run['finalStatuses']['either'], COMPLETED)
                self.assertEqual(run['satisfiedAlternatives']['either'], {choice})

    def test_opted_in_raid_failure_unlocks_a_failed_only_requirement(self):
        tasks = [quest('attempt', failConditions=[{'type': 'extract'}]),
                 quest('after', edge('attempt', 'failed'))]
        normal = self.run_small(tasks, policy=Policy('ordinary'))
        failed = self.run_small(tasks, policy=Policy('raid failure', raid_failure='attempt'))
        self.assertEqual(normal['finalStatuses'], {'attempt': COMPLETED})
        self.assertEqual(failed['finalStatuses'], {'attempt': FAILED, 'after': COMPLETED})
        self.assertTrue(any(event.get('questId') == 'attempt' and event['kind'] == 'raidFailure'
                            for event in failed['events']))

    def test_decreasing_checkpoints_rejected(self):
        with self.assertRaisesRegex(ValueError, 'non-monotonic'):
            self.run_small([], plan=(Checkpoint('first', 4, 0), Checkpoint('backwards', 3, 1)))


class DependencyAuditTests(unittest.TestCase):
    def test_missing_edges_are_separate_from_circular_and_contradictory_edges(self):
        tasks = [quest('a', edge('b', 'active')), quest('b', edge('a', 'complete')),
                 quest('neither', edge('a', 'active'), edge('a', 'failed')),
                 quest('missing', edge('gone', 'complete')),
                 quest('start'), quest('loop'), quest('entry', edge('loop', 'complete'))]
        extra = {'loop': {'requiresAnyOf': ['entry', 'start']}}
        audited = inspect_catalog(tasks, extra, 'regular')
        self.assertEqual(audited['missing']['missingReferences'], [{'questId': 'gone', 'kind': 'mandatory'}])
        self.assertFalse(audited['missing']['contradictoryDependencies'])
        self.assertIn(('a', 'b'), audited['a']['cycleComponents'])
        self.assertEqual(audited['b']['contradictoryDependencies'][0]['kind'], 'mandatoryStartCycle')
        self.assertEqual(audited['neither']['contradictoryDependencies'][0]['kind'], 'disjointMandatoryStatuses')
        self.assertIn(('entry', 'loop'), audited['entry']['cycleComponents'])
        self.assertFalse(audited['entry']['contradictoryDependencies'])
        self.assertFalse(audited['loop']['contradictoryDependencies'])


if __name__ == '__main__':
    unittest.main()
