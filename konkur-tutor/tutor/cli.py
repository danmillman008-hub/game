"""Interactive CLI (the 'UI' when you're not using an MCP client).

Run:  python3 -m tutor.cli --root .
Commands: brief | plan [hours] | week | due | next | topic <id> | search <q> |
          bank [topic] [n] | q <id> | practice [topic] [n] | exam <kind> [subject] [n] |
          a <index> <choice> [flag] | finish <exam_id> | mistakes | stats |
          ingest <file> | addq <file.json> | reflect <text> | export | help | quit
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tutor.exams import EXAM_KINDS, FLAGS  # noqa: E402
from tutor.service import TutorService  # noqa: E402

HELP = """دستورها:
  brief                  خلاصهٔ وضعیت یادگیری (همان get_learner_brief)
  plan [hours]           برنامهٔ امروز      week = برنامهٔ هفتگی
  due                    مرورهای سررسید    next = مبحث بعدیِ پیشنهادی
  topic <id>              جزئیات یک مبحث     search <متن> = جست‌وجو در بانک سؤال و محتوا
  bank [topic] [n]       لیست سؤالات بانک     q <id> = یک سؤال کامل
  practice [topic] [n]    تمرین تعاملی
  exam <kind> [subject] [n]   شروع آزمون (kind: topic|single|mixed|review|mistakes|full)
  a <index> <choice> [flag]    جواب سؤال با اندیس      finish <exam_id> = تصحیح آزمون
  mistakes | stats       گزارش خطاها و آمار
  ingest <file>          ذخیرهٔ متن خام (مثلاً سؤالات کپی‌شده از سایت)     addq <file.json>
  reflect <text>          یادداشت بازتابی       export <path>     quit
  dashboard [path]       ساخت داشبورد HTML (state/dashboard.html)
  sync [targets]         payload برای linear,supabase,calendar,vercel در state/sync/
  remote <target> <json>  ثبت idهای ریموت بعد از push (مثلاً project_id)
"""


def p(*a):
    print(*a, flush=True)


def show_question(q: dict, index: int | None = None) -> None:
    pre = f"[{index}] " if index is not None else ""
    p(f"{pre}{q['stem']}")
    for i, opt in enumerate(q["options"]):
        p(f"   {i+1}. {opt}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    args = ap.parse_args()
    svc = TutorService(args.root)
    p("=== konkur-tutor CLI ===  (help را بزن)")
    stats = svc.get_stats()
    p(f"فاز: {svc.get_plan_today()['phase']} | بانک: {stats['questions_in_bank']} سؤال | "
      f"fringe: {stats['fringe_ready']} | mastered: {stats['mastered_topics']}")
    active_exam = None
    while True:
        try:
            line = input("konkur> ").strip()
        except (EOFError, KeyboardInterrupt):
            p()
            break
        if not line:
            continue
        parts = line.split(maxsplit=1)
        cmd, rest = parts[0].lower(), (parts[1] if len(parts) > 1 else "")
        try:
            if cmd in ("quit", "exit", "q!"):
                break
            elif cmd == "help":
                p(HELP)
            elif cmd == "brief":
                p(json.dumps(svc.get_learner_brief(), ensure_ascii=False, indent=2)[:4000])
            elif cmd == "plan":
                h = float(rest) if rest else None
                p(json.dumps(svc.get_plan_today(h), ensure_ascii=False, indent=2))
            elif cmd == "week":
                p(json.dumps(svc.get_weekly_plan(), ensure_ascii=False, indent=2))
            elif cmd == "due":
                for d in svc.get_due_reviews():
                    p(f"  {d['topic_id']} — {d['title']} ({d['subject']}) due={d['due']} mastery={d['mastery_pct']}%")
            elif cmd == "next":
                p(json.dumps(svc.get_next_topic(), ensure_ascii=False, indent=2))
            elif cmd == "topic":
                p(json.dumps(svc.get_topic(rest.strip()), ensure_ascii=False, indent=2))
            elif cmd == "search":
                p(json.dumps(svc.search_knowledge(rest), ensure_ascii=False, indent=2)[:3000])
            elif cmd == "bank":
                pp = rest.split()
                qs = svc.list_questions(topic_id=pp[0] if pp else None,
                                        limit=int(pp[1]) if len(pp) > 1 else 50)
                for q in qs:
                    p(f"  {q['id']} [{q['subject']}/{q['topic_id']} d{q['difficulty']}] {q['stem'][:80]}")
            elif cmd == "q" and rest:
                p(json.dumps(svc.get_question(rest.strip()), ensure_ascii=False, indent=2))
            elif cmd == "practice":
                pp = rest.split()
                topic = pp[0] if pp else (svc.get_next_topic() or {}).get("topic_id")
                n = int(pp[1]) if len(pp) > 1 else 5
                if not topic:
                    p("هیچ مبحثی برای تمرین نیست؛ اول next را ببین")
                    continue
                qs = svc.bank.sample(topic_id=topic, n=n, mix=svc.flow_mix())
                p(f"--- practice: {svc.graph.nodes[topic]['title']} ({len(qs)} سؤال) ---")
                for i, q in enumerate(qs):
                    show_question(q, i)
                    ans = input("جواب (1-4) [confidence 0-100] [نظر/فکر]: ").split()
                    if not ans:
                        continue
                    choice = int(ans[0]) - 1
                    conf = int(ans[1]) if len(ans) > 1 and ans[1].isdigit() else None
                    thought = " ".join(ans[2:]) if len(ans) > 2 else None
                    aided = choice != q["correct_index"] and input("با راهنمایی بود؟ (y/N): ").lower() == "y"
                    r = svc.record_answer(topic, choice == q["correct_index"], aided,
                                          question_id=q["id"], confidence=conf,
                                          think_aloud=thought, source="cli-practice",
                                          difficulty=q["difficulty"])
                    mark = "✓ درست" if r and choice == q["correct_index"] else "✗ غلط"
                    p(f"  {mark} — تسلط مبحث: {r['mastery_pct']}% | mastered: {r['mastered']} | flow: {r['flow_rate']}")
                    p(f"  پاسخ درست: {q['correct_index']+1} — {q['explanation']}")
                    if q.get("trap_tags"):
                        p(f"  دام‌ها: {q['trap_tags']}")
            elif cmd == "exam":
                pp = rest.split()
                kind = pp[0] if pp else "full"
                subject = pp[1] if len(pp) > 1 else None
                n = int(pp[2]) if len(pp) > 2 else None
                ex = svc.start_exam(kind, subject, n)
                active_exam = ex["id"]
                p(f"آزمون شروع شد: {ex['id']} ({EXAM_KINDS[kind]['name']}, {len(ex['questions'])} سؤال, {ex['minutes']} دقیقه)")
                for q in ex["questions"]:
                    show_question(q, q["index"])
                p("با «a <index> <choice> [flag]» جواب بده و با «finish <exam_id>» تمام کن")
            elif cmd == "a" and active_exam:
                pp = rest.split()
                idx, choice = int(pp[0]), int(pp[1])
                flag = pp[2] if len(pp) > 2 else None
                r = svc.submit_exam_answer(active_exam, idx, choice, flag)
                p(f"ثبت شد ({r['answered']}/{r['of']})")
            elif cmd == "finish":
                ex_id = rest.strip() or active_exam
                res = svc.finish_exam(ex_id)
                p(f"— نتیجهٔ آزمون {ex_id} —")
                for subj, r in res["per_subject"].items():
                    p(f"  {subj}: {r['correct']}/{r['n']} درست، {r['wrong']} غلط، {r['blank']} blank → {r['pct']}% (تراز تخمینی {r['est_trz']})")
                p(f"  تراز کلی تخمینی: {res['overall_est_trz']}")
                for item in res["review"]:
                    if item["was_correct"] is False:
                        p(f"  [{item['index']}] غلط — درست: {item['correct_index']+1} | {item['explanation'][:120]}")
            elif cmd == "mistakes":
                st = svc.get_stats()["mistakes"]
                p(json.dumps(st, ensure_ascii=False, indent=2)[:3000])
            elif cmd == "stats":
                p(json.dumps(svc.get_stats(), ensure_ascii=False, indent=2)[:5000])
            elif cmd == "ingest":
                path = Path(rest.strip())
                r = svc.ingest_text(path.stem, path.read_text(encoding="utf-8"))
                p(json.dumps(r, ensure_ascii=False, indent=2))
            elif cmd == "addq":
                data = json.loads(Path(rest.strip()).read_text(encoding="utf-8"))
                qs = data if isinstance(data, list) else [data]
                out = svc.add_questions(qs)
                p(f"{len(out)} سؤال اضافه شد")
            elif cmd == "reflect":
                svc.add_reflection(rest)
                p("ثبت شد")
            elif cmd == "export":
                dest = Path(rest.strip() or "state_export.json")
                dest.write_text(json.dumps(svc.export_state(), ensure_ascii=False, indent=2), encoding="utf-8")
                p(f"export شد به {dest}")
            elif cmd == "dashboard":
                out = rest.strip() or str(Path("state") / "dashboard.html")
                r = svc.render_dashboard(out)
                p(f"داشبورد HTML ساخته شد: {r['path']}")
            elif cmd == "sync":
                tg = [t.strip() for t in rest.split(",") if t.strip()] if rest else None
                man = svc.prepare_sync(tg)
                p(json.dumps(man, ensure_ascii=False, indent=2)[:3000])
                p("payloadها در state/sync/ — با کانکتور مربوطه push کن و با «remote <target> <json>» ثبت کن")
            elif cmd == "remote":
                pp = rest.split(maxsplit=1)
                rec = svc.record_remote(pp[0], json.loads(pp[1] if len(pp) > 1 else "{}"))
                p(json.dumps(rec, ensure_ascii=False, indent=2))
            else:
                p("دستور ناشناخته. help را بزن.")
        except Exception as e:  # noqa: BLE001
            p(f"خطا: {e}")


if __name__ == "__main__":
    main()
