"""Mastery model: BKT (Bayesian Knowledge Tracing) + aided/unaided guard.

Ported from Gramophone/newlearning (gramophone_m2/adapt.py) with the EVAL bug Q4
fixed: p_init=0.2 and p_learn=0.25 (instead of 0.0/0.1) so mastery is reachable
in a realistic number of attempts, and "mastered" additionally requires
`min_unaided_correct` *unaided* successes (my-first DECISIONS #5: an answer given
with a hint must not count as independent mastery — DeepTutor's source-assistance
guard does the same).
"""
from __future__ import annotations

from .models import today_str

DEFAULT_BKT = {"p_init": 0.2, "p_learn": 0.25, "p_slip": 0.10, "p_guess": 0.20}


def bkt_update(p: float, correct: bool, params: dict | None = None) -> float:
    """One HMM step: learning transition, then evidence update."""
    q = params or DEFAULT_BKT
    p_learn, p_slip, p_guess = q["p_learn"], q["p_slip"], q["p_guess"]
    p_known = p + (1.0 - p) * p_learn
    if correct:
        num = p_known * (1.0 - p_slip)
        den = num + (1.0 - p_known) * p_guess
    else:
        num = p_known * p_slip
        den = num + (1.0 - p_known) * (1.0 - p_guess)
    return num / den if den > 0 else p_known


def ewma_mastery(correctness: list[bool], alpha: float = 0.3) -> float:
    """Recency-weighted display mastery from a raw correctness list."""
    m = 0.0
    for c in correctness:
        m = (1 - alpha) * m + alpha * (1.0 if c else 0.0)
    return m


class MasteryModel:
    def __init__(self, cfg: dict):
        m = cfg.get("mastery", {})
        self.params = {k: m.get(k, DEFAULT_BKT[k]) for k in DEFAULT_BKT}
        self.aided_factor = m.get("aided_learn_factor", 0.5)
        self.threshold = m.get("mastered_threshold", 0.80)
        self.min_unaided = m.get("min_unaided_correct", 3)
        self.fringe_threshold = m.get("fringe_mastered_threshold", 0.82)
        self.p_init = self.params["p_init"]

    def empty(self) -> dict:
        return {"p": self.p_init, "unaided_correct": 0, "aided_correct": 0,
                "attempts": 0, "last": None}

    def record(self, state: dict, topic_id: str, correct: bool, aided: bool) -> dict:
        """Mutates and returns the topic's mastery record."""
        m = state.setdefault(topic_id, self.empty())
        m["attempts"] = m.get("attempts", 0) + 1
        if correct:
            if aided:
                m["aided_correct"] = m.get("aided_correct", 0) + 1
                discounted = dict(self.params)
                discounted["p_learn"] = self.params["p_learn"] * self.aided_factor
                m["p"] = bkt_update(m["p"], True, discounted)
            else:
                m["unaided_correct"] = m.get("unaided_correct", 0) + 1
                m["p"] = bkt_update(m["p"], True, self.params)
        else:
            m["p"] = bkt_update(m["p"], False, self.params)
        m["last"] = today_str()
        return m

    def is_mastered(self, m: dict | None, threshold: float | None = None) -> bool:
        if not m:
            return False
        thr = threshold if threshold is not None else self.threshold
        return m.get("p", 0) >= thr and m.get("unaided_correct", 0) >= self.min_unaided

    def is_fringe_mastered(self, m: dict | None) -> bool:
        return bool(m) and m.get("p", 0) >= self.fringe_threshold

    def display(self, m: dict | None) -> int:
        """0–100 mastery for reports."""
        return round(100 * (m or {}).get("p", self.p_init))
