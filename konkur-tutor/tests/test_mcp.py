import json
import unittest

from test_service_exams import make_root
from tutor.mcp_server import MCPServer
from tutor.service import TutorService


class TestMCP(unittest.TestCase):
    def setUp(self):
        self.root = make_root()
        self.svc = TutorService(self.root)
        self.server = MCPServer(self.svc)

    def call(self, method, params=None, mid=1):
        msg = {"jsonrpc": "2.0", "id": mid, "method": method}
        if params is not None:
            msg["params"] = params
        return self.server.handle(msg)

    def test_initialize(self):
        r = self.call("initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["result"]["capabilities"])

    def test_unknown_protocol_falls_back(self):
        r = self.call("initialize", {"protocolVersion": "1999-01-01"})
        self.assertIn(r["result"]["protocolVersion"], ["2025-06-18", "2025-03-26", "2024-11-05"])

    def test_tools_list(self):
        r = self.call("tools/list")
        names = [t["name"] for t in r["result"]["tools"]]
        for expected in ["get_learner_brief", "record_answer", "start_exam", "finish_exam",
                         "get_plan_today", "search_knowledge", "add_questions"]:
            self.assertIn(expected, names)
        for t in r["result"]["tools"]:
            self.assertIn("inputSchema", t)

    def test_tools_call_roundtrip(self):
        r = self.call("tools/call", {"name": "get_stats", "arguments": {}})
        payload = json.loads(r["result"]["content"][0]["text"])
        self.assertIn("subjects", payload)
        self.assertFalse(r["result"]["isError"])

    def test_tools_call_record_answer(self):
        r = self.call("tools/call", {"name": "record_answer", "arguments": {
            "topic_id": "zist-01", "correct": True, "aided": False,
            "confidence": 90, "think_aloud": "چون DNA..."}})
        self.assertFalse(r["result"]["isError"])
        payload = json.loads(r["result"]["content"][0]["text"])
        self.assertEqual(payload["topic_id"], "zist-01")
        self.assertGreater(payload["p"], 0.2)

    def test_tools_call_error(self):
        r = self.call("tools/call", {"name": "record_answer",
                                    "arguments": {"topic_id": "nope", "correct": True, "aided": False}})
        self.assertTrue(r["result"]["isError"])

    def test_unknown_method(self):
        r = self.call("bogus/method")
        self.assertIn("error", r)

    def test_notification_returns_none(self):
        self.assertIsNone(self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))


if __name__ == "__main__":
    unittest.main()
