"""Integration test: build a tiny konkur-tutor root in a temp dir, then drive
the full loop — add questions, record answers, run an exam, read stats."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tutor.exams import exam_pct, est_trz
from tutor.models import new_question
from tutor.service import TutorService


def make_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="kt-test-"))
    (root / "knowledge" / "konkur-tajrobi").mkdir(parents=True)
    cfg = {
        "profile": {"name": "test", "field": "tajrobi", "hours_per_day": 8,
                    "started": "2026-12-17", "target_exam": "1406", "exam_date": "2027-07-01"},
        "subjects": {
            "zist": {"name": "زیست", "questions_in_exam": 4, "weight": 0.6,
                     "pct_mean": 50, "pct_std": 20, "trz_mean": 5000, "trz_std": 1500},
            "riazi": {"name": "ریاضی", "questions_in_exam": 2, "weight": 0.4,
                      "pct_mean": 50, "pct_std": 20, "trz_mean": 5000, "trz_std": 1500},
        },
        "mastery": {"p_init": 0.2, "p_learn": 0.25, "p_slip": 0.1, "p_guess": 0.2,
                    "mastered_threshold": 0.8, "min_unaided_correct": 2,
                    "fringe_mastered_threshold": 0.82},
        "flow": {"window": 10, "lo": 0.7, "hi": 0.85},
        "srs": {},
        "exam": {"negative_factor": 0.3333},
        "phases": [{"name": "فاز ۱", "until": "2027-07-01",
                    "review_share": 0.25, "teach_share": 0.45, "practice_share": 0.3}],
    }
    (root / "config.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    topics = {"subjects": {
        "zist": {"name": "زیست", "questions_in_exam": 4, "chapters": [
            {"id": "c1", "title": "c1", "topics": [
                {"id": "zist-01", "title": "DNA", "weight": 0.6, "prereqs": []},
                {"id": "zist-02", "title": "ATP", "weight": 0.4, "prereqs": ["zist-01"]}]}]},
        "riazi": {"name": "ریاضی", "questions_in_exam": 2, "chapters": [
            {"id": "c1", "title": "c1", "topics": [
                {"id": "riazi-01", "title": "تابع", "weight": 1.0, "prereqs": []}]}]}}}
    (root / "knowledge" / "konkur-tajrobi" / "topics.json").write_text(
        json.dumps(topics, ensure_ascii=False), encoding="utf-8")
    return root


class TestService(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.svc = TutorService(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_question_bank_roundtrip(self):
        q = new_question("سؤال تست", ["۱", "۲", "۳", "۴"], 2, "چون...", "zist-01", "zist",
                         difficulty=2, trap_tags=["sign"], source="test")
        self.svc.add_question(q)
        self.assertEqual(len(self.svc.list_questions()), 1)
        hits = self.svc.search_knowledge("سؤال")
        self.assertEqual(len(hits["questions"]), 1)
        with self.assertRaises(ValueError):
            self.svc.add_question({"id": "bad", "stem": "x", "options": ["a", "b"],
                                 "correct_index": 0, "explanation": "", "topic_id": "zist-01",
                                 "subject": "zist", "difficulty": 2})

    def test_record_answer_updates_everything(self):
        r = self.svc.record_answer("zist-01", True, aided=False, question_id=None,
                                   confidence=80, think_aloud="چون...")
        self.assertIn("mastery_pct", r)
        self.assertGreater(r["p"], 0.2)
        self.assertEqual(len(self.svc.store.read_jsonl("evidence.jsonl")), 1)
        r2 = self.svc.record_answer("zist-01", False, aided=False, category="deviation", trap="sign")
        self.assertEqual(len(self.svc.store.read_jsonl("mistakes.jsonl")), 1)
        st = self.svc.get_stats()
        self.assertEqual(st["mistakes"]["total"], 1)

    def test_next_topic_respects_prereqs(self):
        nt = self.svc.get_next_topic()
        # both zist-01 (share .6*.6=.36) and riazi-01 (share 1.0*.4=.40) are fringe;
        # highest exam share wins -> riazi-01; zist-02 stays locked until zist-01 mastered
        self.assertEqual(nt["topic_id"], "riazi-01")
        self.assertNotEqual(nt["topic_id"], "zist-02")
        for _ in range(3):
            self.svc.record_answer("zist-01", True, aided=False)
        nt = self.svc.get_next_topic()
        self.assertIn(nt["topic_id"], {"zist-02", "riazi-01"})

    def test_exam_lifecycle_and_scoring(self):
        qs = [new_question(f"س {i}", ["۱", "۲", "۳", "۴"], i % 4, "e",
                           "zist-01" if i < 3 else "riazi-01", "zist" if i < 3 else "riazi",
                           difficulty=2) for i in range(4)]
        self.svc.add_questions(qs)
        ex = self.svc.start_exam("single", subject="zist", n=3)
        qids = [q["id"] for q in ex["questions"]]
        # answer all correctly except one
        for i, q in enumerate(ex["questions"]):
            correct_choice = next(qq["correct_index"] for qq in qs if qq["id"] == q["id"])
            self.svc.submit_exam_answer(ex["id"], i, correct_choice if i < 2 else (correct_choice + 1) % 4)
        res = self.svc.finish_exam(ex["id"])
        r = res["per_subject"]["zist"]
        self.assertEqual((r["n"], r["correct"], r["wrong"]), (3, 2, 1))
        # official formula: (3*2 - 1) / (3*3) * 100 = 55.56
        self.assertAlmostEqual(r["pct"], round(exam_pct(2, 1, 3), 2), places=2)
        self.assertEqual(len(self.svc.store.read_jsonl("mistakes.jsonl")), 1)
        self.assertTrue(res["overall_est_trz"] is not None)
        self.assertEqual(len(self.svc.store.read_jsonl("exams_history.jsonl")), 1)

    def test_exam_pct_formula(self):
        self.assertAlmostEqual(exam_pct(3, 1, 10), (9 - 1) / 30 * 100)
        self.assertEqual(exam_pct(0, 0, 0), 0.0)

    def test_est_trz(self):
        cfg = {"pct_mean": 50, "pct_std": 20, "trz_mean": 5000, "trz_std": 1500}
        self.assertEqual(est_trz(50, cfg), 5000)
        self.assertEqual(est_trz(70, cfg), 6500)

    def test_plan_today(self):
        plan = self.svc.get_plan_today()
        self.assertIn("blocks", plan)
        self.assertTrue(any(b["type"] == "teach" for b in plan["blocks"]))

    def test_learner_brief(self):
        b = self.svc.get_learner_brief()
        self.assertIn("profile", b)
        self.assertIn("plan_today", b)

    def test_ingest_and_content(self):
        r = self.svc.ingest_text("monta-paste", "سؤال تستی. متن خام")
        self.assertTrue(r["saved_to"].endswith(".txt"))
        c = self.svc.add_content("zist", "DNA", "بدنه", topic_id="zist-01", source_ref="p.12")
        self.assertTrue(c["saved_to"].endswith(".md"))
        t = self.svc.get_topic("zist-01")
        self.assertEqual(len(t["content_files"]), 1)


if __name__ == "__main__":
    unittest.main()
