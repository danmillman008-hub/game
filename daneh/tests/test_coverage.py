import pytest

from konkoor import study as s
from konkoor.cli import demo
from konkoor.store import Pack, publish


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.setenv("KONKOOR_MAZE", "0")
    demo()


def by_subject(report, subject):
    return next(row for row in report["subjects"] if row["subject"] == subject)


def test_demo_coverage_is_counts_not_a_fabricated_percentage():
    report = s.coverage()
    assert report["data_class"] == "synthetic_demo"
    assert report["real_data_status"] == "BLOCKED_MISSING_REAL_DATA"
    assert report["coverage_percent"] is None
    biology = by_subject(report, "زیست")
    assert biology["local_topics"] == 3
    assert biology["local_questions"] == 6
    assert biology["coverage_percent"] is None
    for subject in ("شیمی", "فیزیک", "ریاضی"):
        row = by_subject(report, subject)
        assert row["local_topics"] == 0
        assert row["local_questions"] == 0
        assert row["status"] == "no_local_records"


def test_four_subject_counts_come_from_local_records():
    topics = []
    questions = []
    for index, subject in enumerate(("زیست", "شیمی", "فیزیک", "ریاضی"), 1):
        topic = f"fixture.{index}"
        topics.append(
            dict(
                id=topic,
                subject=subject,
                chapter="fixture مصنوعی",
                title=f"مبحث مصنوعی {subject}",
                steps=["گام ساختگی"],
                source="fixture مصنوعی",
            )
        )
        questions.append(
            dict(
                id=f"fixture.q{index}",
                topic=topic,
                difficulty=1,
                stem=f"سؤال ساختگی {subject} شماره {index}",
                options=["الف", "ب", "ج", "د"],
                answer=1,
                explanation="توضیح ساختگی",
                hint="راهنمای ساختگی",
                source="fixture مصنوعی",
                key_source="کلید ساختگی",
                reviewed=True,
                key_verified=True,
            )
        )
    publish(Pack(reviewed=True, topics=topics, questions=questions))

    report = s.coverage()
    for subject in ("زیست", "شیمی", "فیزیک", "ریاضی"):
        row = by_subject(report, subject)
        assert row["local_topics"] >= 1
        assert row["local_questions"] >= 1
        assert row["coverage_percent"] is None
    assert by_subject(report, "شیمی")["local_topics"] == 1
    assert by_subject(report, "فیزیک")["local_questions"] == 1
    assert by_subject(report, "ریاضی")["local_questions"] == 1
