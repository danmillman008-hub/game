"""Konkur exam simulator.

Scoring uses the official formula:  score% = (3·correct − wrong) / (3·total) · 100
(negative marking = 1/3; blanks count in total but are neither correct nor wrong).
تراز is *estimated* from a configurable normal distribution per subject — always
labelled as an estimate, never as an official number.

Section kinds adapt the user's EXAM_TEMPLATE.json (comprehensive/timed/single/
topic/monthly/analytical/review) to the konkur subject structure."""
from __future__ import annotations

from .models import new_exam, today_str

EXAM_KINDS = {
    "topic":    {"name": "آزمون مبحثی",        "minutes_per_q": 2.0, "default_n": 10},
    "single":   {"name": "تک‌درسی",           "minutes_per_q": 3.0, "default_n": 20},
    "mixed":    {"name": "ترکیبی چنددرس",      "minutes_per_q": 3.0, "default_n": 30},
    "review":   {"name": "مرور موارد سررسید",   "minutes_per_q": 2.0, "default_n": 15},
    "mistakes": {"name": "مرور غلط‌ها",        "minutes_per_q": 2.0, "default_n": 15},
    "full":     {"name": "آزمون جامع (شبیه کنکور)", "minutes_per_q": 1.3, "default_n": None},
}

FLAGS = {"skeptical": "شک‌دار", "time_consuming": "زمان‌بر", "trap": "تله"}


def exam_pct(correct: int, wrong: int, total: int, negative: float = 1 / 3) -> float:
    """Official konkur formula: (3C − W)/(3N)·100 with W = wrong (1/3 penalty)."""
    if total <= 0:
        return 0.0
    return (3 * correct - wrong) / (3 * total) * 100


def est_trz(pct: float, subj_cfg: dict) -> int:
    """Rough تراز estimate: z-score of the subject percentage against a stored
    distribution, mapped onto the تراز scale. ALWAYS an estimate."""
    z = (pct - subj_cfg.get("pct_mean", 50)) / subj_cfg.get("pct_std", 20)
    return int(round(subj_cfg.get("trz_mean", 5000) + subj_cfg.get("trz_std", 1500) * z))


def build_exam_questions(service, kind: str, subject: str | None = None, n: int | None = None) -> tuple[list[str], int, str | None]:
    """Pick question ids for an exam. Returns (qids, minutes, subject)."""
    kc = EXAM_KINDS[kind]
    bank = service.bank
    if kind == "full":
        qids: list[str] = []
        for sid, s in service.cfg["subjects"].items():
            cnt = s.get("questions_in_exam", 0)
            if not cnt or s.get("optional"):
                continue
            qids += [q["id"] for q in bank.sample(subject=sid, n=cnt, mix={1: 0.25, 2: 0.5, 3: 0.25})]
        minutes = max(30, round(len(qids) * kc["minutes_per_q"]))
        return qids, minutes, None
    if kind == "review":
        from .scheduler import due_topics
        due = due_topics(service.srs_state())
        qids = []
        for t in due:
            qids += [q["id"] for q in bank.sample(topic_id=t, n=3)]
        qids = list(dict.fromkeys(qids))[: (n or kc["default_n"])]
        return qids, max(10, round(len(qids) * kc["minutes_per_q"])), None
    if kind == "mistakes":
        mids = [m.get("question_id") for m in service.store.read_jsonl("mistakes.jsonl") if m.get("question_id")]
        qids = list(dict.fromkeys(mids))[: (n or kc["default_n"])]
        return qids, max(10, round(len(qids) * kc["minutes_per_q"])), None
    # topic / single / mixed
    mix = service.flow_mix()
    n = n or kc["default_n"]
    qs = bank.sample(subject=subject, n=n, mix=mix)
    qids = [q["id"] for q in qs]
    return qids, max(10, round(len(qids) * kc["minutes_per_q"])), subject


def start_exam(service, kind: str, subject: str | None = None, n: int | None = None) -> dict:
    if kind not in EXAM_KINDS:
        raise ValueError(f"unknown exam kind: {kind}")
    qids, minutes, subj = build_exam_questions(service, kind, subject, n)
    exam = new_exam(kind, subj, qids, minutes)
    exams = service.store.load_json("exams.json", {})
    exams[exam["id"]] = exam
    service.store.save_json("exams.json", exams)
    service.log_session("exam_start", f"{EXAM_KINDS[kind]['name']} — {len(qids)} سؤال، {minutes} دقیقه")
    return exam


def public_exam(exam: dict, bank) -> dict:
    """Exam view without answers (for the UI while taking it)."""
    questions = []
    for i, qid in enumerate(exam["question_ids"]):
        q = bank.get(qid)
        questions.append({
            "index": i, "id": qid,
            "stem": q["stem"] if q else "?",
            "options": q["options"] if q else [],
            "flag": exam["flags"].get(str(i)),
        })
    return {
        "id": exam["id"], "kind": exam["kind"], "subject": exam["subject"],
        "minutes": exam["minutes"], "finished": exam["finished"],
        "questions": questions,
    }


def submit_answer(service, exam_id: str, index: int, choice: int | None, flag: str | None = None) -> dict:
    exams = service.store.load_json("exams.json", {})
    ex = exams[exam_id]
    if flag and flag not in FLAGS:
        raise ValueError(f"unknown flag: {flag}")
    ex["answers"][str(index)] = {"choice": choice, "flag": flag}
    if flag:
        ex["flags"][str(index)] = flag
    exams[exam_id] = ex
    service.store.save_json("exams.json", exams)
    return {"ok": True, "answered": len(ex["answers"]), "of": len(ex["question_ids"])}


def finish_exam(service, exam_id: str, today: str | None = None) -> dict:
    today = today or today_str()
    exams = service.store.load_json("exams.json", {})
    ex = exams[exam_id]
    if ex.get("finished"):
        return ex["result"]
    bank = service.bank
    per_subject: dict[str, dict] = {}
    review = []
    for i, qid in enumerate(ex["question_ids"]):
        q = bank.get(qid)
        if not q:
            continue
        ans = ex["answers"].get(str(i))
        choice = ans["choice"] if ans else None
        flag = ans.get("flag") if ans else None
        subj = q["subject"]
        r = per_subject.setdefault(subj, {"n": 0, "answered": 0, "correct": 0, "wrong": 0, "blank": 0})
        r["n"] += 1
        if choice is None:
            r["blank"] += 1
            review.append({"index": i, "qid": qid, "your_choice": None,
                           "correct_index": q["correct_index"], "was_correct": None,
                           "stem": q["stem"], "options": q["options"],
                           "explanation": q["explanation"], "trap_tags": q.get("trap_tags", []),
                           "flag": flag})
            continue
        r["answered"] += 1
        ok = choice == q["correct_index"]
        if ok:
            r["correct"] += 1
            service.record_answer(q["topic_id"], True, aided=False, question_id=qid,
                                  source=f"exam:{exam_id}", difficulty=q["difficulty"])
        else:
            r["wrong"] += 1
            from .errors import flag_to_trap
            service.record_answer(q["topic_id"], False, aided=False, question_id=qid,
                                  source=f"exam:{exam_id}", difficulty=q["difficulty"],
                                  category="application", trap=flag_to_trap(flag))
        review.append({"index": i, "qid": qid, "your_choice": choice,
                       "correct_index": q["correct_index"], "was_correct": ok,
                       "stem": q["stem"], "options": q["options"],
                       "explanation": q["explanation"], "trap_tags": q.get("trap_tags", []),
                       "flag": flag})
    results = {}
    trz_sum, w_sum = 0.0, 0.0
    for subj, r in per_subject.items():
        r["pct"] = round(exam_pct(r["correct"], r["wrong"], r["n"]), 2)
        cfg = service.cfg["subjects"].get(subj)
        r["est_trz"] = est_trz(r["pct"], cfg) if cfg else None
        if cfg and r["est_trz"] is not None:
            w = cfg.get("weight", 0)
            trz_sum += r["est_trz"] * w
            w_sum += w
        results[subj] = r
    overall_trz = int(round(trz_sum / w_sum)) if w_sum else None
    result = {
        "exam_id": exam_id, "kind": ex["kind"], "finished_at": today,
        "minutes": ex["minutes"], "per_subject": results,
        "overall_est_trz": overall_trz,
        "note": "مقدار تراز «تخمینی» است و ملاک رسمی، کارنامهٔ سازمان سنجش است.",
        "review": review,
    }
    ex["finished"] = True
    ex["result"] = result
    exams[exam_id] = ex
    service.store.save_json("exams.json", exams)
    service.store.append_jsonl("exams_history.jsonl", {
        "exam_id": exam_id, "kind": ex["kind"], "finished_at": today,
        "per_subject": {s: {k: r[k] for k in ("n", "correct", "wrong", "blank", "pct", "est_trz")} for s, r in results.items()},
        "overall_est_trz": overall_trz,
    })
    service.log_session("exam_finish", f"{EXAM_KINDS[ex['kind']]['name']} — تراز تخمینی: {overall_trz}")
    return result
