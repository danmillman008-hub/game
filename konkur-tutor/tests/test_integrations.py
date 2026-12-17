"""Tests for the connector integrations (linear / supabase / calendar / vercel
payload builders + prepare_sync orchestrator + MCP tools)."""
import json
import unittest

from test_service_exams import make_root
from tutor.integrations import calendar as cal
from tutor.integrations import linear as lin
from tutor.integrations import supabase as sup
from tutor.integrations import vercel as ver
from tutor.integrations.sync import TARGETS, prepare_sync, record_remote
from tutor.mcp_server import MCPServer
from tutor.service import TutorService


class TestLinearPayloads(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.svc = TutorService(self.root)
        self.svc.record_answer("zist-01", True, False, question_id="q1")
        self.svc.record_answer("zist-01", False, False, question_id="q2")

    def test_project(self):
        p = lin.build_project(self.svc.cfg)
        self.assertIn("کنکور", p["name"])
        self.assertEqual(p["target_date"], "2027-07-01")
        self.assertLessEqual(len(p["description"]), 255)
        self.assertIn("فاز", p["content"])

    def test_milestones_match_phases(self):
        ms = lin.build_milestones(self.svc.cfg)
        self.assertEqual(len(ms), len(self.svc.cfg["phases"]))
        self.assertEqual(ms[0]["target_date"], self.svc.cfg["phases"][0]["until"])

    def test_issues(self):
        issues = lin.build_issues(self.svc)
        titles = " ".join(i["title"] for i in issues)
        self.assertIn("مبحث بعدی", titles)
        for i in issues:
            self.assertIn(i["priority"], (0, 1, 2, 3, 4))
            self.assertTrue(i["title"])
            self.assertTrue(i["description"])

    def test_project_update(self):
        u = lin.build_project_update(self.svc)
        self.assertIn(u["health"], ("onTrack", "atRisk", "offTrack"))
        self.assertIn("تسلط", u["body"])
        self.assertIn("فاز", u["body"])


class TestSupabasePayloads(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.svc = TutorService(self.root)
        self.svc.record_answer("zist-01", True, False, question_id="q1",
                               think_aloud="it's a trap with a quote 'x'")
        self.svc.record_answer("zist-01", False, False, question_id="q2",
                               category="calculation", trap="sign")

    def test_schema_idempotent(self):
        s = sup.schema_sql()
        for t in sup.TABLES:
            self.assertIn(t, s)
        self.assertEqual(s.count("CREATE TABLE IF NOT EXISTS"), len(sup.TABLES))
        self.assertIn("ENABLE ROW LEVEL SECURITY", s)

    def test_upserts(self):
        ups = sup.upsert_statements(self.svc)
        joined = "\n".join(ups)
        self.assertIn("ON CONFLICT (topic_id)", joined)
        self.assertIn("''x''", joined)  # single-quote escaping
        self.assertIn("INSERT INTO evidence", joined)
        self.assertIn("INSERT INTO mistakes", joined)
        self.assertIn("sync_meta", joined)
        self.assertEqual(sum("INSERT INTO mastery" in u for u in ups), 1)  # zist-01 only


class TestCalendarPayloads(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.svc = TutorService(self.root)

    def test_events_cover_plan_back_to_back(self):
        plan = self.svc.get_plan_today(8)
        evs = cal.build_study_events(plan, "Asia/Tehran", 8)
        self.assertEqual(len(evs), len(plan["blocks"]))
        total = 0
        for e, b in zip(evs, plan["blocks"]):
            self.assertLess(e["start"]["date_time"], e["end"]["date_time"])
            self.assertEqual(e["start"]["time_zone"], "Asia/Tehran")
            self.assertIn("konkur_tutor_block", e["extended_properties"]["private"][0]["key"])
            total += b.get("minutes") or (180 if b["type"] == "exam" else 60)
        for i in range(1, len(evs)):
            self.assertEqual(evs[i]["start"]["date_time"], evs[i - 1]["end"]["date_time"])
        self.assertGreaterEqual(total, 400)  # 8h plan ≈ 480 min

    def test_calendar_meta(self):
        m = cal.build_calendar_meta()
        self.assertIn("کنکور", m["summary"])
        self.assertEqual(m["time_zone"], "Asia/Tehran")


class TestVercelAndSync(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.svc = TutorService(self.root)

    def test_vercel_payload(self):
        p = ver.build_dashboard_deploy(self.svc)
        self.assertEqual(p["files"][0]["file"], "index.html")
        self.assertIn("<", p["files"][0]["data"])
        self.assertGreater(len(p["files"][0]["data"]), 500)

    def test_prepare_sync_writes_all_files(self):
        man = prepare_sync(self.svc)
        self.assertEqual(set(man["targets"]), set(TARGETS))
        sync = self.root / "state" / "sync"
        for f in ["linear.json", "supabase_schema.sql", "supabase_upserts.json",
                  "calendar.json", "vercel.json", "manifest.json"]:
            self.assertTrue((sync / f).exists(), f)
        linj = json.loads((sync / "linear.json").read_text(encoding="utf-8"))
        self.assertIn("project", linj)
        self.assertIn("issues", linj)

    def test_prepare_sync_subset_and_bad_target(self):
        man = prepare_sync(self.svc, ["linear"])
        self.assertEqual(list(man["targets"]), ["linear"])
        with self.assertRaises(ValueError):
            prepare_sync(self.svc, ["nope"])

    def test_record_remote(self):
        rec = record_remote(self.svc, "linear", {"project_id": "p123"})
        self.assertEqual(rec["data"]["project_id"], "p123")
        rows = (self.root / "state" / "sync" / "remote.jsonl").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(rows), 1)
        with self.assertRaises(ValueError):
            record_remote(self.svc, "nope", {})

    def test_service_and_mcp_wiring(self):
        man = self.svc.prepare_sync(["supabase"])
        self.assertEqual(list(man["targets"]), ["supabase"])
        srv = MCPServer(self.svc)
        tools = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertIn("prepare_sync", names)
        self.assertIn("record_remote", names)
        r = srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                        "params": {"name": "prepare_sync", "arguments": {"targets": ["calendar"]}}})
        self.assertFalse(r["result"]["isError"])
        out = json.loads(r["result"]["content"][0]["text"])
        self.assertEqual(list(out["targets"]), ["calendar"])
        r2 = srv.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                         "params": {"name": "record_remote",
                                    "arguments": {"target": "vercel", "data": {"url": "https://x.example"}}}})
        self.assertFalse(r2["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
