import pytest

from konkoor import cycles, pathway
from konkoor import study as s
from konkoor.cli import demo
from konkoor.store import db


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.setenv("KONKOOR_MAZE", "0")
    demo()


def test_cycle_cannot_bypass_prerequisite():
    with pytest.raises(ValueError, match="پیش‌نیاز"):
        cycles.start("demo.transfer", "A")
    with db() as c:
        assert c.execute("select count(*) from cycles").fetchone()[0] == 0


def test_next_move_exposes_prerequisite():
    suggestion = pathway.suggest("demo.transfer")
    assert suggestion["action"] == "prerequisite"
    assert "demo.coat" in suggestion["needs"]


def test_maze_weight_reaches_next_move_and_daily_plan(monkeypatch):
    monkeypatch.setenv("KONKOOR_MAZE", "1")
    day = s.today().isoformat()
    monkeypatch.setattr(
        s,
        "upcoming",
        lambda: {
            "stage": 1,
            "day": day,
            "date": "1405/۰۹/۲۷",
            "scope": {"زیست": "fixture مصنوعی"},
        },
    )
    suggestion = pathway.suggest("demo.cell")
    assert suggestion["exam_weight"] == 1
    plan = s.plan(30)
    assert plan["exam"]["name"] == "ماز تجربی"
    assert plan["matched_topics"] == 3
    assert any(task["in_exam"] for task in plan["tasks"])
