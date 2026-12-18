import pytest

from konkoor import study as s
from konkoor.cli import demo
from konkoor.store import db


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.delenv("KONKOOR_COACH", raising=False)
    demo()


def test_help_is_feedback_not_independent_mastery():
    active = s.start("demo.cell")
    qid = active["questions"][0]["id"]
    s.hint(active["session"])
    result = s.answer(active["session"], qid, 2, 3)

    assert result["independent"]["attempted"] == 0
    assert result["assisted"] == {
        "attempted": 1,
        "correct": 1,
        "wrong": 0,
        "accuracy": 1.0,
    }
    assert result["details"][0]["evidence_class"] == "assisted"
    assert s.dashboard()["evidence"] == 0
    with db() as c:
        assert s.mastery(c, "demo.cell")[1] == 0
        assert c.execute("select count(*) from reviews").fetchone()[0] == 1


def test_guess_is_separate_and_does_not_change_official_score():
    active = s.start("demo.cell")
    qid = active["questions"][0]["id"]
    result = s.answer(active["session"], qid, 2, 1)

    assert result["percent"] == 100
    assert result["independent"]["attempted"] == 0
    assert result["assisted"]["attempted"] == 0
    assert result["guesses"]["attempted"] == 1
    assert result["details"][0]["evidence_class"] == "guess"
    with db() as c:
        assert s.mastery(c, "demo.cell")[1] == 0


def test_independent_answer_has_separate_evidence():
    active = s.start("demo.cell")
    qid = active["questions"][0]["id"]
    result = s.answer(active["session"], qid, 2, 2)

    assert result["independent"]["attempted"] == 1
    assert result["independent"]["accuracy"] == 1.0
    assert result["assisted"]["attempted"] == 0
    assert result["details"][0]["evidence_class"] == "independent"
    assert s.dashboard()["evidence"] == 1
    with db() as c:
        assert s.mastery(c, "demo.cell")[1] == 1
