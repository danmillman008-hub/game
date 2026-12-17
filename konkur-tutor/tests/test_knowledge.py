import unittest

from tutor.knowledge import KnowledgeGraph
from tutor.mastery import MasteryModel

DOC = {"subjects": {
    "math": {"name": "ریاضی", "questions_in_exam": 30, "chapters": [
        {"id": "c1", "title": "c1", "topics": [
            {"id": "a", "title": "A", "weight": 0.5, "prereqs": []},
            {"id": "b", "title": "B", "weight": 0.3, "prereqs": ["a"]},
            {"id": "c", "title": "C", "weight": 0.2, "prereqs": ["b"]},
        ]}]}}}

CFG = {"mastery": {"p_init": 0.2, "p_learn": 0.25, "p_slip": 0.1, "p_guess": 0.2,
                   "mastered_threshold": 0.8, "min_unaided_correct": 1,
                   "fringe_mastered_threshold": 0.82}}


class TestGraph(unittest.TestCase):
    def setUp(self):
        self.g = KnowledgeGraph(DOC, {"math": 1.0})
        self.m = MasteryModel(CFG)

    def test_exam_share(self):
        self.assertAlmostEqual(self.g.exam_share("a"), 0.5)

    def test_cycle_rejected(self):
        bad = {"subjects": {"m": {"name": "m", "chapters": [
            {"id": "c", "title": "c", "topics": [
                {"id": "a", "title": "A", "weight": 0.5, "prereqs": ["b"]},
                {"id": "b", "title": "B", "weight": 0.5, "prereqs": ["a"]}]}]}}}
        with self.assertRaises(ValueError):
            KnowledgeGraph(bad)

    def test_fringe(self):
        st = {"a": {"p": 0.9, "unaided_correct": 2, "aided_correct": 0, "attempts": 2, "last": "x"}}
        self.assertEqual(self.g.outer_fringe(st, self.m), ["b"])
        st["b"] = {"p": 0.9, "unaided_correct": 2, "aided_correct": 0, "attempts": 2, "last": "x"}
        self.assertEqual(self.g.outer_fringe(st, self.m), ["c"])
        self.assertEqual(self.g.learning_zone(st, self.m), [])

    def test_ideals(self):
        res = self.g.enumerate_ideals()
        self.assertFalse(res["overflow"])
        states = {tuple(s) for s in res["states"]}
        self.assertIn((), states)
        self.assertIn(("a", "b", "c"), states)
        self.assertNotIn(("b",), states)  # not downward-closed
        self.assertEqual(len(states), 4)  # chain of 3 -> 4 ideals


if __name__ == "__main__":
    unittest.main()
