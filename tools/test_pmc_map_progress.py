"""Run: python -m tools.test_pmc_map_progress"""
import unittest
from app.models.pmc_map_progress import map_travel_hint


class MapProgressTests(unittest.TestCase):
    def test_shoreline_travel_requires_later_tour(self):
        task = {'map': '5704e554d2720bac5b8b456e'}
        self.assertIn('may still be locked', map_travel_hint(task, 1))
        self.assertIn('expected to be accessible', map_travel_hint(task, 7))

    def test_icebreaker_is_not_unlocked_by_tour_completion(self):
        task = {'map': '69af492a4819ea4ba10a69c5'}
        self.assertIn('separate progression', map_travel_hint(task, 8))

    def test_no_map_is_not_a_blocker(self):
        self.assertIsNone(map_travel_hint({'map': None}, 0))

    def test_travel_access_is_advisory(self):
        task = {'map': '56f40101d2720b2a4d8b45d6'}
        self.assertIn('trader may nevertheless offer', map_travel_hint(task, 0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
