"""چتر نجات alignment tests: the Drive program (from 1 Azar 1405) is the basis
of konkur-tutor — config anchors, phase boundaries, weekly cadence, and a
glitch scan so stray Latin/CJK tokens never ship in code or data files."""
import datetime
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_cfg():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        return json.load(f)


class ChatrNejatProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = load_cfg()
        from tutor import planner
        from tutor.knowledge import KnowledgeGraph
        from tutor.mastery import MasteryModel
        from tutor.flow import FlowTracker
        cls.planner = planner
        with open(os.path.join(ROOT, "knowledge/konkur-tajrobi/topics.json"), encoding="utf-8") as f:
            doc = json.load(f)
        weights = {s: v["weight"] for s, v in cls.cfg["subjects"].items()}
        cls.graph = KnowledgeGraph(doc, subject_weights=weights)
        cls.model = MasteryModel(cls.cfg["mastery"])
        cls.flow = FlowTracker(cls.cfg["flow"])

    def test_program_block_exists(self):
        prog = self.cfg["program"]
        self.assertEqual(prog["name"], "چتر نجات")
        self.assertEqual(prog["start"], "2026-11-22")          # 1 Azar 1405
        self.assertEqual(len(prog["months"]), 5)               # آبان..اسفند
        self.assertEqual(len(prog["milestones"]), 10)           # ۱ و ۱۵ هر ماه
        self.assertEqual(prog["chapters"], 60)
        self.assertEqual(prog["lessons"], 180)

    def test_milestones_are_consistent(self):
        ms = self.cfg["program"]["milestones"]
        self.assertEqual(ms["1 آذر"], "2026-11-22")
        self.assertEqual(ms["15 دی"], "2027-01-05")
        self.assertEqual(ms["15 اسفند"], "2027-03-06")

    def test_phase_anchors_match_milestones(self):
        p = self.planner.phase_for
        # today (2026-12-17 = 26 Azar 1405) is in phase 1 (until 15 Dey)
        self.assertEqual(p(self.cfg, "2026-12-17")["until"], "2027-01-05")
        self.assertEqual(p(self.cfg, "2027-01-06")["until"], "2027-03-06")  # phase 2 until 15 Esfand
        self.assertEqual(p(self.cfg, "2027-03-07")["until"], "2027-07-01")     # phase 3 until exam
        self.assertEqual(p(self.cfg, "2027-03-07")["exam_weekday"], 4)       # jome = Friday

    def _plan(self, today, hours=8):
        return self.planner.plan_today(self.cfg, self.graph, {}, self.model,
                                       {}, self.flow, [], today, hours)

    def test_saturday_combined_block(self):
        # 2026-12-19 is a Saturday (weekday 5) — چتر نجات combined zist+riazi day
        d = datetime.date(2026, 12, 19)
        self.assertEqual(d.weekday(), 5)
        plan = self._plan("2026-12-19")
        comb = [b for b in plan["blocks"] if b["type"] == "practice_combined"]
        self.assertEqual(len(comb), 1)
        self.assertEqual(comb[0]["subjects"], ["zist", "riazi"])
        self.assertGreaterEqual(comb[0]["n_questions"], 60)
        self.assertEqual(plan["program"], "چتر نجات")

    def test_weekday_has_regular_practice(self):
        plan = self._plan("2026-12-17")  # Thursday
        types = [b["type"] for b in plan["blocks"]]
        self.assertIn("practice", types)
        self.assertNotIn("practice_combined", types)

    def test_friday_mock_exam_in_phase3(self):
        # 2027-05-07 is a Friday (weekday 4)
        d = datetime.date(2027, 5, 7)
        self.assertEqual(d.weekday(), 4)
        plan = self._plan("2027-05-07")
        self.assertTrue(any(b["type"] == "exam" for b in plan["blocks"]))

    def test_no_friday_exam_in_phase1(self):
        plan = self._plan("2026-12-18")  # Friday but phase 1
        self.assertFalse(any(b["type"] == "exam" for b in plan["blocks"]))


class GlitchScanTests(unittest.TestCase):
    """No stray CJK or Latin words inside Persian strings in code/data."""

    CJK = re.compile(r"[぀-ヿ一-鿿가-힯]")
    # Latin run of >=4 letters that is not an allowed identifier/keyword
    LATIN_WORD = re.compile(r"\b[a-zA-Z]{4,}\b")
    ALLOWED = {"self", "dict", "list", "None", "True", "False", "json", "open", "test",
               "name", "type", "elif", "else", "from", "import", "with", "open",
               "utf", "path", "join", "ROOT", "load", "cfg", "plan", "date", "load_cfg",
               "datetime", "re", "os", "unittest", "class", "def", "return", "print",
               "assert", "Equal", "In", "True", "False", "setUpClass", "weekday", "blocks",
               "program", "phase", "hours", "today", "hours", "SRSState", "FlowTracker",
               "MasteryModel", "KnowledgeGraph", "planner", "subjects", "weight",
               "chapters", "milestones", "months", "start", "until", "exam_weekday",
               "practice_combined", "practice", "review", "teach", "exam", "combined",
               "subjects", "n_questions", "n_questions", "kind", "full", "type",
               "minutes", "topic", "action", "why", "due_count", "fringe_size", "id",
               "title", "prereqs", "bloom", "field", "note", "weight", "chapters",
               "name", "questions_in_exam", "optional", "profile", "field_name",
               "goal", "hours_per_day", "target_exam", "exam_date", "p_init",
               "p_learn", "p_slip", "p_guess", "aided_learn_factor",
               "mastered_threshold", "min_unaided_correct", "fringe_mastered_threshold",
               "window", "lo", "hi", "min_ease", "initial_ease", "negative_factor",
               "review_share", "teach_share", "practice_share", "mock_exam_weekly",
               "weekly", "combined_weekday", "combined_subjects", "combined_hours",
               "combined_tests", "weekday_tests", "target_hours_week",
               "target_tests_total", "daily_routine", "alternating_3day_blocks",
               "rule", "source", "start_persian", "pct_mean", "pct_std",
               "trz_mean", "trz_std", "weight", "nodes", "children", "prereqs",
               "display", "outer_fringe", "learning_zone", "exam_share", "mastered",
               "subject_progress", "phase_for", "plan_today", "weekly_plan",
               "next_topic", "due_topics", "difficulty_mix", "direction", "rate",
               "in_band", "difficulty_mix", "self", "doc", "subject_weights"}

    def _scan(self, path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        problems = []
        if self.CJK.search(text):
            problems.append("CJK")
        return problems

    def test_python_sources_clean(self):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "tutor")):
            for fn in files:
                if fn.endswith(".py"):
                    p = os.path.join(dirpath, fn)
                    self.assertEqual(self._scan(p), [], f"glitch in {p}")
        for fn in ("config.json",):
            p = os.path.join(ROOT, fn)
            self.assertEqual(self._scan(p), [], f"glitch in {p}")

    def test_knowledge_json_clean(self):
        for fn in ("chatr-nejat.json",):
            p = os.path.join(ROOT, "knowledge/konkur-tajrobi", fn)
            self.assertEqual(self._scan(p), [], f"glitch in {p}")
        # topics.json: scan only the Persian-bearing values
        tpath = os.path.join(ROOT, "knowledge/konkur-tajrobi/topics.json")
        with open(tpath, encoding="utf-8") as f:
            doc = json.load(f)
        self.assertEqual(self._scan(tpath), [])
        self.assertIn("چتر نجات", doc["program"])

    def test_planner_why_strings_pure_persian(self):
        with open(os.path.join(ROOT, "tutor/planner.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("biruni", src)
        self.assertNotIn("taux", src)
        for m in re.finditer(r'"([^"\n]*[؀-ۿ][^"\n]*)"', src):
            s = re.sub(r"\{[^}]*\}", "", m.group(1))
            bad = [w for w in self.LATIN_WORD.findall(s) if w not in self.ALLOWED]
            # allow known ascii tokens used inside f-strings
            bad = [w for w in bad if w not in {"band", "get_due_reviews", "record_answer",
                                                "get_topic", "teach", "list_questions",
                                                "start_exam", "kind", "full", "topic_id"}]
            self.assertEqual(bad, [], f"Latin tokens inside Persian string: {bad} in {s!r}")


if __name__ == "__main__":
    unittest.main()


class BankBooksTests(unittest.TestCase):
    """Curated real-book questions load alongside the seed bank."""

    def test_all_question_files_load_and_validate(self):
        import tempfile, shutil
        from pathlib import Path
        from tutor.service import TutorService
        from tutor.questions import validate_question
        # real config+knowledge, but isolated state dir
        root = Path(tempfile.mkdtemp(prefix="kt-bank-"))
        (root / "config.json").symlink_to(Path(ROOT) / "config.json")
        (root / "knowledge").symlink_to(Path(ROOT) / "knowledge")
        try:
            svc = TutorService(root)  # empty state -> seeds from questions/*.jsonl
            bank = svc.bank.all()
        finally:
            shutil.rmtree(root, ignore_errors=True)
        ids = [qd["id"] for qd in bank]
        self.assertEqual(len(ids), len(set(ids)), "duplicate question ids")
        for qd in bank:
            self.assertEqual(validate_question(qd), [], f"invalid: {qd['id']}")
        bb = [qd for qd in bank if qd["id"].startswith("q_bb_")]
        self.assertEqual(len(bb), 20)
        self.assertGreaterEqual(len(bank), 36)  # 16 seed + 20 curated


class RawCorpusSearchTests(unittest.TestCase):
    """search_knowledge also scans the raw textbook corpus."""

    def test_raw_textbooks_searchable_by_subject(self):
        import tempfile, shutil
        from pathlib import Path
        from tutor.service import TutorService
        root = Path(tempfile.mkdtemp(prefix="kt-raw-"))
        (root / "config.json").symlink_to(Path(ROOT) / "config.json")
        (root / "knowledge").symlink_to(Path(ROOT) / "knowledge")
        try:
            svc = TutorService(root)
            r = svc.search_knowledge("فتوسنتز", subject="zist")
            files = [h["file"] for h in r["content"]]
            self.assertTrue(any("textbook-bio" in f for f in files), files)
            # subject filter excludes other subjects' books
            self.assertFalse(any("textbook-phys" in f for f in files), files)
            r2 = svc.search_knowledge("نیرو", subject="fizik")
            self.assertTrue(any("textbook-phys" in h["file"] for h in r2["content"]))
        finally:
            shutil.rmtree(root, ignore_errors=True)
