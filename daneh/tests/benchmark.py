"""Reproducible throughput smoke test. Synthetic text only, no OCR or remote calls."""

import tempfile, os, time, statistics
from konkoor.store import Pack, publish, db, norm, home
from konkoor import study, library


def time_ms(f, n=20):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        f()
        times.append(round(1000 * (time.perf_counter() - start), 2))
    print("median, sample p95 (ms)", statistics.median(times), sorted(times)[18])


with tempfile.TemporaryDirectory() as tmp:
    os.environ["KONKOOR_HOME"] = tmp
    t = time.perf_counter()
    publish(
        Pack(
            reviewed=True,
            topics=[
                dict(
                    id=str(i),
                    subject="زیست",
                    chapter="آزمایش",
                    title=str(i),
                    steps=["آزمایشی"],
                    source="test",
                )
                for i in range(200)
            ],
        )
    )
    for j in range(100):
        publish(
            Pack(
                reviewed=True,
                questions=[
                    dict(
                        id=str(i),
                        topic=str(i % 200),
                        stem=f"نمونه سنجش ظرفیت {i}",
                        options=["الف", "ب", "ج", "د"],
                        answer=1,
                        difficulty=i // 200 % 5 + 1,
                        source="test",
                        key_source="test",
                        reviewed=True,
                        key_verified=True,
                        explanation="test",
                        hint="test",
                    )
                    for i in range(j * 1000, (j + 1) * 1000)
                ],
            )
        )
    print("100000 items seconds", round(time.perf_counter() - t, 2))
    t = time.perf_counter()
    with db(True) as c:
        c.execute("insert into books values('b','book','',10000)")
        for i in range(10000):
            text = (
                ("زیست شناسی یاخته و مباحث دیگر علوم تجربی کتاب درسی " * 40)
                + (" دنا " if i % 100 == 0 else "")
                + str(i)
            )
            row = c.execute(
                "insert into pages values('b',?,'text',null,?,null)", (i + 1, text)
            )
            c.execute(
                "insert into search(rowid,body) values(?,?)",
                (row.lastrowid, norm(text)),
            )
    print("10000 pages seconds", round(time.perf_counter() - t, 2))
    assert len(library.find("دنا")) == 5
    print("query")
    time_ms(lambda: library.find("دنا"))
    print("plan")
    time_ms(study.plan)

    def practice():
        a = study.start()
        study.answer(a["session"], a["questions"][0]["id"], 2)

    print("practice + answer")
    time_ms(practice)
    print("MB", round((home() / "study.sqlite").stat().st_size / 1e6, 1))
