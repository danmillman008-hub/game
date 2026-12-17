"""Linear payload builders — project «کنکور ۱۴۰۶» from tutor state.

Pure functions: tutor state → create_project / create_project_milestone /
create_issue / create_project_update inputs. team_id / project_id are NOT known
here; the pusher fills them from get_teams / get_projects results (never
invented ids) and logs them with record_remote("linear", {...}).
"""
from __future__ import annotations

import json

from ..models import today_str

PROJECT_NAME = "کنکور ۱۴۰۶"


def build_project(cfg: dict) -> dict:
    prof = cfg["profile"]
    subs = cfg.get("subjects", {})
    rows = "\n".join(
        f"| {s.get('name', sid)} | {s.get('weight', 0):.0%} | {s.get('questions_in_exam', 0)} |"
        for sid, s in subs.items())
    phases = "\n".join(
        f"- **{ph['name']}** تا {ph.get('until', '')} — مرور {ph.get('review_share', 0):.0%} / "
        f"تدریس {ph.get('teach_share', 0):.0%} / تمرین {ph.get('practice_share', 0):.0%}"
        + (" — هفته‌ای یک آزمون جامع" if ph.get("mock_exam_weekly") else "")
        for ph in cfg.get("phases", []))
    content = (
        f"# {PROJECT_NAME}\n\n"
        f"**هدف:** {prof.get('goal', '')}\n"
        f"**رشته:** {prof.get('field_name', '')} | **آزمون:** {prof.get('target_exam', '')} — تاریخ {prof.get('exam_date', '')}\n"
        f"**شروع:** {prof.get('started', '')} | {prof.get('hours_per_day', 8)} ساعت در روز\n\n"
        f"## وزن درس‌ها در کنکور\n| درس | وزن | تعداد سؤال |\n|---|---|---|\n{rows}\n\n"
        f"## فازهای مطالعه\n{phases}\n\n"
        "_تولیدشده توسط konkur-tutor — به‌روزرسانی با دستور sync و push از طریق کانکتور linear._\n"
    )
    description = (f"{prof.get('field_name', '')} → {prof.get('goal', '')} | "
                   f"{prof.get('target_exam', '')} ({prof.get('exam_date', '')})")
    return {"name": PROJECT_NAME, "description": description[:255], "content": content,
            "priority": 1, "start_date": prof.get("started"),
            "target_date": prof.get("exam_date")}


def build_milestones(cfg: dict) -> list[dict]:
    out = []
    for ph in cfg.get("phases", []):
        desc = (f"سهم‌ها: مرور {ph.get('review_share', 0):.0%}، تدریس {ph.get('teach_share', 0):.0%}، "
                f"تمرین {ph.get('practice_share', 0):.0%}"
                + (" — هفته‌ای یک آزمون جامع" if ph.get("mock_exam_weekly") else ""))
        out.append({"name": ph["name"], "target_date": ph.get("until"), "description": desc})
    return out


def build_issues(svc) -> list[dict]:
    """One issue per phase + next-topic + due-review + top-mistakes issues."""
    cfg = svc.cfg
    phases = cfg.get("phases", [])
    issues: list[dict] = []
    for i, ph in enumerate(phases):
        issues.append({
            "title": f"[{i + 1}/{len(phases)}] {ph['name']}",
            "description": (f"تا {ph.get('until', '')}\nسهم‌ها: مرور {ph.get('review_share', 0):.0%} / "
                            f"تدریس {ph.get('teach_share', 0):.0%} / تمرین {ph.get('practice_share', 0):.0%}"),
            "priority": 2,
            "estimate": max(1, round((ph.get("practice_share", 0.3)) * 10)),
            "due_date": ph.get("until"),
            "milestone_name": ph["name"],
            "label_hint": "phase",
        })
    nt = svc.get_next_topic()
    if nt:
        n = nt.get("node", {})
        issues.append({
            "title": f"مبحث بعدی: {n.get('title', nt.get('topic_id', ''))}",
            "description": (f"**چرا:** {nt.get('why', '')}\nدرس: {n.get('subject_name', '')}\n"
                            f"سهم در کنکور: {nt.get('exam_share', '')} | تسلط فعلی: {nt.get('mastery', '—')}\n"
                            "اقدام: get_topic → تدریس با پرامپت teach-fa → record_answer"),
            "priority": 2, "label_hint": "next-topic",
        })
    due = svc.get_due_reviews()[:10]
    if due:
        lines = "\n".join(
            f"- `{d['topic_id']}` — {d['title']} ({d['subject']}) سررسید {d['due']} | تسلط {d['mastery_pct']}%"
            for d in due)
        issues.append({"title": f"مرورهای سررسید SRS — {len(due)} مبحث",
                       "description": lines, "priority": 1, "label_hint": "review"})
    ms = svc.get_stats().get("mistakes", {})
    if ms.get("total"):
        issues.append({"title": f"خطاهای پرتکرار — {ms['total']} خطا",
                       "description": "```json\n" + json.dumps(ms, ensure_ascii=False, indent=2)[:1500] + "\n```",
                       "priority": 2, "label_hint": "mistakes"})
    return issues


def health_from_stats(stats: dict) -> str:
    flow = stats.get("flow", {})
    acc = stats.get("recent_accuracy")
    if acc is not None and acc < 0.5:
        return "atRisk"
    if flow.get("in_band", True):
        return "onTrack"
    return "atRisk"


def build_project_update(svc) -> dict:
    stats = svc.get_stats()
    subs = stats.get("subjects", {})
    rows = "\n".join(
        f"| {s.get('name', sid)} | {s.get('avg_mastery', 0):.0f}% | {s.get('weight', 0):.0%} | "
        f"{s.get('mastered', 0)}/{s.get('total', 0)} تسلط |"
        for sid, s in subs.items())
    flow = stats.get("flow", {})
    ms = stats.get("mistakes", {})
    band = flow.get("band", [0, 1])
    top = ", ".join(f"{t['topic_id']}×{t['count']}" for t in ms.get("top_topics", [])[:5])
    body = (
        f"## به‌روزرسانی {today_str()}\n\n"
        f"- **فاز:** {svc.get_plan_today()['phase']}\n"
        f"- **جریان (flow):** نرخ {flow.get('rate')} → {flow.get('direction')} (باند [{band[0]}, {band[1]}])\n"
        f"- **وضعیت:** {stats.get('mastered_topics')} مبحث تسلط‌یافته | fringe {stats.get('fringe_ready')} | "
        f"مرور سررسید {stats.get('due_reviews')} | بانک سؤال {stats.get('questions_in_bank')}\n"
        f"- **خطاها:** {ms.get('total', 0)} (پرتکرارترین مبحث‌ها: {top})\n"
        f"- **آزمون‌ها:** {len(stats.get('exams_history', []))} ثبت‌شده\n\n"
        f"## پیشرفت درس‌ها\n| درس | میانگین تسلط | وزن | تسلط‌یافته |\n|---|---|---|---|\n{rows}\n"
    )
    return {"body": body, "health": health_from_stats(stats)}
