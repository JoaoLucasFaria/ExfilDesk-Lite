"""Regression tests for source merging and curated LL fixes."""
import json
import unittest
from pathlib import Path

from app.models.pmc_availability import evaluate_quests
from app.models.pmc_requirement_catalog import (
    collect_trader_requirements, CURATED_TRADER_GATES,
)
from app.services.traders import TRADER_NAMES

JAEGER_ID = next(k for k, v in TRADER_NAMES.items() if v == 'Jaeger')


def task(qid, trader=JAEGER_ID):
    return {
        'id': qid, 'name': qid, 'trader': trader, 'factionName': 'Any',
        'minPlayerLevel': 0, 'taskRequirements': [],
        'traderRequirements': [], 'otherRequirements': [],
    }


class RequirementCatalogTests(unittest.TestCase):
    def eval(self, t, enrichment, ll):
        return evaluate_quests([t], set(), 1, 'USEC',
                               {t['id']: enrichment},
                               trader_levels={'Jaeger': ll})[t['id']]

    def test_sellout_ll1_blocks(self):
        qid = '5d25e2e286f77444001e2e48'
        self.assertEqual(self.eval(task(qid), {'id': qid}, 1).state, 'upcoming')
        self.assertIn('Jaeger LL2', ' '.join(self.eval(task(qid), {'id': qid}, 1).reasons))

    def test_factory_chief_ll1_blocks(self):
        qid = '60c0c018f7afb4354815096a'
        self.assertEqual(self.eval(task(qid), {'id': qid}, 1).state, 'upcoming')

    def test_curated_levels_require_exact_identity(self):
        self.assertEqual(self.eval(task('unrelated'), {'id': 'unrelated'}, 1).state,
                         'potentially_available')
        self.assertEqual(len(CURATED_TRADER_GATES), 2)

    def test_loyalty_only_ll2_is_enforced(self):
        t = task('example')
        row = {'loyalty': [{'trader': 'Jaeger', 'level': 2}]}
        self.assertEqual(self.eval(t, row, 1).state, 'upcoming')
        self.assertEqual(self.eval(t, row, 2).state, 'potentially_available')

    def test_loyalty_only_in_uploaded_snapshot(self):
        root = Path(__file__).resolve().parents[1]
        snap = root / 'cache' / 'pmc_requirements.json'
        if not snap.exists():
            self.skipTest('Snapshot not in local cache')
        rows = {x['id']: x for x in json.loads(snap.read_text(encoding='utf-8'))['quests']}
        only = next((x for x in rows.values()
                     if x.get('loyalty') == [{'trader': 'Jaeger', 'level': 2}]
                     and not x.get('traderRequirements')), None)
        self.assertIsNotNone(only)
        self.assertEqual(self.eval(task(only['id']), only, 1).state, 'upcoming')

    def test_reputation_unknown_cannot_be_auto_available(self):
        t = task('fence-reputation')
        row = {'traderRequirements': [
            {'trader': 'Fence', 'kind': 'reputation', 'compareMethod': '>=', 'value': 4}
        ]}
        self.assertEqual(self.eval(t, row, 4).state, 'needs_review')

    def test_malformed_loyalty_is_not_ignored(self):
        t = task('bad')
        self.assertEqual(self.eval(t, {'loyalty': [{'trader': 'Jaeger', 'level': '2'}]}, 2).state,
                         'needs_review')

    def test_merges_base_and_enriched_conservatively(self):
        t = task('merge')
        t['traderRequirements'] = [{'trader': JAEGER_ID, 'requirementType': 'level',
                                    'compareMethod': '>=', 'value': 3}]
        row = {'traderRequirements': [{'trader': 'Jaeger', 'kind': 'loyalty',
                                       'compareMethod': '>=', 'value': 2}]}
        req, errors = collect_trader_requirements(t, row)
        self.assertEqual(errors, ())
        self.assertEqual(len(req), 2)
        self.assertEqual(self.eval(t, row, 2).state, 'upcoming')


if __name__ == '__main__':
    unittest.main(verbosity=2)
