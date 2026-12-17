import unittest

from tutor.mastery import MasteryModel, bkt_update, ewma_mastery

CFG = {"mastery": {"p_init": 0.2, "p_learn": 0.25, "p_slip": 0.10, "p_guess": 0.20,
                   "aided_learn_factor": 0.5, "mastered_threshold": 0.80,
                   "min_unaided_correct": 3, "fringe_mastered_threshold": 0.82}}


class TestBKT(unittest.TestCase):
    def test_known_value_correct(self):
        # p=0.2, correct: p_known=0.4, num=0.36, den=0.36+0.12=0.48 -> 0.75
        self.assertAlmostEqual(bkt_update(0.2, True, CFG["mastery"]), 0.75, places=6)

    def test_known_value_wrong(self):
        # p_known=0.4, num=0.04, den=0.04+0.48=0.52
        self.assertAlmostEqual(bkt_update(0.2, False, CFG["mastery"]), 0.04 / 0.52, places=6)

    def test_ewma(self):
        self.assertAlmostEqual(ewma_mastery([True, True, False], alpha=0.5), 0.375, places=6)


class TestMasteryModel(unittest.TestCase):
    def test_mastery_reachable_in_3_unaided(self):
        m = MasteryModel(CFG)
        st = {}
        for _ in range(3):
            m.record(st, "t1", True, aided=False)
        self.assertTrue(m.is_mastered(st["t1"]))  # fixes Gramophone EVAL bug Q4
        self.assertGreater(st["t1"]["p"], 0.8)

    def test_aided_never_counts_as_unaided(self):
        m = MasteryModel(CFG)
        st = {}
        for _ in range(10):
            m.record(st, "t2", True, aided=True)
        self.assertEqual(st["t2"]["unaided_correct"], 0)
        self.assertFalse(m.is_mastered(st["t2"]))

    def test_wrong_hurts(self):
        m = MasteryModel(CFG)
        st = {}
        m.record(st, "t3", False, aided=False)
        self.assertLess(st["t3"]["p"], 0.2)


if __name__ == "__main__":
    unittest.main()
