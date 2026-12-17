"""Supabase (Postgres) mirror payload builders.

schema_sql(): idempotent DDL for the konkur-tutor tables (push once via
create_migration). upsert_statements(svc): DML mirroring current state/ into
those tables (push via execute_query, one statement per call or batched).
Pure string builders — the pusher uses a real project_ref from list_projects.
"""
from __future__ import annotations

import hashlib
import json

from ..models import now_iso

TABLES = ["mastery", "srs", "evidence", "mistakes", "exams", "sessions", "sync_meta"]

SCHEMA_STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS mastery (topic_id text PRIMARY KEY, p real NOT NULL, "
    "unaided_correct int NOT NULL DEFAULT 0, aided_correct int NOT NULL DEFAULT 0, "
    "attempts int NOT NULL DEFAULT 0, last_correct boolean, synced_at timestamptz NOT NULL DEFAULT now())",
    "CREATE TABLE IF NOT EXISTS srs (topic_id text PRIMARY KEY, due date, interval int, reps int, ease real, last_q int)",
    "CREATE TABLE IF NOT EXISTS evidence (id text PRIMARY KEY, ts timestamptz, topic_id text, correct boolean, "
    "aided boolean, question_id text, confidence int, think_aloud text, source text, difficulty int)",
    "CREATE TABLE IF NOT EXISTS mistakes (id text PRIMARY KEY, ts timestamptz, topic_id text, category text, "
    "trap text, description text, question_id text, source text)",
    "CREATE TABLE IF NOT EXISTS exams (exam_id text PRIMARY KEY, kind text, started_at timestamptz, "
    "finished_at timestamptz, pct real, est_trz real, details jsonb)",
    "CREATE TABLE IF NOT EXISTS sessions (id text PRIMARY KEY, ts timestamptz, kind text, summary text)",
    "CREATE TABLE IF NOT EXISTS sync_meta (key text PRIMARY KEY, value jsonb, updated_at timestamptz NOT NULL DEFAULT now())",
]
for _t in TABLES:
    SCHEMA_STATEMENTS.append(f"ALTER TABLE {_t} ENABLE ROW LEVEL SECURITY")
    SCHEMA_STATEMENTS.append(
        f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE tablename = '{_t}' "
        f"AND policyname = 'konkur_tutor_open') THEN CREATE POLICY konkur_tutor_open ON {_t} "
        f"FOR ALL USING (true) WITH CHECK (true); END IF; END $$")


def schema_sql() -> str:
    return ";\n".join(SCHEMA_STATEMENTS) + ";"


def lit(v) -> str:
    """SQL literal with single-quote escaping."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def jlit(v) -> str:
    return lit(json.dumps(v, ensure_ascii=False)) + "::jsonb"


def _row_id(row: dict, prefix: str) -> str:
    h = hashlib.sha1(json.dumps(row, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return f"{prefix}_{h[:16]}"


def upsert_statements(svc) -> list[str]:
    out: list[str] = []
    for t, m in sorted(svc.mastery_state().items()):
        out.append(
            "INSERT INTO mastery (topic_id, p, unaided_correct, aided_correct, attempts, last_correct, synced_at) VALUES ("
            + ", ".join([lit(t), lit(m.get("p")), lit(m.get("unaided_correct", 0)),
                         lit(m.get("aided_correct", 0)), lit(m.get("attempts", 0)),
                         lit(m.get("last")), "now()"])
            + ") ON CONFLICT (topic_id) DO UPDATE SET p = EXCLUDED.p, unaided_correct = EXCLUDED.unaided_correct, "
              "aided_correct = EXCLUDED.aided_correct, attempts = EXCLUDED.attempts, "
              "last_correct = EXCLUDED.last_correct, synced_at = now()")
    for t, c in sorted(svc.srs_state().items()):
        out.append(
            "INSERT INTO srs (topic_id, due, interval, reps, ease, last_q) VALUES ("
            + ", ".join([lit(t), lit(c.get("due")), lit(c.get("interval")), lit(c.get("reps")),
                         lit(c.get("ease")), lit(c.get("last_q"))])
            + ") ON CONFLICT (topic_id) DO UPDATE SET due = EXCLUDED.due, interval = EXCLUDED.interval, "
              "reps = EXCLUDED.reps, ease = EXCLUDED.ease, last_q = EXCLUDED.last_q")
    for e in svc.store.read_jsonl("evidence.jsonl"):
        out.append(
            "INSERT INTO evidence (id, ts, topic_id, correct, aided, question_id, confidence, think_aloud, source, difficulty) VALUES ("
            + ", ".join([lit(_row_id(e, "ev")), lit(e.get("ts")), lit(e.get("topic_id")), lit(e.get("correct")),
                         lit(e.get("aided")), lit(e.get("question_id")), lit(e.get("confidence")),
                         lit(e.get("think_aloud")), lit(e.get("source")), lit(e.get("difficulty"))])
            + ") ON CONFLICT (id) DO NOTHING")
    for m in svc.store.read_jsonl("mistakes.jsonl"):
        out.append(
            "INSERT INTO mistakes (id, ts, topic_id, category, trap, description, question_id, source) VALUES ("
            + ", ".join([lit(_row_id(m, "ms")), lit(m.get("ts")), lit(m.get("topic_id")), lit(m.get("category")),
                         lit(m.get("trap")), lit(m.get("description")), lit(m.get("question_id")), lit(m.get("source"))])
            + ") ON CONFLICT (id) DO NOTHING")
    for x in svc.store.read_jsonl("exams_history.jsonl"):
        xid = x.get("exam_id") or x.get("id") or _row_id(x, "ex")
        out.append(
            "INSERT INTO exams (exam_id, kind, started_at, finished_at, pct, est_trz, details) VALUES ("
            + ", ".join([lit(xid), lit(x.get("kind")), lit(x.get("started_at")),
                         lit(x.get("finished_at") or x.get("ts")), lit(x.get("pct")),
                         lit(x.get("est_trz") if x.get("est_trz") is not None else x.get("overall_est_trz")),
                         jlit(x)])
            + ") ON CONFLICT (exam_id) DO UPDATE SET pct = EXCLUDED.pct, est_trz = EXCLUDED.est_trz, details = EXCLUDED.details")
    for s in svc.store.read_jsonl("sessions.jsonl"):
        out.append(
            "INSERT INTO sessions (id, ts, kind, summary) VALUES ("
            + ", ".join([lit(_row_id(s, "se")), lit(s.get("ts")), lit(s.get("kind")), lit(s.get("summary"))])
            + ") ON CONFLICT (id) DO NOTHING")
    meta = {"last_sync": now_iso(), "counts": {
        "mastery": len(svc.mastery_state()), "srs": len(svc.srs_state()),
        "evidence": len(svc.store.read_jsonl("evidence.jsonl")),
        "mistakes": len(svc.store.read_jsonl("mistakes.jsonl")),
        "exams": len(svc.store.read_jsonl("exams_history.jsonl")),
        "sessions": len(svc.store.read_jsonl("sessions.jsonl")),
        "questions": len(svc.bank.all())}}
    out.append("INSERT INTO sync_meta (key, value, updated_at) VALUES ('last_sync', "
               + jlit(meta) + ", now()) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()")
    return out
