import unittest

from tutor.flow import FlowTracker
from tutor.scheduler import due_topics, quality_of, record_review, sm2_update


class TestSM2(unittest.TestCase):
    def test_first_reviews(self):
        card = {}
        sm2_update(card, 5, "2026-12-17")
        self.assertEqual((card["reps"], card["interval"]), (1, 1))
        sm2_update(card, 5, "2026-12-18")
        self.assertEqual((card["reps"], card["interval"]), (2, 6))
        sm2_update(card, 5, "2026-12-24")
        self.assertEqual(card["reps"], 3)
        self.assertEqual(card["interval"], 16)   # SM-2: round(6 * EF 2.7)
        self.assertEqual(card["due"], "2027-01-09")

    def test_fail_resets(self):
        card = {"ease": 2.6, "interval": 6, "reps": 2, "due": "2026-12-20", "last_q": 5}
        sm2_update(card, 1, "2026-12-20")
        self.assertEqual((card["reps"], card["interval"]), (0, 1))
        self.assertEqual(card["due"], "2026-12-21")

    def test_ease_floor(self):
        card = {"ease": 1.3, "interval": 10, "reps": 5, "due": "2026-12-20", "last_q": 0}
        sm2_update(card, 0, "2026-12-20")
        self.assertGreaterEqual(card["ease"], 1.3)

    def test_quality_mapping(self):
        self.assertEqual(quality_of(True, False), 5)
        self.assertEqual(quality_of(True, True), 3)
        self.assertEqual(quality_of(False, False), 1)
        self.assertEqual(quality_of(False, True), 0)

    def test_due_topics(self):
        srs = {"a": {"due": "2026-12-17"}, "b": {"due": "2026-12-10"}, "c": {"due": "2027-01-01"}}
        # due date == today counts as due; sorted oldest first
        self.assertEqual(due_topics(srs, "2026-12-17"), ["b", "a"])

    def test_record_review(self):
        srs = {}
        record_review(srs, "x", True, False, "2026-12-17")
        self.assertIn("x", srs)
        self.assertEqual(srs["x"]["reps"], 1)


class TestFlow(unittest.TestCase):
    def test_band(self):
        ft = FlowTracker(window=10, lo=0.70, hi=0.85)
        for r in [True] * 8 + [False] * 2:
            ft.update(r)
        self.assertTrue(ft.in_band())
        self.assertEqual(ft.direction(), "steady")  # 0.80 in [0.70, 0.85]

    def test_too_easy_goes_harder(self):
        ft = FlowTracker(window=10, lo=0.70, hi=0.85)
        for r in [True] * 9 + [False]:
            ft.update(r)
        self.assertEqual(ft.rate(), 0.9)
        self.assertEqual(ft.direction(), "harder")
        self.assertFalse(ft.in_band())

    def test_too_hard_goes_easier(self):
        ft = FlowTracker(window=4, lo=0.70, hi=0.85)
        for r in [False, False, False]:
            ft.update(r)
        self.assertEqual(ft.direction(), "easier")

    def test_window_trims(self):
        ft = FlowTracker(window=3, lo=0.70, hi=0.85)
        for r in [False, False, False, True, True, True]:
            ft.update(r)
        self.assertEqual(ft.rate(), 1.0)  # only last 3 kept

    def test_mix_sums_to_one(self):
        for d in ("steady", "harder", "easier"):
            ft = FlowTracker()
            mix = ft.difficulty_mix()
            self.assertAlmostEqual(sum(mix.values()), 1.0)


if __name__ == "__main__":
    unittest.main()
