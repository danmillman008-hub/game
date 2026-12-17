"""Record shapes. Everything is JSON-native dicts so state files stay readable."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_str() -> str:
    return date.today().isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


# ── evidence: one graded interaction (the xAPI-style append-only event) ──
def new_evidence(topic_id, correct, aided, question_id=None, confidence=None,
                 think_aloud=None, source="chat", difficulty=None):
    return {
        "ts": now_iso(), "type": "evidence", "topic_id": topic_id,
        "question_id": question_id, "correct": bool(correct), "aided": bool(aided),
        "confidence": confidence, "think_aloud": think_aloud,
        "source": source, "difficulty": difficulty,
    }


def new_mistake(topic_id, category, description, question_id=None, trap=None, source="chat"):
    return {
        "ts": now_iso(), "type": "mistake", "topic_id": topic_id,
        "category": category, "trap": trap, "description": description,
        "question_id": question_id, "source": source,
    }


def new_question(stem, options, correct_index, explanation, topic_id, subject,
                 difficulty=2, trap_tags=None, source="generated", exam_year=None, qid=None):
    assert len(options) == 4, "konkur questions have exactly 4 options"
    return {
        "id": qid or new_id("q"),
        "stem": stem, "options": list(options), "correct_index": int(correct_index),
        "explanation": explanation, "topic_id": topic_id, "subject": subject,
        "difficulty": int(difficulty),  # 1 easy, 2 medium, 3 hard
        "trap_tags": list(trap_tags or []),
        "source": source, "exam_year": exam_year,
        "created_at": now_iso(),
    }


def new_exam(kind, subject, question_ids, minutes, exam_id=None):
    return {
        "id": exam_id or new_id("exam"), "type": "exam", "kind": kind,
        "subject": subject, "started": now_iso(), "minutes": minutes,
        "question_ids": list(question_ids), "answers": {}, "flags": {},
        "finished": False, "result": None,
    }


def new_session(kind, summary):
    return {"ts": now_iso(), "type": "session", "kind": kind, "summary": summary}
