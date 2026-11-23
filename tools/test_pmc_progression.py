"""Run with: python -m tools.test_pmc_progression"""

import unittest

from app.models.pmc_progression import (
    confirmed_completion_requirements,
    estimated_unlock_depth,
    immediate_prerequisites,
)


def quest(qid, requirements=None):
    return {
        "id": qid,
        "name": qid,
        "taskRequirements": [
            {"task": {"id": other}, "status": states}
            for other, states in (requirements or [])
        ],
    }


class ProgressionTests(unittest.TestCase):
    def setUp(self):
        self.tasks = {
            "a": quest("a"),
            "b": quest("b", [("a", ["Complete"])]),
            "c": quest("c", [("b", ["complete"])]),
            "d": quest("d", [("a", ["complete"]), ("c", ["complete"])]),
        }

    def test_root_has_no_missing_quest_prerequisites(self):
        self.assertEqual(estimated_unlock_depth("a", self.tasks, set()), 0)

    def test_linear_chain(self):
        self.assertEqual(estimated_unlock_depth("c", self.tasks, set()), 2)

    def test_branches_use_longest_chain(self):
        self.assertEqual(estimated_unlock_depth("d", self.tasks, set()), 3)

    def test_completion_shortens_chain(self):
        self.assertEqual(estimated_unlock_depth("d", self.tasks, {"a", "b"}), 1)
        self.assertEqual(estimated_unlock_depth("d", self.tasks, {"a", "b", "c"}), 0)

    def test_unknown_and_active_status_not_counted_as_completed_gate(self):
        t = quest("e", [("a", ["active"]), ("b", ["complete", "failed"])])
        self.assertEqual(confirmed_completion_requirements(t), ())
        self.assertEqual(estimated_unlock_depth("e", {**self.tasks, "e": t}, set()), 0)
        self.assertEqual(len(immediate_prerequisites(t)), 2)

    def test_cycles_do_not_loop(self):
        a = quest("a", [("b", ["complete"])])
        b = quest("b", [("a", ["complete"])])
        self.assertLessEqual(estimated_unlock_depth("a", {"a": a, "b": b}, set()), 2)

    def test_missing_unknown_id_is_counted_as_one_known_edge(self):
        task = quest("x", [("missing", ["complete"])])
        self.assertEqual(estimated_unlock_depth("x", {"x": task}, set()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
