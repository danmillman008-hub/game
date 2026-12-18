"""Persistent learning cycles A/B over the same local state as MCP and web.

A: lesson -> practice -> exam (no initial diagnostic).
B: diagnostic -> diagnosed repair -> independent, different-question check.
The state machine stores revisions so a reload never resets the learner's place.
"""

import json
import uuid

from . import pathway, study
from .store import db, now, read


ACTIONS = {
    "lesson_done": ("A", "lesson"),
    "practice_done": ("A", "practice"),
    "diagnostic_done": ("B", "diagnostic"),
    "repair_done": ("B", "repair"),
    "assessment_done": (None, "assessment"),
    "retry_assessment": ("B", "assessment"),
}


def _row(c, cid):
    row = c.execute("select * from cycles where id=?", (cid,)).fetchone()
    if not row:
        raise ValueError("چرخه پیدا نشد")
    return row


def _public(c, row):
    data = json.loads(row["data"])
    closed = None
    if row["session"]:
        found = c.execute(
            "select closed from sessions where id=?", (row["session"],)
        ).fetchone()
        closed = bool(found and found[0])
    stage = row["stage"]
    if stage == "complete":
        action = "complete"
    elif stage == "lesson":
        action = "guided_lesson"
    elif stage == "repair":
        action = "guided_repair" if data.get("weakness") else "repair_done"
    elif stage == "starting":
        action = "start_diagnostic"
    elif data.get("retry_required"):
        action = "retry_assessment"
    elif closed:
        action = stage + "_done"
    elif row["session"]:
        action = "resume_session"
    else:
        action = stage + "_start"
    return dict(
        cycle=row["id"],
        topic=row["topic"],
        path=row["path"],
        stage=stage,
        session=row["session"],
        session_closed=closed,
        next_action=action,
        revision=data.get("revision", 0),
        weakness=data.get("weakness", []),
        diagnostic_qid=data.get("diagnostic_qid"),
        excluded_qids=data.get("excluded_qids", []),
        retry_required=bool(data.get("retry_required")),
        assessment_kind=data.get("assessment_kind"),
        created=row["created"],
        updated=row["updated"],
    )


def status(cid):
    with db() as c:
        result = _public(c, _row(c, cid))
    if result["session"]:
        # Resume also finalizes an expired exam. Closed reports intentionally
        # contain answers; active diagnostic/exam responses never do.
        result["session_state"] = study.resume(result["session"])
    return result


def latest():
    with db() as c:
        row = c.execute("select * from cycles order by updated desc limit 1").fetchone()
        return _public(c, row) if row else None


def _save(cid, stage, session, data):
    data["revision"] = int(data.get("revision", 0)) + 1
    with db(True) as c:
        c.execute(
            "update cycles set stage=?,session=?,data=?,updated=? where id=?",
            (stage, session, json.dumps(data, ensure_ascii=False), now().timestamp(), cid),
        )


def start(topic, path):
    path = path.upper()
    if path not in ("A", "B"):
        raise ValueError("مسیر چرخه باید A یا B باشد")
    with db(True) as c:
        if topic not in read(c, "topics"):
            raise ValueError("مبحث پیدا نشد")
        _, nodes = study.priorities(c)
        node = next(n for n in nodes if n["id"] == topic)
        if node["needs"]:
            raise ValueError(
                "ابتدا پیش‌نیاز را کامل کن: " + ", ".join(node["needs"])
            )
        active = c.execute("select id from sessions where closed=0").fetchone()
        if active:
            raise ValueError("ابتدا جلسهٔ باز را ادامه بده یا ببند " + active[0])
        active = c.execute(
            "select id from cycles where stage!='complete' limit 1"
        ).fetchone()
        if active:
            raise ValueError("چرخهٔ باز دیگری وجود دارد " + active[0])
        cid = uuid.uuid4().hex[:16]
        stamp = now().timestamp()
        data = dict(version=1, revision=0, excluded_qids=[], weakness=[])
        c.execute(
            "insert into cycles values(?,?,?,?,?,?,?,?)",
            (
                cid,
                topic,
                path,
                "lesson" if path == "A" else "starting",
                None,
                json.dumps(data, ensure_ascii=False),
                stamp,
                stamp,
            ),
        )
    if path == "B":
        try:
            active = study.start(topic, count=1, diagnostic=True)
        except Exception:
            with db(True) as c:
                c.execute("delete from cycles where id=?", (cid,))
            raise
        data["diagnostic_session"] = active["session"]
        _save(cid, "diagnostic", active["session"], data)
    return status(cid)


def _closed_report(row):
    if not row["session"]:
        raise ValueError("این گام جلسه ندارد")
    report = study.resume(row["session"])
    if not report["closed"]:
        raise ValueError("ابتدا پاسخ جلسه را ثبت و آن را تمام کن")
    return report


def advance(cid, action, expected=None):
    if action not in ACTIONS:
        raise ValueError("عملیات چرخه نامعتبر است")
    with db() as c:
        row = _row(c, cid)
        data = json.loads(row["data"])
    required_path, required_stage = ACTIONS[action]
    if row["stage"] != required_stage or (
        required_path and row["path"] != required_path
    ):
        raise ValueError(f"عملیات {action} برای گام {row['stage']} مجاز نیست")
    if expected is not None and str(data.get("revision", 0)) != str(expected):
        raise ValueError("چرخه تغییر کرده است؛ وضعیت تازه را بگیر")

    stage = row["stage"]
    session = row["session"]
    topic = row["topic"]

    if action == "lesson_done":
        guide = pathway.guided(topic, "open")
        if guide["state"] != "complete":
            raise ValueError("ابتدا همهٔ گام‌های درس و بازیابی formative را کامل کن")
        active = study.start(topic)
        session = active["session"]
        data["practice_session"] = session
        stage = "practice"

    elif action == "practice_done":
        report = _closed_report(row)
        if report.get("mode") != "practice":
            raise ValueError("جلسهٔ تمرین معتبر نیست")
        data["practice_report"] = report
        with db() as c:
            count = c.execute(
                "select count(*) from items where topic=?", (topic,)
            ).fetchone()[0]
        if not count:
            raise ValueError("برای آزمون پایانی تست تأییدشده وجود ندارد")
        active = study.start(topic, count=min(5, count), factor=1)
        session = active["session"]
        data["assessment_kind"] = "exam"
        data["assessment_session"] = session
        stage = "assessment"

    elif action == "diagnostic_done":
        report = _closed_report(row)
        if report.get("mode") != "diagnostic" or len(report["details"]) != 1:
            raise ValueError("جلسهٔ diagnostic معتبر نیست")
        detail = report["details"][0]
        qid = detail["id"]
        weakness = []
        if not detail["correct"] or detail["evidence_class"] != "independent":
            weakness.append(
                dict(
                    qid=qid,
                    error=detail["error"],
                    repair_step=detail["repair_step"],
                    evidence_class=detail["evidence_class"],
                )
            )
        data.update(
            diagnostic_qid=qid,
            diagnostic_report=report,
            weakness=weakness,
            excluded_qids=[qid],
            repair_after=now().timestamp(),
        )
        stage = "repair"

    elif action == "repair_done":
        if data.get("weakness"):
            guide = pathway.guided(topic, "open")
            if guide["state"] != "complete":
                raise ValueError("ابتدا مرور repair را تا پایان کامل کن")
            with db() as c:
                checked = c.execute(
                    "select stamp from checks where topic=?", (topic,)
                ).fetchone()
            if not checked or checked[0] < data.get("repair_after", 0):
                raise ValueError("ابتدا بعد از diagnostic گزینهٔ مرور درس/again را اجرا کن")
        try:
            active = study.start(
                topic,
                count=1,
                diagnostic=True,
                exclude=data.get("excluded_qids", []),
            )
        except ValueError as exc:
            raise ValueError(
                "سؤال تأییدشدهٔ متفاوت برای سنجش مستقل موجود نیست؛ بانک را کامل کن"
            ) from exc
        session = active["session"]
        data["assessment_kind"] = "independent"
        data["assessment_session"] = session
        data["retry_required"] = False
        stage = "assessment"

    elif action == "retry_assessment":
        if not data.get("retry_required"):
            raise ValueError("نیازی به تلاش تازه نیست")
        active = study.start(
            topic,
            count=1,
            diagnostic=True,
            exclude=data.get("excluded_qids", []),
        )
        session = active["session"]
        data["assessment_session"] = session
        data["retry_required"] = False

    elif action == "assessment_done":
        report = _closed_report(row)
        if row["path"] == "B":
            if report.get("mode") != "diagnostic" or len(report["details"]) != 1:
                raise ValueError("سنجش مستقل معتبر نیست")
            qid = report["details"][0]["id"]
            if qid in data.get("excluded_qids", []):
                raise ValueError("سؤال سنجش باید با diagnostic و تلاش‌های قبل متفاوت باشد")
            data.setdefault("excluded_qids", []).append(qid)
            if report["independent"]["attempted"] != 1:
                data["retry_required"] = True
                data["last_assessment_report"] = report
                _save(cid, "assessment", session, data)
                return status(cid)
            if data.get("assessment_kind") != "independent":
                raise ValueError("نوع سنجش مستقل معتبر نیست")
        elif report.get("mode") != "exam":
            raise ValueError("سنجش پایانی مسیر A باید آزمون باشد")
        data["assessment_report"] = report
        data["retry_required"] = False
        stage = "complete"

    _save(cid, stage, session, data)
    return status(cid)
