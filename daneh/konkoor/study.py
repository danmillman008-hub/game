"""Deterministic selection, grading and learner state, independent of the LLM."""

import json, uuid, math, os
from datetime import date
from fsrs import Card, Rating, Scheduler
from .store import db, now, today, read, dump, shamsi, norm, TEHRAN
from .maze import upcoming
from . import policy

scheduler = Scheduler(enable_fuzzing=False)
PRIOR = 0.28


def mastery(c, k):
    row = c.execute("select m,n,step from skills where topic=?", (k,)).fetchone()
    return tuple(row) if row else (PRIOR, 0, 0)


def likelihood(d):
    return 0.25, 0.05 + 0.045 * (d - 1)


def update(m, d, ok, weight):
    g, s = likelihood(d)
    a, b = (1 - s, g) if ok else (s, 1 - g)
    posterior = m * a / (m * a + (1 - m) * b)
    return max(0.03, min(0.99, m + weight * (posterior + 0.06 * (1 - posterior) - m)))


def priorities(c):
    graph = read(c, "topics")
    custom = c.execute(
        "select name,day,data from exams where day>=? order by day,name limit 1",
        (today().isoformat(),),
    ).fetchone()
    maze = upcoming() if os.getenv("KONKOOR_MAZE", "1") != "0" else None
    weights = {}
    target = None
    if custom:
        weights = json.loads(custom["data"])["weights"]
        target = dict(
            name=custom["name"],
            date=shamsi(custom["day"]),
            day=custom["day"],
            source=json.loads(custom["data"])["source"],
        )
    elif maze:
        target = dict(name="ماز تجربی", **maze)
        weights = {k: 1 for k, t in graph.items() if maze["stage"] in t["maze_stages"]}
    days = (date.fromisoformat(target["day"]) - today()).days if target else None
    states = {r[0]: tuple(r)[1:] for r in c.execute("select * from skills")}
    counts = {
        r[0]: r[1] for r in c.execute("select topic,count(*) from items group by topic")
    }
    dues = {
        r[0]: r[1]
        for r in c.execute(
            "select topic,count(*) from reviews join items on q=id where due<=? group by topic",
            (now().timestamp(),),
        )
    }
    from .pathway import check_for

    passed = {r[0] for r in c.execute("select topic from checks where passed=1")}
    practiced = dict(
        c.execute(
            "select topic,count(*) from reviews join items on q=id group by topic"
        )
    )

    def pending(k):
        return states.get(k, (PRIOR, 0, 0))[2] < len(graph[k]["steps"]) or (
            k not in passed and bool(check_for(k, graph[k]))
        )

    def available(k):
        return counts.get(k, 0) - practiced.get(k, 0) + dues.get(k, 0)

    ranked = {}
    for k, t in graph.items():
        m, n, step = states.get(k, (PRIOR, 0, 0))
        needs = [
            p
            for p in t["requires"]
            if states.get(p, (PRIOR, 0, 0))[0] < 0.65 and (available(p) or pending(p))
        ]
        weight = weights.get(k, 0)
        score = (
            (1 - m)
            + (0.15 if counts.get(k, 0) else 0)
            + min(0.85, 0.35 * dues.get(k, 0))
            + weight * (1 + 5 / (1 + (days or 0)))
            - 0.5 * bool(needs)
        )
        ranked[k] = dict(
            id=k,
            title=t["title"],
            chapter=t["chapter"],
            subject=t["subject"],
            requires=t["requires"],
            needs=needs,
            mastery=round(m, 3) if n else None,
            attempts=n,
            pending=pending(k),
            available=available(k),
            step=step,
            steps=len(t["steps"]),
            questions=counts.get(k, 0),
            due=dues.get(k, 0),
            exam_weight=weight,
            priority=score,
            source=t["source"],
        )
    for t in sorted(ranked.values(), key=lambda x: -x["priority"]):

        def boost(i, v):
            if v > ranked[i]["priority"]:
                ranked[i]["priority"] = v
                for j in ranked[i]["needs"]:
                    boost(j, v + 0.1)

        for i in t["needs"]:
            boost(i, t["priority"] + 0.1)
    return target, sorted(ranked.values(), key=lambda x: -x["priority"])


def plan(minutes=30):
    if not 5 <= minutes <= 720:
        raise ValueError("۵ تا ۷۲۰ دقیقه")
    remain = minutes
    tasks = []
    later = []
    focus = 0
    with db() as c:
        target, nodes = priorities(c)

        def add(n, kind, budget, practice=False):
            nonlocal remain, focus
            if focus >= 71 and remain >= 20:
                tasks.append(
                    dict(
                        topic=None,
                        title="استراحت",
                        action="فاصله از مطالعه",
                        minutes=15,
                        source="برنامهٔ مطالعه",
                        in_exam=False,
                        practice=None,
                    )
                )
                remain -= 15
                focus = 0
            mins = min(remain, budget, 75 - focus)
            if mins < 5:
                return
            b = None
            if practice:
                b = policy.batch(c, n)
                if not b["count"]:
                    return
                slowest = c.execute(
                    "select max(json_extract(data,'$.target_seconds')) from items where topic=?",
                    (n["id"],),
                ).fetchone()[0]
                # Reserve review time, including for speed drills. Do not shrink a timed set.
                per = math.ceil(slowest * (b["speed_factor"] or 1)) + 30
                if b["speed_factor"] and b["count"] * per > mins * 60:
                    b.update(
                        stage="مرور کوتاه",
                        speed_factor=None,
                        count=min(b["available"], 5),
                    )
                    per = slowest + 30
                b.update(count=min(b["count"], mins * 60 // per), seconds_per_item=per)
                if not b["count"]:
                    return
                mins = min(mins, max(5, math.ceil(b["count"] * per / 60)))
            tasks.append(
                dict(
                    topic=n["id"],
                    title=n["title"],
                    action=kind,
                    minutes=mins,
                    source=n["source"],
                    in_exam=bool(n["exam_weight"]),
                    practice=b,
                )
            )
            remain -= mins
            focus += mins

        if target and 0 <= (date.fromisoformat(target["day"]) - today()).days <= 2:
            nodes.sort(
                key=lambda n: (
                    not bool(n["due"]),
                    not bool(n["attempts"]),
                    -n["priority"],
                )
            )
        for n in nodes:
            if remain < 5:
                break
            if n["needs"]:
                continue
            if n["due"]:
                add(n, "مرور سررسیدشده و تحلیل", 12, True)
            elif n["pending"]:
                add(n, "یادگیری", 15)
                if n["available"]:
                    if n["subject"].startswith(("زیست", "زمین")):
                        later.append(n)
                    else:
                        add(n, "تست و تحلیل", 12, True)
            elif n["available"] or n["questions"] >= 15:
                add(n, "تست و مرور ترکیبی", 45 if n["attempts"] >= 15 else 12, True)
        for n in later:
            add(n, "بازیابی با فاصله و تحلیل", 12, True)
    covered = {x["subject"] for x in nodes if x["exam_weight"] and x["questions"]}
    return dict(
        exam=target,
        matched_topics=sum(bool(n["exam_weight"]) for n in nodes),
        uncovered_subjects=[
            s
            for s in (target or {}).get("scope", {})
            if not any(y.startswith(s) for y in covered)
        ],
        tasks=tasks,
        unused_minutes=remain,
        notice="برنامهٔ جایگزین خارج از بودجه؛ هنوز مبحث منطبق ثبت نشده"
        if target and not any(n["exam_weight"] for n in nodes)
        else None,
    )


def lesson(topic, advance=False):
    with db(True) as c:
        t = read(c, "topics")[topic]
        m, n, i = mastery(c, topic)
        if advance:
            i = min(i + 1, len(t["steps"]))
            c.execute("insert or replace into skills values(?,?,?,?)", (topic, m, n, i))
        return dict(
            topic=topic,
            title=t["title"],
            source=t["source"],
            step=min(i + 1, len(t["steps"])),
            total=len(t["steps"]),
            text=t["steps"][i] if i < len(t["steps"]) else None,
            done=i == len(t["steps"]),
            prerequisites=t["requires"],
        )


def start(
    topic=None,
    count=1,
    seconds=0,
    exam_scope=False,
    factor=None,
    diagnostic=False,
    exclude=(),
):
    if factor is not None and factor not in (0.75, 1, 1.25):
        raise ValueError("ضریب زمان نامعتبر")
    if diagnostic and (seconds or factor is not None or count != 1 or exam_scope):
        raise ValueError("diagnostic فقط یک سؤال مستقل و بدون زمان/راهنما است")
    excluded = set(exclude)
    if not all(isinstance(q, str) for q in excluded):
        raise ValueError("فهرست حذف سؤال نامعتبر است")
    exam = not diagnostic and (seconds > 0 or factor is not None)
    if not 1 <= count <= 200 or not 0 <= seconds <= 18000 or (not exam and count != 1):
        raise ValueError("تعداد یا زمان نامعتبر")
    with db(True) as c:
        active = c.execute("select id from sessions where closed=0").fetchone()
        if active:
            raise ValueError("جلسه باز است، ادامه بده یا ببند " + active[0])
        _, nodes = priorities(c)
        eligible = [
            n
            for n in nodes
            if n["questions"]
            and (topic is None or n["id"] == topic)
            and (not exam_scope or n["exam_weight"])
        ]
        if not exam and topic is None:
            eligible.sort(key=lambda n: (bool(n["needs"]), -n["priority"]))
        options = []
        for n in eligible:
            pool, _ = policy.pick(
                c, n, count, exam, now().timestamp(), exclude=excluded
            )
            for j, (q, probability, d, is_due) in enumerate(pool):
                options.append(
                    (
                        j / max(n["exam_weight"], 1),
                        -n["priority"],
                        q,
                        probability,
                    )
                )
            if not exam and options:
                break
        if not options:
            raise ValueError("تست تأییدشدهٔ تازه یا سررسیدشده در این محدوده نیست")
        if factor is not None:
            seconds = round(
                factor
                * sum(
                    c.execute(
                        "select json_extract(data,'$.target_seconds') from items where id=?",
                        (q,),
                    ).fetchone()[0]
                    for _, _, q, _ in sorted(options)[:count]
                )
            )
            if seconds > 18000:
                raise ValueError("آزمون بیش از پنج ساعت است")
        sid = uuid.uuid4().hex[:16]
        stamp = now().timestamp()
        c.execute(
            "insert into sessions values(?,?,?,?,0)",
            (
                sid,
                "diagnostic" if diagnostic else "exam" if exam else "practice",
                stamp,
                stamp + seconds if exam else None,
            ),
        )
        for _, _, q, p in sorted(options)[:count]:
            c.execute("insert into turns(s,q,pred) values(?,?,?)", (sid, q, p))
        return show(c, sid)


def session(c, sid):
    a = c.execute("select * from sessions where id=?", (sid,)).fetchone()
    if not a:
        raise ValueError("جلسه پیدا نشد")
    return a


def turns(c, sid):
    return c.execute(
        "select t.*,i.data from turns t join items i on t.q=i.id where s=? order by t.id",
        (sid,),
    ).fetchall()


def show(c, sid):
    a = session(c, sid)
    if a["closed"]:
        return report(c, sid)
    remaining = (
        max(0, math.ceil(a["deadline"] - now().timestamp())) if a["deadline"] else None
    )
    questions = []
    for r in turns(c, sid):
        q = json.loads(r["data"])
        questions.append(
            {
                **{k: q[k] for k in ["id", "stem", "options", "source", "difficulty"]},
                "asset": q.get("asset"),
                "selected": r["choice"],
                "confidence": r["confidence"],
                "reason": r["reason"],
                "seconds": r["secs"],
            }
        )
    explanation = None
    if a["mode"] == "practice":
        _, nodes = priorities(c)
        explanation = policy.describe(
            c, next(n for n in nodes if n["id"] == q["topic"]), now().timestamp()
        )
    return dict(
        recommendation=explanation,
        session=sid,
        mode=a["mode"],
        remaining=remaining,
        questions=questions,
        closed=False,
    )


def resume(sid):
    with db(True) as c:
        a = session(c, sid)
        if not a["closed"] and a["deadline"] and a["deadline"] <= now().timestamp():
            return finish(c, sid)
        return show(c, sid)


def hint(sid):
    with db(True) as c:
        a = session(c, sid)
        if a["mode"] != "practice" or a["closed"]:
            raise ValueError("راهنمایی در آزمون یا جلسه بسته مجاز نیست")
        c.execute("update turns set hint=1 where s=?", (sid,))
        return json.loads(turns(c, sid)[0]["data"])["hint"]


def answer(sid, qid, choice, confidence=2, seconds=None, reason="", error=""):
    if (
        choice not in range(5)
        or confidence not in range(1, 4)
        or (seconds is not None and not 0 <= seconds <= 86400)
    ):
        raise ValueError("گزینه ۰ تا ۴، اطمینان ۱ تا ۳ و زمان به ثانیه")
    with db(True) as c:
        a = session(c, sid)
        if a["closed"]:
            return report(c, sid)
        if a["deadline"] and now().timestamp() >= a["deadline"]:
            return finish(c, sid)
        secs = (
            seconds
            if seconds is not None
            else (int(now().timestamp() - a["start"]) if not a["deadline"] else None)
        )
        n = c.execute(
            "update turns set choice=?,confidence=?,secs=?,reason=?,error=? where s=? and q=?",
            (choice, confidence, secs, reason[:1200], error[:100], sid, qid),
        ).rowcount
        if not n:
            raise ValueError("شناسهٔ سؤال به این جلسه تعلق ندارد")
        return show(c, sid) if a["deadline"] else finish(c, sid)


def close(sid):
    with db(True) as c:
        return finish(c, sid)


def finish(c, sid):
    a = session(c, sid)
    if a["closed"]:
        return report(c, sid)
    stamp = now()
    for r in turns(c, sid):
        q = json.loads(r["data"])
        k = q["topic"]
        m, n, i = mastery(c, k)
        choice = r["choice"] or 0
        ok = choice == q["answer"]
        conf = r["confidence"] or 1
        slow = (r["secs"] or 0) > q["target_seconds"]
        previous = c.execute(
            "select card from reviews where q=?", (q["id"],)
        ).fetchone()
        helped = bool(r["hint"])
        guess = bool(choice and conf == 1 and not helped)
        assisted = helped or guess
        independent = bool(choice and not assisted)
        if independent:
            w = (0.35 if previous else 1) * (0.75 if slow and ok else 1)
            m = update(m, q["difficulty"], ok, w)
            c.execute("insert or replace into skills values(?,?,?,?)", (k, m, n + 1, i))
        # Helped answers and guesses still receive FSRS review and feedback,
        # but never increment independent mastery evidence.
        card = Card.from_dict(json.loads(previous[0])) if previous else Card()
        rating = (
            Rating.Again if not ok else Rating.Hard if assisted or slow else Rating.Good
        )
        card, _ = scheduler.review_card(card, rating, review_datetime=stamp)
        c.execute(
            "insert or replace into reviews values(?,?,?)",
            (q["id"], dump(card.to_dict()), card.due.timestamp()),
        )
        issue = r["error"] or (
            "سفید"
            if not choice
            else "خطای با اطمینان بالا"
            if not ok and conf == 3
            else "نیاز به بررسی"
            if not ok
            else "با کمک یا حدس"
            if assisted
            else "کند"
            if slow
            else ""
        )
        xp = 0 if not choice else (3 if previous else 6) if ok and not assisted else 2
        c.execute(
            "update turns set stamp=?,error=?,xp=? where id=?",
            (stamp.timestamp(), issue, xp, r["id"]),
        )
    c.execute("update sessions set closed=1 where id=?", (sid,))
    return report(c, sid)


def read_step(c, topic, row):
    steps = json.loads(
        c.execute("select data from topics where id=?", (topic,)).fetchone()[0]
    )["steps"]
    return steps[min(len(steps) - 1, 1)] if row["confidence"] == 3 else steps[0]


def report(c, sid):
    rows = turns(c, sid)
    details = []
    correct = wrong = 0
    for r in rows:
        q = json.loads(r["data"])
        ok = r["choice"] == q["answer"]
        correct += ok
        wrong += bool(r["choice"]) and not ok
        evidence_class = (
            "blank"
            if not r["choice"]
            else "assisted"
            if r["hint"]
            else "guess"
            if (r["confidence"] or 1) == 1
            else "independent"
        )
        details.append(
            dict(
                id=q["id"],
                topic=q["topic"],
                asset=q.get("asset"),
                choice=r["choice"] or 0,
                answer=q["answer"],
                correct=ok,
                explanation=q["explanation"],
                source=q["source"],
                key_source=q["key_source"],
                error=r["error"],
                xp=r["xp"],
                seconds=r["secs"],
                target=q["target_seconds"],
                reason=r["reason"],
                confidence=r["confidence"],
                hint_used=bool(r["hint"]),
                evidence_class=evidence_class,
                repair_step=read_step(c, q["topic"], r)
                if not ok or r["error"]
                else None,
                prediction=round(r["pred"], 3),
                next_action="حل یک نمونهٔ تازه"
                if ok and not r["error"]
                else "بازگشت به دلیل پاسخ و مرور فاصله‌دار",
            )
        )
    def evidence_summary(kind):
        selected = [d for d in details if d["evidence_class"] == kind]
        hits = sum(bool(d["correct"]) for d in selected)
        return dict(
            attempted=len(selected),
            correct=hits,
            wrong=len(selected) - hits,
            accuracy=round(hits / len(selected), 4) if selected else None,
        )

    a = session(c, sid)
    return dict(
        session=sid,
        closed=True,
        mode=a["mode"],
        score_basis="درصد رسمی همهٔ پاسخ‌ها؛ accuracyهای کمکی و مستقل جدا و بدون نمره منفی",
        independent=evidence_summary("independent"),
        assisted=evidence_summary("assisted"),
        guesses=evidence_summary("guess"),
        correct=correct,
        wrong=wrong,
        blank=len(rows) - correct - wrong,
        percent=round(100 * (3 * correct - wrong) / (3 * len(rows)), 2),
        details=details,
        xp=sum(d["xp"] for d in details),
    )


def history(limit=10):
    with db() as c:
        return [
            dict(r)
            for r in c.execute(
                """select id,mode,start,closed from sessions order by start desc limit ?""",
                (min(50, max(limit, 1)),),
            )
        ]


def dashboard():
    from datetime import datetime, time

    start = datetime.combine(today(), time.min, TEHRAN).timestamp()
    with db() as c:
        target, nodes = priorities(c)
        xp, done = c.execute(
            "select coalesce(sum(xp),0),count(case when stamp>=? and choice>0 then 1 end) from turns",
            (start,),
        ).fetchone()
        errors = [
            dict(r)
            for r in c.execute(
                "select error,count(*) n from turns where stamp is not null and error!='' group by error order by n desc limit 6"
            )
        ]
        rows = c.execute("""select pred,confidence,choice=json_extract(data,'$.answer') ok from turns join items on q=items.id
          where stamp is not null and choice>0 and hint=0 and confidence>1
          order by stamp desc limit 100""").fetchall()
        high = [r["ok"] for r in rows if r["confidence"] == 3]
        return dict(
            xp=xp,
            level=1 + xp // 50,
            today=done,
            goal=5,
            exam=target,
            nodes=nodes,
            errors=errors,
            evidence=len(rows),
            high_confidence_misses=len(high) - sum(high),
            brier=round(sum((r["pred"] - r["ok"]) ** 2 for r in rows) / len(rows), 4)
            if rows
            else None,
        )


COVERAGE_SUBJECTS = ("زیست", "شیمی", "فیزیک", "ریاضی")


def coverage():
    """Count local records without inventing syllabus-coverage percentages."""
    with db() as c:
        target, nodes = priorities(c)
        graph = read(c, "topics")
        attempts = dict(
            c.execute(
                """select i.topic,count(*) from turns t join items i on i.id=t.q
        where t.stamp is not null and t.choice>0 and t.hint=0 and t.confidence>1
        group by i.topic"""
            )
        )

    def group(value):
        normalized = norm(value)
        return next(
            (s for s in COVERAGE_SUBJECTS if normalized.startswith(norm(s))), "دیگر"
        )

    synthetic = bool(graph) and all(
        key.startswith(("demo.", "fixture.", "synthetic."))
        or any(
            word in norm(topic["source"])
            for word in ("ساختگی", "مصنوعی", "آزمایشی")
        )
        for key, topic in graph.items()
    )
    subjects = []
    for subject in COVERAGE_SUBJECTS:
        members = [n for n in nodes if group(n["subject"]) == subject]
        targeted = [n for n in members if n["exam_weight"]]
        subjects.append(
            dict(
                subject=subject,
                local_topics=len(members),
                local_questions=sum(n["questions"] for n in members),
                target_topics=len(targeted),
                target_questions=sum(n["questions"] for n in targeted),
                independent_attempts=sum(attempts.get(n["id"], 0) for n in members),
                due_reviews=sum(n["due"] for n in members),
                model_estimated_mastered_topics=sum(
                    bool(n["attempts"]) and (n["mastery"] or 0) >= 0.65
                    for n in members
                ),
                coverage_percent=None,
                status="local_counts_only" if members else "no_local_records",
            )
        )
    return dict(
        data_class="synthetic_demo" if synthetic else "local_unverified",
        real_data_status=(
            "BLOCKED_MISSING_REAL_DATA" if synthetic else "UNVERIFIED_LOCAL_DATA"
        ),
        coverage_percent=None,
        target=target,
        subjects=subjects,
        notice=(
            "این‌ها شمارش رکوردهای همین پایگاه هستند، نه درصد پوشش سرفصل. "
            "بدون نگاشت کامل و تأییدشدهٔ منبع/سرفصل و بانک واقعی، درصد و تسلط واقعی اعلام نمی‌شود."
        ),
        real_data_requirements=[
            "منبع و کلید تأییدشده برای هر چهار درس",
            "نگاشت نسخه‌دار مباحث بانک به سرفصل رسمی و بودجهٔ آزمون",
            "دادهٔ کافی پاسخ مستقل برای برآورد؛ تخمین مدل جای اندازه‌گیری واقعی نیست",
        ],
    )


def coach(sid, qid):
    with db() as c:
        if not session(c, sid)["closed"]:
            raise ValueError("ابتدا آزمون را تمام کن")
        r = next((r for r in turns(c, sid) if r["q"] == qid), None)
        if not r:
            raise ValueError("سؤال نامعتبر")
        q = json.loads(r["data"])
        t = read(c, "topics")[q["topic"]]
    from .mentor import advise

    return advise(q, t, dict(r))
