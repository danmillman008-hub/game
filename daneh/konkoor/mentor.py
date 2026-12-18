"""Optional AI enriches feedback only. A model failure cannot change evidence or scores."""

import time, os, json, httpx
from . import library
from .store import db


def advise(q, t, r):
    model = os.getenv("KONKOOR_MODEL", "")
    ident = (
        "coach:"
        + model
        + ":"
        + os.getenv("KONKOOR_COACH_VISION", "0")
        + ":"
        + str(r["id"])
    )
    local = dict(
        source=q["source"],
        unverified=False,
        evidence=q["explanation"],
        possible_error=r["error"] or "دلیل کافی برای تشخیص خطا نیست.",
        next_step=t["steps"][min(1, len(t["steps"]) - 1)]
        if r["confidence"] == 3
        else t["steps"][0],
        mode="local",
    )
    if not model or not (
        os.getenv("KONKOOR_API_KEY") or os.getenv("OPENAI_API_KEY")
    ):
        return dict(
            local,
            provider="مربی API پیکربندی نشده؛ بدون درخواست شبکه، راهنمای محلی",
        )
    with db() as c:
        cached = c.execute(
            "select value from preferences where name=?", (ident,)
        ).fetchone()
        if cached:
            return json.loads(cached[0])
        last = c.execute(
            "select value from preferences where name=?", ("retry:" + model,)
        ).fetchone()
        if last and float(last[0]) > time.time():
            return dict(local, provider="در انتظار بازیابی سرویس")
    prompt = """اگر صورت سؤال در تصویر است و تصویر به تو نرسیده، از اظهار نظر درباره متن و گزینه‌ها خودداری کن. شما معلم کنکور هستید. از سرنخ حل، انتخاب، توضیح ثبت‌شده و یادداشت داوطلب استفاده کن. کلید و گزینه‌ها را تغییر نده. تنها یک مشاهده، فرضیهٔ محتاطانه دربارهٔ خطا و یک تمرین ذهنی کوتاه ارائه کن. بدون شواهد بگو نامشخص است. سؤال یا گزینهٔ جدید نساز. سه رشتهٔ فارسی در JSON با کلیدهای evidence, possible_error, next_step."""
    payload = dict(
        item={
            k: q[k]
            for k in (
                "id",
                "topic",
                "stem",
                "options",
                "explanation",
                "difficulty",
                "asset",
            )
            if k in q
        },
        was_correct=(r["choice"] == q["answer"]),
        choice=r["choice"],
        student_note=r["reason"],
        steps=t["steps"],
        used_hint=r["hint"],
        confidence=r["confidence"],
        elapsed=r["secs"],
    )
    if q.get("asset") and os.getenv("KONKOOR_COACH_VISION") == "1":
        from pathlib import Path

        img = library.Image.open(Path(__file__).with_name("cards") / q["asset"])
    else:
        img = None
    for attempt in range(2):
        try:
            if attempt:
                payload.pop("item", None)
                payload.update(
                    guide=q["explanation"],
                    steps=t["steps"][:1],
                    student_note=r["reason"][:300],
                )
            out = library.ask(prompt, payload, None if attempt else img)
            fields = ["evidence", "possible_error", "next_step"]
            if any(
                not isinstance(out.get(k), str)
                or not out[k].strip()
                or len(out[k]) > 1400
                for k in fields
            ):
                raise ValueError("format")
            data = dict(
                mode="short" if attempt else "full",
                source=q["source"],
                unverified=True,
                **{k: out[k] for k in fields},
            )
            with db(True) as c:
                c.execute(
                    "insert or replace into preferences values(?,?)",
                    (ident, json.dumps(data)),
                )
            return data
        except (ValueError, KeyError, TypeError, IndexError, httpx.HTTPError) as e:
            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code not in (
                400,
                413,
                422,
            ):
                break
            if isinstance(e, httpx.RequestError):
                break
    with db(True) as c:
        c.execute(
            "insert or replace into preferences values(?,?)",
            ("retry:" + model, str(time.time() + 90)),
        )
    return dict(local, provider="خروجی معتبر دریافت نشد؛ راهنمای ذخیره‌شده در دسترس است")
