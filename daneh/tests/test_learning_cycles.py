from datetime import datetime, timedelta, timezone
import json

import pytest

from konkoor import cycles, pathway, policy
from konkoor import study as s
from konkoor.cli import demo
from konkoor.store import Pack, db, publish


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.setenv("KONKOOR_MAZE", "0")
    demo()


def complete_lesson(topic, again=False):
    guide = pathway.guided(topic, "open")
    if again:
        guide = pathway.guided(topic, "again", expected=guide["revision"])
    while guide["state"] == "read":
        guide = pathway.guided(topic, "next", expected=guide["revision"])
    assert guide["state"] == "complete", guide
    return guide


def add_third_cell_question():
    publish(
        Pack(
            reviewed=True,
            questions=[
                dict(
                    id="fixture.cell.q2",
                    topic="demo.cell",
                    difficulty=1,
                    stem="سؤال سوم کاملاً ساختگی برای تلاش مستقل متفاوت",
                    options=["گزینه الف", "گزینه ب", "گزینه ج", "گزینه د"],
                    answer=2,
                    explanation="توضیح ساختگی",
                    hint="راهنمای ساختگی",
                    source="fixture مصنوعی",
                    key_source="کلید ساختگی",
                    reviewed=True,
                    key_verified=True,
                )
            ],
        )
    )


def test_cycle_A_lesson_practice_exam_without_diagnostic():
    cycle = cycles.start("demo.cell", "A")
    cid = cycle["cycle"]
    assert cycle["stage"] == "lesson"
    assert cycle["next_action"] == "guided_lesson"

    complete_lesson("demo.cell")
    cycle = cycles.advance(cid, "lesson_done", expected=cycle["revision"])
    assert cycle["stage"] == "practice"
    active = cycle["session_state"]
    assert active["mode"] == "practice"
    qid = active["questions"][0]["id"]
    s.answer(active["session"], qid, 2, 3)

    # A new status call uses a new SQLite connection, as after a UI reload.
    cycle = cycles.status(cid)
    assert cycle["session_closed"] is True
    cycle = cycles.advance(cid, "practice_done", expected=cycle["revision"])
    assert cycle["stage"] == "assessment"
    assert cycle["assessment_kind"] == "exam"
    assert cycle["session_state"]["mode"] == "exam"
    assert cycle["diagnostic_qid"] is None
    s.close(cycle["session"])

    cycle = cycles.status(cid)
    cycle = cycles.advance(cid, "assessment_done", expected=cycle["revision"])
    assert cycle["stage"] == "complete"
    assert cycle["next_action"] == "complete"
    with db() as c:
        data = json.loads(c.execute("select data from cycles where id=?", (cid,)).fetchone()[0])
    assert "diagnostic_report" not in data
    assert data["assessment_report"]["mode"] == "exam"


def test_cycle_B_diagnostic_repair_and_different_independent_question():
    cycle = cycles.start("demo.cell", "B")
    cid = cycle["cycle"]
    active = cycle["session_state"]
    assert active["mode"] == "diagnostic"
    assert cycle["stage"] == "diagnostic"
    diagnostic_qid = active["questions"][0]["id"]
    assert "answer" not in str(active)
    with pytest.raises(ValueError):
        s.hint(active["session"])
    s.answer(active["session"], diagnostic_qid, 1, 3)

    cycle = cycles.advance(cid, "diagnostic_done", expected=cycle["revision"])
    assert cycle["stage"] == "repair"
    assert cycle["diagnostic_qid"] == diagnostic_qid
    assert len(cycle["weakness"]) == 1
    with pytest.raises(ValueError, match="درس|مرور"):
        cycles.advance(cid, "repair_done", expected=cycle["revision"])

    complete_lesson("demo.cell", again=True)
    cycle = cycles.status(cid)  # reload before starting the independent check
    cycle = cycles.advance(cid, "repair_done", expected=cycle["revision"])
    assert cycle["stage"] == "assessment"
    assert cycle["assessment_kind"] == "independent"
    independent = cycle["session_state"]
    assert independent["mode"] == "diagnostic"
    independent_qid = independent["questions"][0]["id"]
    assert independent_qid != diagnostic_qid
    assert "answer" not in str(independent)
    with pytest.raises(ValueError):
        s.hint(independent["session"])
    result = s.answer(independent["session"], independent_qid, 3, 3)
    assert result["independent"]["attempted"] == 1

    cycle = cycles.status(cid)
    cycle = cycles.advance(cid, "assessment_done", expected=cycle["revision"])
    assert cycle["stage"] == "complete"
    assert cycle["excluded_qids"] == [diagnostic_qid, independent_qid]
    assert cycle["session_state"]["details"][0]["id"] == independent_qid


def test_guess_in_independent_check_requires_a_new_different_question():
    add_third_cell_question()
    cycle = cycles.start("demo.cell", "B")
    cid = cycle["cycle"]
    first = cycle["session_state"]["questions"][0]["id"]
    s.answer(cycle["session"], first, 1, 3)
    cycle = cycles.advance(cid, "diagnostic_done", expected=cycle["revision"])
    complete_lesson("demo.cell", again=True)
    cycle = cycles.advance(cid, "repair_done", expected=cycle["revision"])

    second = cycle["session_state"]["questions"][0]["id"]
    # Confidence 1 is a guess, not independent evidence, whatever the key is.
    s.answer(cycle["session"], second, 2, 1)
    cycle = cycles.status(cid)
    cycle = cycles.advance(cid, "assessment_done", expected=cycle["revision"])
    assert cycle["retry_required"] is True
    assert cycle["next_action"] == "retry_assessment"

    cycle = cycles.advance(cid, "retry_assessment", expected=cycle["revision"])
    third = cycle["session_state"]["questions"][0]["id"]
    assert third not in (first, second)
    assert cycle["retry_required"] is False


def test_fsrs_due_selection_uses_controlled_clock(monkeypatch):
    start = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(s, "now", lambda: start)
    active = s.start("demo.cell", diagnostic=True)
    qid = active["questions"][0]["id"]
    s.answer(active["session"], qid, 1, 3)
    with db() as c:
        due = c.execute("select due from reviews where q=?", (qid,)).fetchone()[0]
    assert start.timestamp() < due < (start + timedelta(days=1)).timestamp()

    def selection_at(stamp):
        monkeypatch.setattr(
            s, "now", lambda: datetime.fromtimestamp(stamp, timezone.utc)
        )
        with db() as c:
            _, nodes = s.priorities(c)
            node = next(n for n in nodes if n["id"] == "demo.cell")
            return policy.pick(c, node, 1, False, stamp)[0]

    before = selection_at(due - 1)
    assert before[0][0] != qid
    at_due = selection_at(due)
    assert at_due[0][0] == qid
    assert at_due[0][3] is True

    complete_lesson("demo.cell")
    suggestion = pathway.suggest("demo.cell")
    assert suggestion["review"] is True
    assert suggestion["next_id"] == qid
    assert suggestion["action"] == "repair"  # repair precedes the due retry
