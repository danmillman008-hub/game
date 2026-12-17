"""Planner: phases, today's plan, weekly allocation, next-topic recommendation
with an explicit "why" (tutor-mcp's explainable-recommendation principle)."""
from __future__ import annotations

from .scheduler import due_topics


def phase_for(cfg: dict, today: str) -> dict:
    for ph in cfg.get("phases", []):
        if today <= ph["until"]:
            return ph
    return cfg["phases"][-1] if cfg.get("phases") else {
        "name": "فاز پیش‌فرض", "until": "9999-12-31",
        "review_share": 0.3, "teach_share": 0.3, "practice_share": 0.4}


def next_topic(graph, mastery_state, model, flow_direction: str = "steady") -> dict | None:
    fringe = graph.outer_fringe(mastery_state, model)
    if not fringe:
        learning = graph.learning_zone(mastery_state, model)
        if learning:
            t = max(learning, key=lambda t: graph.exam_share(t))
            return {"topic_id": t, "why": "در حال یادگیری؛ ادامه می‌دهیم",
                    "node": graph.nodes[t]}
        return None
    def key(t):
        m = mastery_state.get(t, {})
        share = graph.exam_share(t)
        p = m.get("p", model.p_init)
        # flow: if doing too well, prefer higher-share (harder) topics; if struggling, lower p first
        return (-share * (1.15 if flow_direction == "harder" else 1.0), p, t)
    t = sorted(fringe, key=key)[0]
    m = mastery_state.get(t, {})
    why = (f"سهم در کنکور ≈ {graph.exam_share(t)*100:.1f}%، "
           f"تسلط فعلی {model.display(m)}%، تمام پیش‌نیازها پاس شده (لبهٔ بیرونی گراف)")
    return {"topic_id": t, "why": why, "node": graph.nodes[t],
            "mastery": model.display(m), "exam_share": round(graph.exam_share(t), 4)}


def plan_today(cfg, graph, mastery_state, model, srs_state, flow, bank, today: str,
             hours: float | None = None) -> dict:
    hours = hours if hours is not None else cfg["profile"].get("hours_per_day", 8)
    ph = phase_for(cfg, today)
    total_min = int(hours * 60)
    due = due_topics(srs_state, today)
    nt = next_topic(graph, mastery_state, model, flow.direction())
    blocks = []
    # review block
    rev_min = int(total_min * ph["review_share"])
    rev_topics = due[: max(1, rev_min // 20)]
    blocks.append({
        "type": "review", "minutes": rev_min, "topic_ids": rev_topics,
        "why": f"{len(rev_topics)} مبحث سررسید مرور (SRS) — {len(due)} مورد کل",
        "action": "get_due_reviews + record_answer برای هر سؤال",
    })
    # teach block
    teach_min = int(total_min * ph["teach_share"])
    if nt:
        blocks.append({
            "type": "teach", "minutes": teach_min, "topic_id": nt["topic_id"],
            "topic": nt["node"]["title"], "subject": nt["node"]["subject_name"],
            "why": nt["why"],
            "action": "get_topic → تدریس با پرامپت teach-fa → record_answer",
        })
    # practice block
    prac_min = total_min - rev_min - teach_min
    mix = flow.difficulty_mix()
    target = nt["topic_id"] if nt else (due[0] if due else None)
    n_q = max(3, prac_min // 3)
    # چتر نجات weekly cadence: on the combined day (Saturday) the practice block
    # becomes a combined exam-style session over the two rotation subjects.
    import datetime
    prog = cfg.get("program", {})
    wk = prog.get("weekly", {})
    d = datetime.date.fromisoformat(today)
    prac_block = {
        "type": "practice", "minutes": prac_min, "topic_id": target, "n_questions": n_q,
        "difficulty_mix": mix,
        "why": f"band جریان: نرخ موفقیت {flow.rate():.0%} → {'سخت‌تر' if flow.direction()=='harder' else 'آسان‌تر' if flow.direction()=='easier' else 'ثابت'}",
        "action": "list_questions + record_answer",
    }
    if wk.get("combined_weekday") is not None and d.weekday() == wk["combined_weekday"] and not ph.get("mock_exam_weekly"):
        subs = wk.get("combined_subjects", ["zist", "riazi"])
        names = [cfg["subjects"][s]["name"] for s in subs if s in cfg.get("subjects", {})]
        comb_hours = wk.get("combined_hours", 8)
        comb_tests_raw = wk.get("combined_tests", 70)
        comb_tests = int(comb_tests_raw * min(hours, comb_hours) / comb_hours)
        day_names = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
        prog_name = prog.get("name", "برنامهٔ هفتگی")
        subs_fa = " و ".join(names)
        prac_block.update({
            "type": "practice_combined",
            "subjects": subs, "subject_names": names,
            "n_questions": max(comb_tests, n_q),
            "why": (f"چتر نجات — {prog_name}: روز {day_names[d.weekday()]} "
                    f"تمرین ترکیبی {subs_fa} ({comb_hours} ساعت / حدود {comb_tests_raw} تست)"),
        })
    blocks.append(prac_block)
    # mock exam in phase 3 on the configured weekly exam day (چتر نجات: jome = Friday)
    exam_wd = ph.get("exam_weekday", wk.get("exam_weekday", 5))
    if ph.get("mock_exam_weekly") and d.weekday() == exam_wd:
        blocks.append({"type": "exam", "kind": "full", "minutes": None,
                       "why": "فاز شبیه‌سازی کنکور + چتر نجات: آزمون جامع هفتگی (جمعه)",
                       "action": "start_exam(kind='full')"})
    return {
        "date": today, "phase": ph["name"], "hours": hours,
        "program": prog.get("name"),
        "blocks": blocks, "due_count": len(due),
        "fringe_size": len(graph.outer_fringe(mastery_state, model)),
    }


def weekly_plan(cfg, graph, mastery_state, model, hours_per_day: float) -> dict:
    """Allocate weekly minutes per subject ∝ weight × (1 − avg mastery)."""
    total_min = int(hours_per_day * 60 * 7)
    prog = graph.subject_progress(mastery_state, model)
    need = {sid: s["weight"] * (1 - s["avg_mastery"] / 100) + 1e-6
            for sid, s in prog.items()}
    z = sum(need.values())
    return {
        "week_minutes_total": total_min,
        "per_subject": {sid: {"name": prog[sid]["name"],
                              "minutes": int(total_min * need[sid] / z),
                              "avg_mastery": prog[sid]["avg_mastery"],
                              "why": f"وزن {prog[sid]['weight']:.0%} × کمبود تسلط"}
                        for sid in prog},
    }
