import json, asyncio, sys
from datetime import timedelta
from pathlib import Path
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from reportlab.pdfgen.canvas import Canvas
from konkoor import study as s, library as lib
from konkoor.store import db, Pack, iso, publish, home
from konkoor.maze import calendar
from konkoor.cli import demo
from konkoor.server import page_image


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.delenv("KONKOOR_COACH", raising=False)
    demo()


def test_duplicate_and_feedback():
    demo()
    a = s.start()
    assert "answer" not in str(a)
    q = a["questions"][0]
    assert q["difficulty"] == 1
    with pytest.raises(ValueError):
        s.start()
    assert s.resume(a["session"]) == a
    b = s.answer(a["session"], q["id"], 2, 3, 15)
    assert b["percent"] == 100
    assert s.answer(a["session"], q["id"], 1) == b
    assert s.dashboard()["today"] == 1
    assert s.dashboard()["xp"] == b["xp"]
    with db() as c:
        assert c.execute("select count(*) from reviews").fetchone()[0] == 1


def test_exam():
    a = s.start(count=7, seconds=20)
    sid = a["session"]
    assert len(a["questions"]) == 6
    with pytest.raises(ValueError):
        s.hint(sid)
    x = s.answer(sid, "demo.q0", 1)
    assert "answer" not in str(x)
    s.answer(sid, "demo.q0", 2)
    s.answer(sid, "demo.q1", 1)
    assert s.dashboard()["evidence"] == 0
    r = s.close(sid)
    assert (r["wrong"], r["correct"], r["blank"], r["percent"]) == (1, 1, 4, 11.11)


def test_timeout(monkeypatch):
    a = s.start(seconds=1)
    tm = s.now()
    monkeypatch.setattr(s, "now", lambda: tm + timedelta(seconds=2))
    assert s.answer(a["session"], a["questions"][0]["id"], 2)["blank"] == 1


def test_lesson_and_hints():
    assert s.lesson("demo.cell")["step"] == 1
    assert s.lesson("demo.cell", True)["step"] == 2
    assert s.dashboard()["evidence"] == 0
    a = s.start("demo.cell")
    s.hint(a["session"])
    assert s.answer(a["session"], "demo.q0", 2)["xp"] == 2
    with db() as c:
        assert s.mastery(c, "demo.cell")[0] < 0.5


def test_error_adaptation():
    a = s.start()
    s.answer(a["session"], "demo.q0", 1, 3)
    assert s.dashboard()["high_confidence_misses"] == 1
    with db() as c:
        assert s.mastery(c, "demo.cell")[0] < 0.28
    b = s.start()
    assert b["questions"][0]["id"] == "demo.q1"


def test_due(monkeypatch):
    a = s.start()
    s.answer(a["session"], "demo.q0", 1, 3)
    tm = s.now()
    monkeypatch.setattr(s, "now", lambda: tm + timedelta(days=1))
    assert s.start()["questions"][0]["id"] == "demo.q0"


def test_schedule():
    assert iso("۱۴۰۵/۰۹/۲۷") == "2026-12-18"
    assert len(calendar()) == 19
    assert all(x["day"] < y["day"] for x, y in zip(calendar(), calendar()[1:]))
    publish(
        Pack(
            reviewed=True,
            exams=[
                dict(
                    name="آزمون",
                    date="1500-01-01",
                    source="نمونه",
                    weights={"demo.transfer": 3},
                )
            ],
        )
    )
    p = s.plan(22)
    assert sum(t["minutes"] for t in p["tasks"]) <= 22
    assert p["tasks"][0]["topic"] == "demo.cell"
    assert s.start(seconds=90, exam_scope=True)["questions"][0]["id"] == "demo.q4"


def test_cycle_and_rollback():
    def t(k, r):
        return dict(
            id=k,
            subject="a",
            chapter="a",
            title="a",
            steps=["a"],
            source="b",
            requires=[r],
        )

    with pytest.raises(ValueError):
        publish(Pack(reviewed=True, topics=[t("a", "b"), t("b", "a")]))
    assert len(s.dashboard()["nodes"]) == 3


def test_conflict():
    p = Pack.model_validate_json(
        (Path(__file__).parents[1] / "konkoor/demo.json").read_text(encoding="utf8")
    )
    p.questions[0].answer = 1
    with pytest.raises(ValueError):
        publish(p)
    p.reviewed = False
    with pytest.raises(ValueError):
        publish(p)


def test_pdf():
    path = home() / "two.pdf"
    c = Canvas(str(path))
    for i in range(2):
        c.drawString(
            60, 450, "discover chromosomes and the genome in this chapter " + str(i)
        )
        c.showPage()
    c.save()
    a = lib.scan(path, end=1)
    assert a["processed"] == 1
    assert lib.scan(path)["skipped"] == 1
    assert len(lib.find("genome")) == 2
    assert lib.scan(path, retry=True)["processed"] == 2
    assert len(lib.find('"genome"')) == 2
    assert lib.page_text(a["book"], 2)["body"].endswith("1")
    assert page_image(a["book"], 1)


def test_farsi():
    assert lib.norm("يادگيري ۱۲۳") == lib.norm("یادگیری ١٢٣")


def test_model(monkeypatch):
    import httpx

    monkeypatch.setenv("KONKOOR_MODEL", "model-test")
    monkeypatch.setenv("KONKOOR_API_KEY", "dummy")

    def mock(url, **kwargs):
        assert url.endswith("/chat/completions")
        assert kwargs["json"]["model"] == "model-test"
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                dict(evidence="x", possible_error="y", next_step="z")
                            )
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(lib.httpx, "post", mock)
    a = s.start()
    sid = a["session"]
    with pytest.raises(ValueError):
        s.coach(sid, "demo.q0")
    s.answer(sid, "demo.q0", 1)
    assert s.coach(sid, "demo.q0")["next_step"] == "z"


def test_extraction(monkeypatch):
    with db(True) as c:
        c.execute("insert into pages values ('b',1,'text',null,'input',null)")
        item = json.loads(c.execute("select data from items limit 1").fetchone()[0])
    monkeypatch.setattr(lib, "ask", lambda *args: dict(questions=[item]))
    draft, _ = lib.extract("b", 1, 1, "questions")
    assert not draft["reviewed"]
    assert draft["questions"][0].source.startswith("b p.1")


def test_stdio():
    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "konkoor.cli", "serve"],
            env={"KONKOOR_HOME": str(home())},
        )
        async with stdio_client(params) as (rx, tx), ClientSession(rx, tx) as client:
            await client.initialize()
            names = {t.name for t in (await client.list_tools()).tools}
            assert {
                "progress",
                "practice",
                "submit",
                "teach",
                "start_exam",
                "page_image",
            } <= names
            a = await client.call_tool("practice", {})
            assert not a.isError, a
            q = a.structuredContent
            b = await client.call_tool(
                "submit",
                {"session": q["session"], "qid": q["questions"][0]["id"], "choice": 2},
            )
            assert b.structuredContent["percent"] == 100

    asyncio.run(run())


def test_inbox_and_classify():
    from konkoor.server import inbox_path, classify

    with pytest.raises(ValueError):
        inbox_path("../study.sqlite")
    assert classify("پوشینه")[0]["id"] == "demo.coat"


def test_correct():
    with db(True) as c:
        c.execute("insert into books values('b','sample','',1)")
        c.execute("insert into pages values('b',1,'ocr',45,'old',null)")
    assert lib.inspect_queue("b")
    lib.correct("b", 1, "دگره‌ها")
    assert lib.find("دگره")[0]["p"] == 1
    assert not lib.inspect_queue("b")


def test_missing_key_and_separate_book(monkeypatch):
    with db(True) as c:
        c.execute("insert into pages values('q',1,'text',null,'text',null)")
        c.execute("insert into pages values('keys',1,'text',null,'verified key',null)")
        item = json.loads(c.execute("select data from items limit 1").fetchone()[0])
    with pytest.raises(ValueError):
        lib.extract("q", 1, 1, "questions", 3, key_book="keys")

    def api(prompt, data):
        assert data["pages"]["answer_key"] == "verified key"
        return dict(questions=[item])

    monkeypatch.setattr(lib, "ask", api)
    obj, w = lib.extract("q", 1, 1, "questions", 1, key_book="keys")
    assert w and obj["questions"][0].key_source.startswith("keys")
