"""Question bank: konkur-style 4-choice items, stored as JSONL + a SQLite FTS5
index for search (plain files stay the source of truth; the index is derived)."""
from __future__ import annotations

import random
import re
import sqlite3

REQUIRED = ["id", "stem", "options", "correct_index", "explanation", "topic_id", "subject", "difficulty"]


def validate_question(q: dict) -> list[str]:
    errs = []
    for k in REQUIRED:
        if k not in q:
            errs.append(f"missing field: {k}")
    opts = q.get("options")
    if not isinstance(opts, list) or len(opts) != 4:
        errs.append("options must be a list of exactly 4 strings")
    ci = q.get("correct_index")
    if not isinstance(ci, int) or not (0 <= ci < 4):
        errs.append("correct_index must be an int in 0..3")
    if q.get("difficulty") not in (1, 2, 3):
        errs.append("difficulty must be 1 (easy), 2 (medium) or 3 (hard)")
    return errs


def _fts_query(text: str) -> str:
    terms = re.findall(r"\w+", text, flags=re.UNICODE)
    return " OR ".join(f'"{t}"' for t in terms[:8]) or '""'


class QuestionBank:
    def __init__(self, store):
        self.store = store
        self.db_path = store.state / "bank.db"
        self._conn: sqlite3.Connection | None = None

    # ── connection / schema ─────────────────────────────────────
    def _db(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS meta("
                " qid TEXT PRIMARY KEY, subject TEXT, topic_id TEXT, difficulty INT)"
            )
            self._conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS qfts USING fts5(body, qid)"
            )
            self._conn.commit()
        return self._conn

    # ── CRUD ────────────────────────────────────────────────────
    def all(self) -> list[dict]:
        return self.store.read_jsonl("questions.jsonl")

    def get(self, qid: str) -> dict | None:
        for q in self.all():
            if q["id"] == qid:
                return q
        return None

    def by_topic(self, topic_id: str) -> list[dict]:
        return [q for q in self.all() if q.get("topic_id") == topic_id]

    def add(self, q: dict) -> dict:
        errs = validate_question(q)
        if errs:
            raise ValueError("invalid question: " + "; ".join(errs))
        self.store.append_jsonl("questions.jsonl", q)
        db = self._db()
        body = q["stem"] + "\n" + "\n".join(q["options"]) + "\n" + q.get("explanation", "")
        db.execute("INSERT OR REPLACE INTO meta VALUES (?,?,?,?)",
                   (q["id"], q["subject"], q["topic_id"], q["difficulty"]))
        db.execute("DELETE FROM qfts WHERE qid = ?", (q["id"],))
        db.execute("INSERT INTO qfts(body, qid) VALUES (?,?)", (body, q["id"]))
        db.commit()
        return q

    def add_many(self, questions: list[dict]) -> list[dict]:
        return [self.add(q) for q in questions]

    def rebuild_index(self) -> int:
        db = self._db()
        db.execute("DELETE FROM meta")
        db.execute("DELETE FROM qfts")
        n = 0
        for q in self.all():
            body = q["stem"] + "\n" + "\n".join(q["options"]) + "\n" + q.get("explanation", "")
            db.execute("INSERT INTO meta VALUES (?,?,?,?)",
                       (q["id"], q["subject"], q["topic_id"], q["difficulty"]))
            db.execute("INSERT INTO qfts(body, qid) VALUES (?,?)", (body, q["id"]))
            n += 1
        db.commit()
        return n

    # ── search ──────────────────────────────────────────────────
    def search(self, query: str, subject: str | None = None, limit: int = 10) -> list[dict]:
        try:
            db = self._db()
            rows = db.execute(
                "SELECT qfts.qid FROM qfts JOIN meta ON meta.qid = qfts.qid "
                "WHERE qfts MATCH ? " + ("AND meta.subject = ? " if subject else "")
                + "ORDER BY rank LIMIT ?",
                ((_fts_query(query),) + ((subject,) if subject else ()) + (limit,)),
            ).fetchall()
            ids = [r[0] for r in rows]
        except sqlite3.Error:
            q_low = query.lower()
            ids = [q["id"] for q in self.all()
                   if q_low in (q["stem"] + q.get("explanation", "")).lower()]
            if subject:
                ids = [i for i in ids if self.get(i)["subject"] == subject]
            ids = ids[:limit]
        out = []
        for qid in ids:
            q = self.get(qid)
            if q:
                out.append(q)
        return out

    # ── sampling for practice / exams ──────────────────────────
    def sample(self, topic_id: str | None = None, subject: str | None = None,
               n: int = 5, mix: dict | None = None, exclude: set | None = None,
               rng: random.Random | None = None) -> list[dict]:
        rng = rng or random.Random()
        mix = mix or {1: 0.3, 2: 0.5, 3: 0.2}
        pool = self.all()
        if topic_id:
            pool = [q for q in pool if q.get("topic_id") == topic_id]
        if subject:
            pool = [q for q in pool if q.get("subject") == subject]
        exclude = exclude or set()
        pool = [q for q in pool if q["id"] not in exclude]
        buckets: dict[int, list[dict]] = {1: [], 2: [], 3: []}
        for q in pool:
            buckets[q["difficulty"]].append(q)
        for b in buckets.values():
            rng.shuffle(b)
        picked: list[dict] = []
        total_w = sum(mix.values()) or 1
        for d, w in mix.items():
            want = round(n * w / total_w)
            picked += buckets[d][:want]
        picked += buckets[2][: max(0, n - len(picked))]  # top up from medium
        rng.shuffle(picked)
        return picked[:n]
