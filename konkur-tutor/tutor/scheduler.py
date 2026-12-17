"""Spaced-repetition scheduler: SM-2 (Anki classic) with day-based intervals,
quality mapped from (correct, aided). FSRS upgrade path is noted in docs —
the state shape ({ease, interval, reps, due}) is FSRS-compatible in spirit.

Gramophone used a DSR stability model; SM-2 is the battle-tested equivalent
and keeps the same "due list" interface the planner needs.
"""
from __future__ import annotations

import datetime

from .models import today_str


def quality_of(correct: bool, aided: bool) -> int:
    """SM-2 quality 0–5. Aided answers are discounted, never rewarded as full."""
    if correct and not aided:
        return 5
    if correct and aided:
        return 3
    if not correct and not aided:
        return 1
    return 0  # wrong even with help


def empty_card() -> dict:
    return {"ease": 2.5, "interval": 0, "reps": 0, "due": today_str(), "last_q": None}


def sm2_update(card: dict, q: int, today: str | None = None) -> dict:
    today = today or today_str()
    ease = float(card.get("ease", 2.5))
    interval = int(card.get("interval", 0))
    reps = int(card.get("reps", 0))
    if q < 3:
        reps = 0
        interval = 1
    else:
        reps += 1
        if reps == 1:
            interval = 1
        elif reps == 2:
            interval = 6
        else:
            interval = max(1, round(interval * ease))
    ease = ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    ease = max(1.3, ease)
    d = datetime.date.fromisoformat(today) + datetime.timedelta(days=interval)
    card.update({"ease": round(ease, 3), "interval": interval, "reps": reps,
                 "due": d.isoformat(), "last_q": q})
    return card


def due_topics(srs_state: dict, today: str | None = None) -> list[str]:
    """Topic ids whose review is due, oldest due date first."""
    today = today or today_str()
    due = [t for t, c in srs_state.items() if c.get("due", "9999") <= today]
    due.sort(key=lambda t: (srs_state[t]["due"], t))
    return due


def record_review(srs_state: dict, topic_id: str, correct: bool, aided: bool,
                  today: str | None = None) -> dict:
    card = srs_state.setdefault(topic_id, empty_card())
    return sm2_update(card, quality_of(correct, aided), today)
