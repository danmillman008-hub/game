"""Personalized item selection. Difficulty levels are expert priors, not calibrated IRT items."""

from __future__ import annotations
import json, math, statistics, hashlib
from datetime import datetime
from .store import now, TEHRAN

GRID = tuple(i / 4 for i in range(-16, 17))


def p_item(theta, d):
    return 0.25 + 0.71 / (1 + math.exp(-1.25 * (theta - 0.85 * (d - 3))))


CURVES = {d: tuple(p_item(x, d) for x in GRID) for d in range(1, 6)}


def distribution(history, stamp):
    # Shrink stale evidence, repeated trials, slow or helped successes.
    logw = [-0.5 * ((v + 0.65) / 1.10) ** 2 for v in GRID]
    seen = set()
    for a in reversed(history):
        if not a["choice"]:
            continue
        w = 2 ** (-max(0, stamp - a["stamp"]) / (86400 * 35))
        if a["q"] in seen:
            w *= 0.22
        seen.add(a["q"])
        if a["ok"]:
            if a["hint"] or a["confidence"] == 1:
                w *= 0.18
            elif (a["secs"] or 0) > a["target"]:
                w *= 0.8
        for i, p in enumerate(CURVES[a["d"]]):
            logw[i] += w * math.log(p if a["ok"] else 1 - p)
    peak = max(logw)
    weights = [math.exp(x - peak) for x in logw]
    z = sum(weights)
    return [x / z for x in weights]


def estimate(weights, d):
    p = sum(w * y for w, y in zip(weights, CURVES[d]))
    # Mutual information in nats for a binary response.
    info = sum(
        w * (q * math.log(q / p) + (1 - q) * math.log((1 - q) / (1 - p)))
        for w, q in zip(weights, CURVES[d])
    )
    return p, info


def recent(c, k, limit=80):
    return [
        dict(r)
        for r in c.execute(
            """select q,d,choice,confidence,secs,hint,stamp,
    coalesce(choice=json_extract(data,'$.answer'),0) ok,
    json_extract(data,'$.target_seconds') target,error
    from turns t join items i on i.id=t.q where stamp is not null and topic=?
    order by stamp desc,t.id desc limit ?""",
            (k, limit),
        )
    ]


def evidence(rows):
    # First encounter of a question is stronger evidence for transfer.
    unique = {}
    for r in reversed(rows):
        unique.setdefault(r["q"], r)
    return list(reversed(list(unique.values())))


def state(rows, stamp):
    weights = distribution(rows, stamp)
    first = evidence(rows)
    valid = [
        r
        for r in first
        if not r["hint"] and r["choice"] and (r["confidence"] or 1) > 1
    ]
    independent = sum(bool(r["ok"]) for r in valid)
    speed = [r["secs"] / r["target"] for r in valid if r["secs"] and r["ok"]]
    two_misses = len(rows) >= 2 and all(not r["ok"] for r in rows[:2])
    helped = bool(rows and (rows[0]["hint"] or rows[0]["confidence"] == 1))
    gap = bool(rows and not rows[0]["ok"] and rows[0]["confidence"] == 3)
    scores = {d: estimate(weights, d) for d in range(1, 6)}
    # Fixed five-beat template. Failure changes support, never the key or score.
    beat = len(rows) % 5
    name, target = [
        ("گرم‌کردن", 0.86),
        ("تمرین", 0.76),
        ("چالش", 0.65),
        ("انتقال", 0.70),
        ("تثبیت", 0.82),
    ][beat]
    if two_misses or gap:
        name, target = "رفع خطا", 0.87
    elif rows and (not rows[0]["ok"] or helped):
        name, target = "با راهنمایی کمتر", 0.82
    elif (
        rows
        and len(valid) >= 3
        and all(r["ok"] and not r["hint"] and r["confidence"] > 1 for r in rows[:3])
    ):
        target = max(0.61, target - 0.07)
    support = (
        "مثال حل‌شده"
        if gap or two_misses
        else "راهنمای گام‌به‌گام"
        if helped
        else "بازیابی مستقل"
    )
    # A conservative lower bound complements raw accuracy.
    n = len(valid)
    a = independent / max(1, n)
    lower = (
        (a + 1 / (2 * n) - math.sqrt(a * (1 - a) / n + 1 / (4 * n * n))) / (1 + 1 / n)
        if n
        else 0
    )
    return dict(
        beat=beat + 1,
        phase=name,
        target=target,
        support=support,
        repair=gap or two_misses,
        independent=independent,
        sampled=n,
        accuracy=round(a, 3) if n else None,
        lower=round(lower, 3),
        pace=round(statistics.median(speed), 2) if speed else None,
        challenge_ready=n >= 5 and lower >= 0.55 and not two_misses,
        scores=scores,
    )


def difficulty_utility(profile, d, has_history, exam=False):
    """The exact non-review utility used by pick and synthetic evaluation."""
    p, info = profile["scores"][d]
    target = 0.65 if exam else profile["target"]
    value = -abs(p - target) + 0.55 * info
    if not has_history and not exam:
        value -= 0.22 * (d - 1)
    if not exam and d >= 4 and not profile["challenge_ready"]:
        value -= 0.2
    return value


def pick(c, node, count, exam, stamp, exclude=()):
    k = node["id"]
    excluded = set(exclude)
    rows = recent(c, k)
    profile = state(rows, stamp)
    seen = {r["q"] for r in rows[:3]}
    seed = "|".join(str(r["q"]) + "-" + str(r["choice"]) for r in rows[:5])
    ranked = []
    for d in range(1, 6):
        p, info = profile["scores"][d]
        # Keep fresh candidates bounded per difficulty. History breaks ties inside a short candidate window.
        amount = (count if exam else 3) + len(excluded)
        fresh = c.execute(
            """select id from items where topic=? and d=? and not exists
          (select 1 from reviews where q=items.id) order by id limit ?""",
            (k, d, amount),
        ).fetchall()
        for (q,) in fresh:
            utility = difficulty_utility(profile, d, bool(rows), exam)
            ranked.append((utility, q, p, d, False))
    if node["due"] or exam:
        from fsrs import Card, Scheduler

        scheduler = Scheduler()
        due = c.execute(
            """select q,d,card,due from reviews join items on q=items.id
        where topic=? and due<=? order by due limit ?""",
            (k, 1e16 if exam else stamp, max(8, count) + len(excluded)),
        )
        for q, d, card, when in due:
            p, info = profile["scores"][d]
            recall = scheduler.get_card_retrievability(
                Card.from_dict(json.loads(card)),
                datetime.fromtimestamp(stamp, TEHRAN).astimezone(
                    __import__("datetime").timezone.utc
                ),
            )
            bonus = 1.25 + (1 - recall) - (0.22 if q in seen else 0)
            ranked.append(
                (-1 if exam else bonus - abs(p - profile["target"]), q, p, d, True)
            )
    ranked = [record for record in ranked if record[1] not in excluded]
    ranked.sort(
        key=lambda t: (
            -t[0],
            hashlib.blake2s((seed + t[1]).encode()).hexdigest()
            if seed and not t[4]
            else t[1],
        )
    )
    return [(q, p, d, is_due) for _, q, p, d, is_due in ranked[:count]], profile


def describe(c, node, stamp=None):
    stamp = stamp or now().timestamp()
    choices, s = pick(c, node, 1, False, stamp)
    scores = s.pop("scores")
    s.update(
        topic=node["id"],
        title=node["title"],
        due=node["due"],
        needs=node["needs"],
        exam_weight=node["exam_weight"],
        next_id=None,
        probability=None,
    )
    if choices:
        q, p, d, due = choices[0]
        s.update(
            next_id=q,
            probability=round(p, 3),
            difficulty=d,
            information=round(scores[d][1], 4),
            review=due,
        )
    if s["repair"]:
        s["why"] = (
            "دو خطای پیاپی یا خطای مطمئن ثبت شد. ابتدا یک مثال را دوباره بررسی کن."
        )
    elif node["needs"]:
        s["why"] = "برای مبحث پیش‌نیاز هنوز شواهد کافی ثبت نشده است."
    elif not choices:
        s["why"] = "در این مبحث تمرین تازه یا سررسیدشده نداریم."
    elif s["review"]:
        s["why"] = "زمان مرور این سؤال رسیده است."
    elif not s["sampled"]:
        s["why"] = "هنوز شواهد مستقل کافی نیست. از یک تست ساده شروع می‌کنیم."
    else:
        s["why"] = (
            "دشواری با پاسخ‌های مستقل، کمک‌های قبلی و جایگاه فعلی در تمرین پنج‌تایی تنظیم شد."
        )
    return s


def batch(c, node):
    """Use standard item times and actual remaining inventory; never manufacture a quota."""
    k = node["id"]
    rows = recent(c, k)
    s = state(rows, now().timestamp())
    records = c.execute(
        """select s.id,s.deadline-s.start budget,count(*) n,
    sum(case when choice=json_extract(data,'$.answer') then 1 else 0 end) hits,
    sum(json_extract(data,'$.target_seconds')) nominal
    from turns t join sessions s on s.id=t.s join items i on i.id=q
    where s.mode='exam' and s.closed=1 and topic=? and not exists
    (select 1 from turns other join items oi on oi.id=other.q where other.s=s.id and oi.topic!=i.topic)
    group by s.id
    having n>=5 order by s.start desc limit 8""",
        (k,),
    ).fetchall()
    stage = 0
    if s["sampled"] >= 5 and (s["accuracy"] or 0) >= 0.65:
        stage = 1
    if s["sampled"] >= 15 and s["lower"] >= 0.55:
        stage = 2
    if stage == 2:
        for r in reversed(records):
            if r["n"] < 15:
                continue
            if r["hits"] / r["n"] >= 0.7 and r["budget"] / r["nominal"] <= (
                [1.25, 1, 0.75][stage - 2] + 0.002
            ):
                stage = min(4, stage + 1)
            elif r["hits"] / r["n"] < 0.6:
                stage = max(1, stage - 1)
            if stage == 1:
                break
    if s["repair"]:
        stage = 0
    available = c.execute(
        """select count(*) from items left join reviews on id=q where topic=? and (q is null or due<=?)""",
        (k, now().timestamp()),
    ).fetchone()[0]
    count = 5 if stage == 0 else 15
    return dict(
        stage=[
            "آموزشی",
            "تسلط",
            "زمان‌دار با فرصت بیشتر",
            "زمان استاندارد",
            "سرعت اختیاری",
        ][stage],
        count=min(node["questions"] if stage >= 2 else available, count),
        goal=count,
        available=available,
        speed_factor=[None, None, 1.25, 1, 0.75][stage],
        shortage=max(0, count - (node["questions"] if stage >= 2 else available)),
        sample_size=s["sampled"],
        accuracy=s["accuracy"],
        tempo_ratio=s["pace"],
    )
