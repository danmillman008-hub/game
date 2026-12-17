"""Static, self-contained HTML dashboard (RTL, Persian) — the lightweight UI
layer with zero web-framework deps. Rendered from live state via get_stats()."""
from __future__ import annotations

import html
from pathlib import Path

from .models import today_str

CSS = """
body{font-family:Vazirmatn,Tahoma,sans-serif;background:#faf9f5;color:#1a1c1a;margin:0;padding:24px;direction:rtl}
h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:24px 0 8px;border-bottom:2px solid #bc000a;padding-bottom:4px}
.muted{color:#6b7280;font-size:12px} .card{background:#fff;border:1px solid #e5e2d9;border-radius:10px;padding:14px;margin:8px 0}
.bar{background:#eee;border-radius:6px;height:14px;overflow:hidden;margin:6px 0}
.fill{height:100%;border-radius:6px}
table{border-collapse:collapse;width:100%;font-size:13px} td,th{border:1px solid #e5e2d9;padding:6px 8px;text-align:right}
th{background:#f0eee6}.next{border-right:4px solid #bc000a}
.topic{font-size:15px;font-weight:600;margin:4px 0}
.chip{display:inline-block;background:#001551;color:#fff;border-radius:12px;padding:2px 10px;font-size:12px;margin:2px}
"""


def _bar(pct: float, color: str = "#2563eb") -> str:
    pct = max(0.0, min(100.0, pct))
    return f'<div class="bar"><div class="fill" style="width:{pct}%;background:{color}"></div></div>'


def render_dashboard(service, out_path) -> str:
    st = service.get_stats()
    plan = service.get_plan_today()
    nt = service.get_next_topic()
    prof = st["profile"]
    flow = st["flow"]
    flow_color = "#16a34a" if flow["in_band"] else ("#dc2626" if flow["direction"] == "easier" else "#d97706")

    subj_cards = []
    for sid, s in st["subjects"].items():
        subj_cards.append(
            f'<div class="card"><h3 style="margin:0">{html.escape(s["name"])} '
            f'<span class="muted">وزن {s["weight"]*100:.0f}% — {s["topics"]} مبحث</span></h3>'
            f'{_bar(s["avg_mastery"])}'
            f'<div class="muted">تسلط میانگین {s["avg_mastery"]}% — mastered {s["mastered"]} — '
            f'آمادهٔ یادگیری {s["fringe_ready"]} — در حال یادگیری {s["learning"]}</div></div>')

    due = service.get_due_reviews()[:20]
    due_rows = "".join(
        f"<tr><td>{html.escape(d['topic_id'])}</td><td>{html.escape(d['title'])}</td>"
        f"<td>{html.escape(d['subject'])}</td><td>{d['due']}</td><td>{d['mastery_pct']}%</td></tr>"
        for d in due) or '<tr><td colspan="5" class="muted">مورد سررسیدی نیست</td></tr>'

    mc = st["mistakes"]
    cat_rows = "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>"
                       for k, v in mc["by_category"].items()) \
        or '<tr><td colspan="2" class="muted">هنوز خطایی ثبت نشده</td></tr>'
    trap_rows = "".join(f"<tr><td>{html.escape(k)}</td><td>{v}</td></tr>"
                        for k, v in mc["by_trap"].items()) or ""

    ex_rows = ""
    for e in st["exams_history"][-8:]:
        ps = "، ".join(f"{html.escape(k)}: {v['pct']}%" for k, v in e["per_subject"].items())
        ex_rows += (f"<tr><td>{e['finished_at']}</td><td>{html.escape(e['kind'])}</td>"
                    f"<td>{ps}</td><td>{e.get('overall_est_trz')}</td></tr>")
    if not ex_rows:
        ex_rows = '<tr><td colspan="4" class="muted">هنوز آزمونی ثبت نشده</td></tr>'

    next_card = ""
    if nt:
        n = nt["node"]
        next_card = (f'<div class="card next"><h3 style="margin:0 0 6px">مبحث بعدیِ پیشنهادی</h3>'
                     f'<div class="topic">{html.escape(n["title"])} '
                     f'<span class="muted">({html.escape(n["subject_name"])})</span></div>'
                     f'<div class="muted">{html.escape(nt["why"])}</div></div>')

    plan_blocks = "".join(
        f'<div class="card"><b>{html.escape(b.get("type",""))}</b> — {b.get("minutes") or ""} دقیقه'
        + (f' — مبحث: {html.escape(str(b.get("topic") or b.get("topic_id") or ""))}' if b.get("topic") or b.get("topic_id") else "")
        + f'<div class="muted">{html.escape(b.get("why",""))}</div></div>'
        for b in plan["blocks"])

    doc = f"""<!DOCTYPE html><html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>konkur-tutor — داشبورد</title><style>{CSS}</style></head><body>
<h1>🎯 konkur-tutor</h1>
<div class="muted">{html.escape(prof.get('field_name',''))} — هدف: {html.escape(prof.get('goal',''))} — تاریخ: {today_str()} — فاز: {html.escape(plan['phase'])}</div>
<div style="margin:10px 0">
 <span class="chip">fringe آماده: {st['fringe_ready']}</span>
 <span class="chip">mastered: {st['mastered_topics']}</span>
 <span class="chip">مرور سررسید: {st['due_reviews']}</span>
 <span class="chip">بانک سؤال: {st['questions_in_bank']}</span>
 <span class="chip">رویدادهای evidence: {st['evidence_events']}</span>
 <span class="chip">نرخ اخیر: {st['recent_accuracy']}</span>
</div>
<div class="card"><b>باند جریان (flow)</b> — نرخ: <b style="color:{flow_color}">{flow['rate']:.0%}</b>
 در بازهٔ {flow['band'][0]:.0%}–{flow['band'][1]:.0%} → {flow['direction']}
<div class="bar"><div class="fill" style="width:{flow['rate']*100}%;background:{flow_color}"></div></div></div>
{next_card}
<h2>📚 دروس</h2>{''.join(subj_cards)}
<h2>🗓️ برنامهٔ امروز ({plan['hours']} ساعت)</h2>{plan_blocks}
<h2>⏰ مرورهای سررسید</h2><table><tr><th>مبحث</th><th>عنوان</th><th>درس</th><th>سررسید</th><th>تسلط</th></tr>{due_rows}</table>
<h2>❌ خطاها ({mc['total']})</h2><table><tr><th>دسته</th><th>تعداد</th></tr>{cat_rows}</table>
{"<table><tr><th>دام</th><th>تعداد</th></tr>" + trap_rows + "</table>" if trap_rows else ""}
<h2>📝 تاریخچهٔ آزمون‌ها</h2><table><tr><th>تاریخ</th><th>نوع</th><th>درصد دروس</th><th>تراز تخمینی</th></tr>{ex_rows}</table>
<div class="muted" style="margin-top:16px">تولیدشده توسط konkur-tutor — داده‌ها از state/*.json — تراز تخمینی است.</div>
</body></html>"""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(doc, encoding="utf-8")
    return str(p)
