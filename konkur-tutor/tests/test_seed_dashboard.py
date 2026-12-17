"""Seed bank + dashboard tests."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from test_service_exams import make_root
from tutor.service import TutorService

SEED = [
    {"id": "seed-t1", "stem": "سؤال ۱", "options": ["الف", "ب", "ج", "د"],
     "correct_index": 0, "explanation": "e", "topic_id": "zist-01", "subject": "zist",
     "difficulty": 2, "trap_tags": ["reading"], "source": "seed", "exam_year": None,
     "created_at": "2026-12-17T00:00:00+00:00"},
    {"id": "seed-t2", "stem": "سؤال ۲", "options": ["الف", "ب", "ج", "د"],
     "correct_index": 1, "explanation": "e", "topic_id": "riazi-01", "subject": "riazi",
     "difficulty": 1, "trap_tags": [], "source": "seed", "exam_year": None,
     "created_at": "2026-12-17T00:00:00+00:00"},
]


class TestSeedAndDashboard(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        qdir = self.root / "knowledge" / "konkur-tajrobi" / "questions"
        qdir.mkdir(parents=True, exist_ok=True)
        (qdir / "seed.jsonl").write_text(
            "\n".join(json.dumps(q, ensure_ascii=False) for q in SEED), encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_seed_loaded_once(self):
        svc = TutorService(self.root)
        self.assertEqual(len(svc.list_questions()), 2)
        # idempotent: re-init must not duplicate
        svc2 = TutorService(self.root)
        self.assertEqual(len(svc2.list_questions()), 2)
        # searchable via FTS
        hits = svc2.search_knowledge("سؤال")
        self.assertEqual(len(hits["questions"]), 2)

    def test_dashboard_renders(self):
        svc = TutorService(self.root)
        svc.record_answer("zist-01", True, aided=False, confidence=80)
        out = self.root / "state" / "dashboard.html"
        r = svc.render_dashboard(str(out))
        self.assertTrue(out.exists())
        doc = out.read_text(encoding="utf-8")
        self.assertIn("<html", doc)
        self.assertIn("زیست", doc)
        self.assertIn("rtl", doc)
        self.assertIn(r["path"], str(out))


if __name__ == "__main__":
    unittest.main()
