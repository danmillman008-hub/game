"""Google Calendar payload builders: a dedicated «کنکور ۱۴۰۶» calendar plus
today's study blocks as events, straight from get_plan_today().

Pure builders — the pusher resolves calendar_id via list_calendar_list /
create_calendar and sends each event through create_event.
"""
from __future__ import annotations

import datetime

DEFAULT_TZ = "Asia/Tehran"
CALENDAR_NAME = "کنکور ۱۴۰۶ — konkur-tutor"

BLOCK_META = {
    "review":   {"title": "مرور (SRS)", "color_id": "5"},
    "teach":    {"title": "تدریس مبحث", "color_id": "9"},
    "practice": {"title": "تمرین", "color_id": "10"},
    "practice_combined": {"title": "تمرین ترکیبی آخر هفته", "color_id": "10"},
    "exam":     {"title": "آزمون جامع", "color_id": "11"},
}


def build_calendar_meta(time_zone: str = DEFAULT_TZ) -> dict:
    return {"summary": CALENDAR_NAME,
            "description": "بلوک‌های مطالعهٔ تولیدشده توسط konkur-tutor (دستور sync). هر رویداد = یک بلوک از برنامهٔ امروز.",
            "time_zone": time_zone}


def build_study_events(plan: dict, time_zone: str = DEFAULT_TZ, start_hour: int = 8) -> list[dict]:
    """Lay today's plan blocks back-to-back starting at start_hour local time."""
    events: list[dict] = []
    d = datetime.date.fromisoformat(plan["date"])
    cursor = datetime.datetime.combine(d, datetime.time(start_hour, 0))
    for b in plan.get("blocks", []):
        btype = b.get("type", "study")
        minutes = b.get("minutes") or (180 if btype == "exam" else 60)
        meta = BLOCK_META.get(btype, {"title": btype, "color_id": "8"})
        title = meta["title"]
        if btype == "teach" and b.get("topic"):
            title = f"{meta['title']}: {b['topic']}"
        if btype == "exam":
            title = f"آزمون جامع — {plan.get('phase', '')}"
        if btype == "practice_combined" and b.get("subject_names"):
            title = f"{meta['title']}: {' و '.join(b['subject_names'])}"
        desc = [f"فاز: {plan.get('phase', '')}", f"چرا: {b.get('why', '')}", f"اقدام: {b.get('action', '')}"]
        if b.get("topic_ids"):
            desc.append("مباحث مرور: " + ", ".join(b["topic_ids"]))
        if b.get("topic_id"):
            desc.append(f"مبحث: {b['topic_id']} ({b.get('n_questions', '?')} سؤال)")
        start = cursor
        end = start + datetime.timedelta(minutes=minutes)
        cursor = end
        events.append({
            "summary": f"[{plan.get('phase', '')}] {title} ({minutes} دقیقه)",
            "description": "\n".join(desc),
            "start": {"date_time": start.isoformat(), "time_zone": time_zone},
            "end": {"date_time": end.isoformat(), "time_zone": time_zone},
            "color_id": meta["color_id"],
            "extended_properties": {"private": [
                {"key": "konkur_tutor_block", "value": btype, "visibility": "private"}]},
        })
    return events
