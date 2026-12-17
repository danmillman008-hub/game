"""Minimal MCP (Model Context Protocol) stdio server — stdlib only.

Implements the MCP basics any client (Claude Desktop, Codex, …) needs:
initialize, notifications/*, ping, tools/list, tools/call — JSON-RPC 2.0,
one message per line on stdin/stdout.

Run:  python3 -m tutor.mcp_server --root /path/to/konkur-tutor
Register in an MCP client, e.g. Claude Desktop:
  {"mcpServers": {"konkur-tutor": {"command": "python3",
     "args": ["-m", "tutor.mcp_server", "--root", "/path/to/konkur-tutor"]}}}
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tutor import __version__  # noqa: E402
from tutor.service import TutorService  # noqa: E402

SUPPORTED_PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]


def _schema(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props,
            "required": required or [], "additionalProperties": False}


def _s(props: dict, required: list[str] | None = None) -> dict:
    return _schema(props, required)


TOOLS = [
    {"name": "get_learner_brief",
     "description": "One-call context dump at session start: profile, today's plan, next topic, due reviews, stats (learn-shell get_learner_brief pattern).",
     "inputSchema": _s({})},
    {"name": "get_plan_today",
     "description": "Today's study plan: review/teach/practice blocks with minutes and rationale.",
     "inputSchema": _s({"hours": {"type": "number", "description": "override hours per day"}})},
    {"name": "get_weekly_plan",
     "description": "Weekly minute allocation per subject ∝ exam weight × missing mastery.",
     "inputSchema": _s({})},
    {"name": "get_due_reviews",
     "description": "Topics whose spaced review is due now (SRS).",
     "inputSchema": _s({})},
    {"name": "get_next_topic",
     "description": "Recommended next topic from the KST outer fringe, with an explicit 'why'.",
     "inputSchema": _s({})},
    {"name": "get_topic",
     "description": "Full topic node: prereqs, mastery, SRS card, question count, linked content files.",
     "inputSchema": _s({"topic_id": {"type": "string"}}, ["topic_id"])},
    {"name": "search_knowledge",
     "description": "Search the question bank (FTS) and ingested content chunks.",
     "inputSchema": _s({"query": {"type": "string"}, "subject": {"type": "string"},
                        "limit": {"type": "integer", "default": 10}}, ["query"])},
    {"name": "list_questions",
     "description": "List bank questions, filterable by topic/subject/difficulty.",
     "inputSchema": _s({"topic_id": {"type": "string"}, "subject": {"type": "string"},
                        "difficulty": {"type": "integer", "enum": [1, 2, 3]},
                        "limit": {"type": "integer", "default": 50}})},
    {"name": "get_question",
     "description": "Fetch one full question (stem, options, answer, explanation, traps).",
     "inputSchema": _s({"question_id": {"type": "string"}}, ["question_id"])},
    {"name": "record_answer",
     "description": "Record one graded attempt: updates BKT mastery, SRS card, flow band, appends evidence; auto-logs a mistake when wrong. `aided=true` never counts as unaided mastery.",
     "inputSchema": _s({
         "topic_id": {"type": "string"},
         "correct": {"type": "boolean"},
         "aided": {"type": "boolean"},
         "question_id": {"type": "string"},
         "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
         "think_aloud": {"type": "string", "description": "the learner's own reasoning in their words"},
         "source": {"type": "string", "default": "chat"},
         "difficulty": {"type": "integer", "enum": [1, 2, 3]},
         "category": {"type": "string", "description": "mistake category, used when correct=false"},
         "trap": {"type": "string", "description": "trap tag, used when correct=false"},
     }, ["topic_id", "correct", "aided"])},
    {"name": "log_mistake",
     "description": "Log a mistake into the misconception ledger with category + trap.",
     "inputSchema": _s({
         "topic_id": {"type": "string"}, "category": {"type": "string"},
         "description": {"type": "string"}, "question_id": {"type": "string"},
         "trap": {"type": "string"}, "source": {"type": "string"},
     }, ["topic_id", "category", "description"])},
    {"name": "start_exam",
     "description": "Start an exam (kind: topic|single|mixed|review|mistakes|full). Returns questions WITHOUT answers.",
     "inputSchema": _s({"kind": {"type": "string", "enum": ["topic", "single", "mixed", "review", "mistakes", "full"]},
                        "subject": {"type": "string"}, "n": {"type": "integer"}}, ["kind"])},
    {"name": "get_exam",
     "description": "Current state of an exam (questions, answers, flags).",
     "inputSchema": _s({"exam_id": {"type": "string"}}, ["exam_id"])},
    {"name": "submit_exam_answer",
     "description": "Answer one exam question; optional flag: skeptical|time_consuming|trap.",
     "inputSchema": _s({"exam_id": {"type": "string"}, "index": {"type": "integer"},
                        "choice": {"type": ["integer", "null"], "enum": [0, 1, 2, 3, None]},
                        "flag": {"type": "string", "enum": ["skeptical", "time_consuming", "trap"]}},
                      ["exam_id", "index"])},
    {"name": "finish_exam",
     "description": "Grade the exam (official 3C−W/3N formula), update mastery/SRS/flow, enqueue mistakes, return per-subject results + estimated تراز + full review.",
     "inputSchema": _s({"exam_id": {"type": "string"}}, ["exam_id"])},
    {"name": "get_stats",
     "description": "Analytics: per-subject mastery, fringes, flow band, mistake distribution, exam history.",
     "inputSchema": _s({})},
    {"name": "ingest_text",
     "description": "Save raw pasted text (e.g. questions copied from a question-bank site) under knowledge/.../raw/ for later compilation. Never paste passwords or login sessions here.",
     "inputSchema": _s({"source": {"type": "string"}, "text": {"type": "string"}}, ["source", "text"])},
    {"name": "add_content",
     "description": "Store a compiled content chunk (markdown) linked to a subject/topic with source_ref.",
     "inputSchema": _s({"subject": {"type": "string"}, "title": {"type": "string"},
                        "body_md": {"type": "string"}, "topic_id": {"type": "string"},
                        "source_ref": {"type": "string"}}, ["subject", "title", "body_md"])},
    {"name": "add_question",
     "description": "Add one 4-choice question to the bank (schema validated, FTS-indexed).",
     "inputSchema": _s({"question": {"type": "object"}}, ["question"])},
    {"name": "add_questions",
     "description": "Batch-add questions (e.g. compiled from a pasted exam).",
     "inputSchema": _s({"questions": {"type": "array", "items": {"type": "object"}}}, ["questions"])},
    {"name": "add_reflection",
     "description": "Append a pedagogical self-reflection to the learner profile (D_r).",
     "inputSchema": _s({"text": {"type": "string"}}, ["text"])},
    {"name": "export_state",
     "description": "Dump all state files as JSON (backup / commit snapshot).",
     "inputSchema": _s({})},
    {"name": "render_dashboard",
     "description": "Render the static RTL HTML dashboard (state/dashboard.html) from live state and return its path.",
     "inputSchema": _s({"path": {"type": "string", "description": "optional output path"}})},
    {"name": "prepare_sync",
     "description": "Build ready-to-push payloads for the connected apps (linear|supabase|calendar|vercel) into state/sync/ and return the manifest. The agent pushes them via the app connectors, then logs remote ids with record_remote.",
     "inputSchema": _s({"targets": {"type": "array",
                                   "items": {"type": "string", "enum": ["linear", "supabase", "calendar", "vercel"]}}})},
    {"name": "record_remote",
     "description": "Record pushed remote ids (linear project/issue ids, supabase project_ref, calendar_id, vercel url) into state/sync/remote.jsonl.",
     "inputSchema": _s({"target": {"type": "string", "enum": ["linear", "supabase", "calendar", "vercel"]},
                        "data": {"type": "object"}}, ["target", "data"])},
]


class MCPServer:
    def __init__(self, service: TutorService):
        self.service = service

    # ── dispatch ────────────────────────────────────────────────
    def call_tool(self, name: str, args: dict) -> dict:
        s = self.service
        if name == "get_learner_brief":
            return s.get_learner_brief()
        if name == "get_plan_today":
            return s.get_plan_today(args.get("hours"))
        if name == "get_weekly_plan":
            return s.get_weekly_plan()
        if name == "get_due_reviews":
            return s.get_due_reviews()
        if name == "get_next_topic":
            return s.get_next_topic()
        if name == "get_topic":
            return s.get_topic(args["topic_id"])
        if name == "search_knowledge":
            return s.search_knowledge(args["query"], args.get("subject"), args.get("limit", 10))
        if name == "list_questions":
            return s.list_questions(args.get("topic_id"), args.get("subject"),
                                    args.get("difficulty"), args.get("limit", 50))
        if name == "get_question":
            return s.get_question(args["question_id"])
        if name == "record_answer":
            return s.record_answer(**{k: v for k, v in args.items()})
        if name == "log_mistake":
            return s.log_mistake(**args)
        if name == "start_exam":
            return s.start_exam(args["kind"], args.get("subject"), args.get("n"))
        if name == "get_exam":
            return s.get_exam(args["exam_id"])
        if name == "submit_exam_answer":
            return s.submit_exam_answer(args["exam_id"], args["index"], args.get("choice"), args.get("flag"))
        if name == "finish_exam":
            return s.finish_exam(args["exam_id"])
        if name == "get_stats":
            return s.get_stats()
        if name == "ingest_text":
            return s.ingest_text(args["source"], args["text"])
        if name == "add_content":
            return s.add_content(**args)
        if name == "add_question":
            return s.add_question(args["question"])
        if name == "add_questions":
            return s.add_questions(args["questions"])
        if name == "add_reflection":
            s.add_reflection(args["text"])
            return {"ok": True}
        if name == "export_state":
            return s.export_state()
        if name == "render_dashboard":
            return s.render_dashboard(args.get("path"))
        if name == "prepare_sync":
            return s.prepare_sync(args.get("targets"))
        if name == "record_remote":
            return s.record_remote(args["target"], args.get("data") or {})
        raise ValueError(f"unknown tool: {name}")

    # ── JSON-RPC handling ───────────────────────────────────────
    def handle(self, msg: dict) -> dict | None:
        method = msg.get("method")
        mid = msg.get("id")
        params = msg.get("params") or {}
        if method == "initialize":
            pv = params.get("protocolVersion", SUPPORTED_PROTOCOLS[0])
            if pv not in SUPPORTED_PROTOCOLS:
                pv = SUPPORTED_PROTOCOLS[0]
            return self._result(mid, {
                "protocolVersion": pv,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "konkur-tutor", "version": __version__},
            })
        if method == "ping":
            return self._result(mid, {})
        if method == "tools/list":
            return self._result(mid, {"tools": TOOLS})
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            try:
                out = self.call_tool(name, args)
                return self._result(mid, {
                    "content": [{"type": "text",
                                 "text": json.dumps(out, ensure_ascii=False, indent=2)}],
                    "isError": False,
                })
            except Exception as e:  # noqa: BLE001
                return self._result(mid, {
                    "content": [{"type": "text", "text": f"error: {e}"}],
                    "isError": True,
                })
        if method and method.startswith("notifications/"):
            return None
        if mid is not None:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32601, "message": f"method not found: {method}"}}
        return None

    @staticmethod
    def _result(mid, result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(root: str) -> None:
    service = TutorService(root)
    server = MCPServer(service)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = server.handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main() -> None:
    ap = argparse.ArgumentParser(description="konkur-tutor MCP server (stdio)")
    ap.add_argument("--root", default=".", help="path to the konkur-tutor directory")
    args = ap.parse_args()
    serve(args.root)


if __name__ == "__main__":
    main()
