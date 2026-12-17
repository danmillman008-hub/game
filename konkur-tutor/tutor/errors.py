"""Error taxonomy + misconception ledger.

Categories merge DeepTutor's learning ErrorType (structural / deviation /
application / metacognitive) with konkur-specific trap tags that map each wrong
option to the misconception that produced it (the "trap graph" idea)."""
from __future__ import annotations

CATEGORIES = {
    "structural": "دانش‌پایه / ساختاری",
    "deviation": "کج‌فهمی مفهومی",
    "application": "خطای کاربردی",
    "metacognitive": "فراشناختی",
    "calculation": "محاسباتی",
    "reading": "دقت در خواندن سؤال",
    "time": "مدیریت زمان",
}

TRAPS = {
    "sign": "علامت مثبت/منفی",
    "unit": "واحد",
    "scope": "حوزه/بازه",
    "overgeneralization": "تعمیم نابجا",
    "partial_info": "اطلاعات ناقص",
    "calculation": "محاسبه",
    "reading": "خواندن سؤال",
    "time": "فشار زمان",
    "other": "سایر",
}


def valid_category(c: str) -> bool:
    return c in CATEGORIES


def valid_trap(t: str) -> bool:
    return t in TRAPS


# exam answer flags (skeptical/time_consuming/trap) → mistake trap tags
FLAG_TO_TRAP = {"trap": "other", "time_consuming": "time", "skeptical": None}


def flag_to_trap(flag: str | None) -> str:
    return FLAG_TO_TRAP.get(flag or "", "other") or "other"


def mistake_stats(records: list[dict]) -> dict:
    by_cat: dict[str, int] = {}
    by_trap: dict[str, int] = {}
    by_topic: dict[str, int] = {}
    for m in records:
        by_cat[m.get("category", "other")] = by_cat.get(m.get("category", "other"), 0) + 1
        if m.get("trap"):
            by_trap[m["trap"]] = by_trap.get(m["trap"], 0) + 1
        by_topic[m.get("topic_id", "?")] = by_topic.get(m.get("topic_id", "?"), 0) + 1
    top_topics = sorted(by_topic.items(), key=lambda kv: -kv[1])[:8]
    return {
        "total": len(records),
        "by_category": by_cat,
        "by_trap": by_trap,
        "top_topics": [{"topic_id": t, "count": c} for t, c in top_topics],
    }
