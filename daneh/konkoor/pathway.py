"""Small, authored retrieval checks are formative and never affect exam marks."""

import json
from pathlib import Path
from .store import db, now, read
from . import study, policy

CHECKS = {
    "chem11.earth": (
        "در نمودار انباشته مرزهای یک لایه ۱۵ و ۵۰ هستند. مقدار خود لایه را انتخاب کن.",
        ["۵۰", "۳۵", "۶۵"],
        2,
        "ارتفاع لایه فاصلهٔ بین دو مرز است. از ۵۰ مقدار ۱۵ را کم کن.",
    ),
    "chem11.pattern": (
        "برای تعیین ستون عناصر اصلی، کدام سرنخ بهتر است؟",
        ["تعداد لایه‌ها", "رنگ سطح", "آرایش لایهٔ ظرفیت"],
        3,
        "تعداد لایه‌ها نشانی دوره است. برای شباهت شیمیایی عناصر اصلی به لایهٔ ظرفیت نگاه کن.",
    ),
    "chem11.carbon": (
        "کدام دو عضو گروه ۱۴ در دستهٔ شبه‌فلزها قرار می‌گیرند؟",
        ["Si و Ge", "C و Si", "Sn و Pb"],
        1,
        "در فهرست گروه ۱۴ از بالا، دو عضو پس از کربن شبه‌فلز هستند.",
    ),
    "chem11.period": (
        "بین سدیم و منیزیم، کدام اتم آسان‌تر الکترون از دست می‌دهد؟",
        ["منیزیم", "سدیم"],
        2,
        "سدیم در سمت چپ منیزیم است. گرفتن اولین الکترون از سدیم انرژی کمتری می‌خواهد.",
    ),
    "chem11.combine": (
        "آرایش انتهایی ۳s² ۳p² به کدام جا می‌رسد؟",
        ["دورهٔ ۲، گروه ۱۴", "دورهٔ ۳، گروه ۴", "دورهٔ ۳، گروه ۱۴"],
        3,
        "بزرگ‌ترین عدد لایه ۳ است. در بلوک p چهار الکترون ظرفیتی متناظر گروه ۱۴ است.",
    ),
    "z12.rh": (
        "دو والد Rh مثبت فرزند Rh منفی دارند. در مدل ساده، کدام حالت ممکن است؟",
        ["هر دو Dd", "یکی DD", "هر دو DD"],
        1,
        "فرزند dd از هر والد یک d می‌گیرد. هر دو والد مثبت نیز باید یک D داشته باشند.",
    ),
    "z12.abo": (
        "در گروه خونی AB، اثر کدام دگره روی گویچه دیده می‌شود؟",
        ["فقط A", "هر دو", "فقط B"],
        2,
        "دو نوع کربوهیدرات با اثر دو آنزیم ساخته می‌شوند.",
    ),
    "z12.x": (
        "در مدل XX و XY، پسر فامتن X را از چه کسی می‌گیرد؟",
        ["پدر", "مادر"],
        2,
        "پدر در این مدل به پسر Y می‌دهد.",
    ),
    "z12.traits": (
        "کدام ویژگی معمولاً با یک بازه از مقدارها توصیف می‌شود؟",
        ["گروه خونی ABO", "Rh", "قد"],
        3,
        "قد را اندازه می‌گیریم و مقادیر میانی هم داریم.",
    ),
    "z12.mutation": (
        "کدام تغییر در ناحیهٔ رمزکننده می‌تواند چارچوب خواندن را جابه‌جا کند؟",
        ["حذف یک نوکلئوتید", "جانشینی یک نوکلئوتید"],
        1,
        "حذف یک واحد، گروه‌بندی سه‌تایی بعد از آن را تغییر می‌دهد.",
    ),
    "z12.population": (
        "تغییر تصادفی فراوانی دگره‌ها در اثر نمونه‌گیری چه نام دارد؟",
        ["انتخاب طبیعی", "رانش دگره‌ای"],
        2,
        "در رانش، بقا یا زادآوری بیشترِ ناشی از یک صفت شرط نیست.",
    ),
    "cell": (
        "آیا نبود هستهٔ غشادار به معنی نبود دناست؟",
        ["بله", "خیر"],
        2,
        "باکتری دنا دارد و هستهٔ غشادار ندارد.",
    ),
    "coat": (
        "پس از تزریق باکتری پوشینه‌دار کشته‌شده به تنهایی چه شد؟",
        ["موش زنده ماند", "موش مرد"],
        1,
        "باکتری با گرما کشته شده بود. وجود پوشینه به تنهایی کافی نبود.",
    ),
    "transfer": (
        "کدام ادعا از داده‌های گریفیت فراتر است؟",
        ["تغییر ویژگی باکتری", "شناسایی شیمیایی عامل انتقال"],
        2,
        "گریفیت انتقال صفت را دید، ماهیت مولکول را تعیین نکرد.",
    ),
}


def check_for(topic, t):
    if (
        topic.startswith("chem11.")
        and "مبتکران" in t["source"]
        or topic.startswith("z12.")
        and "C112216" in t["source"]
        or topic in ("cell", "coat", "transfer")
        and "خیلی سبز" in t["source"]
    ):
        return CHECKS.get(topic)


def guided(topic, action="open", expected=None, choice=None):
    with db(True) as c:
        t = read(c, "topics")[topic]
        m, n, i = study.mastery(c, topic)
        steps = t["steps"]
        total = len(steps)
        check = check_for(topic, t)
        row = c.execute(
            "select passed,tries from checks where topic=?", (topic,)
        ).fetchone()
        passed, tries = row or (0, 0)

        def phase():
            if i < total:
                return "read"
            if check and not passed:
                return "retrieve"
            return "complete"

        rev = f"{i}.{tries}.{passed}"
        if action != "open" and expected != rev:
            raise ValueError("این گام تغییر کرده است. دوباره بازش کن.")
        note = None
        if action == "next" and phase() == "read":
            i += 1
            c.execute("insert or replace into skills values(?,?,?,?)", (topic, m, n, i))
        elif action == "respond" and phase() == "retrieve":
            if choice not in range(1, len(check[1]) + 1):
                raise ValueError("یک گزینه انتخاب کن")
            passed = int(choice == check[2])
            tries += 1
            note = check[3]
            if not passed:
                i = max(0, total - 2)
            c.execute(
                "insert or replace into checks values(?,?,?,?)",
                (topic, passed, tries, now().timestamp()),
            )
            c.execute("insert or replace into skills values(?,?,?,?)", (topic, m, n, i))
        elif action == "again":
            i = passed = 0
            tries += 1
            c.execute("insert or replace into skills values(?,?,?,0)", (topic, m, n))
            c.execute(
                "insert or replace into checks values(?,0,?,?)",
                (topic, tries, now().timestamp()),
            )
        elif action != "open":
            raise ValueError("این عملیات برای گام فعلی مجاز نیست")
        state = phase()
        result = dict(
            topic=topic,
            title=t["title"],
            source=t["source"],
            state=state,
            revision=f"{i}.{tries}.{passed}",
            step=min(i + 1, total),
            total=total,
            role=(
                "هدف"
                if i == 0
                else "مثال"
                if i == 1
                else "دام تستی"
                if i == total - 1
                else "روش حل"
            )
            if state == "read"
            else "بازیابی"
            if state == "retrieve"
            else "پایان درس",
            text=steps[i]
            if state == "read"
            else check[0]
            if state == "retrieve"
            else "درس تمام شد. نتیجهٔ این گام در نمرهٔ آزمون محاسبه نمی‌شود.",
            options=check[1] if state == "retrieve" else [],
            feedback=note,
            passed=bool(passed),
        )
        return result


def suggest(topic=None):
    with db() as c:
        _, nodes = study.priorities(c)
        if not nodes:
            raise ValueError("درس ثبت نشده است")
        if topic is not None:
            node = next((n for n in nodes if n["id"] == topic), None)
        else:
            node = next(
                (
                    n
                    for n in nodes
                    if not n["needs"]
                    and (
                        n["pending"]
                        or n["available"]
                        or (n["questions"] >= 15 and policy.batch(c, n)["speed_factor"])
                    )
                ),
                nodes[0],
            )
        if not node:
            raise ValueError("مبحث پیدا نشد")
        block = policy.batch(c, node)
        why = policy.describe(c, node)
        if node["needs"]:
            action = "prerequisite"
        elif node["pending"]:
            action = "guided"
        elif why["repair"] and why["next_id"]:
            last = policy.recent(c, node["id"], 1)[0]
            checked = c.execute(
                "select stamp from checks where topic=? and passed=1", (node["id"],)
            ).fetchone()
            action = "practice" if checked and checked[0] > last["stamp"] else "repair"
            if action == "practice":
                why["why"] = "مثال را مرور کردی. حالا بدون کمک یک تست دیگر را حل کن."
        elif block["speed_factor"] and block["count"] >= 15:
            action = "timed"
        elif why["next_id"]:
            action = "practice"
        else:
            action = "no_fresh_item"
        return dict(action=action, block=block, **why)


def timed(topic):
    s = suggest(topic)
    if s["action"] != "timed":
        raise ValueError(
            "برای آزمون مرحله‌ای، تسلط و ۱۵ تست لازم است. آزمون آزاد همچنان در دسترس است."
        )
    return study.start(
        topic, count=s["block"]["count"], factor=s["block"]["speed_factor"]
    )


def image_path(sid, qid):
    with db() as c:
        r = c.execute(
            "select data from turns join items on q=items.id where s=? and q=?",
            (sid, qid),
        ).fetchone()
        if not r:
            raise ValueError("این تست در جلسه نیست")
        asset = json.loads(r[0]).get("asset")
        if not asset or Path(asset).name != asset:
            raise ValueError("این تست تصویر ندارد")
        return Path(__file__).with_name("cards") / asset


def mistakes(limit=10):
    with db() as c:
        rows = c.execute(
            """select q,s,choice,confidence,error,secs,stamp,topic,json_extract(data,'$.source') source,
        json_extract(data,'$.explanation') guidance from turns t join items i on i.id=q
        where stamp is not null and error!='' and not exists
        (select 1 from turns newer where newer.q=t.q and newer.stamp>t.stamp)
        order by (confidence=3 and choice!=json_extract(data,'$.answer')) desc,stamp desc limit ?""",
            (min(50, max(1, limit)),),
        )
        return [dict(x) for x in rows]
