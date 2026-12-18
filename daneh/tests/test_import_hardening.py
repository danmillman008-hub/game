import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from reportlab.pdfgen.canvas import Canvas

from konkoor import library as lib
from konkoor.cli import demo
from konkoor.store import Pack, db, home, publish


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.delenv("KONKOOR_MODEL", raising=False)
    demo()


def synthetic_item(page=1):
    with db() as c:
        item = json.loads(
            c.execute("select data from items where id='demo.q0'").fetchone()[0]
        )
    item.update(
        id=f"fresh{page}",
        stem=f"سؤال کاملاً ساختگی و تازه برای صفحه {page} آیا تأیید جداگانه لازم است؟",
        options=[
            f"گزینه ساختگی الف {page}",
            f"گزینه ساختگی ب {page}",
            f"گزینه ساختگی ج {page}",
            f"گزینه ساختگی د {page}",
        ],
        source=f"تست {page} از fixture مصنوعی",
        key_source="کلید fixture مصنوعی",
    )
    return item


def test_extracted_question_needs_dual_approval(monkeypatch):
    with db(True) as c:
        c.execute("insert into pages values ('b',1,'text',null,'متن مصنوعی',null)")
    monkeypatch.setattr(lib, "ask", lambda *args: dict(questions=[synthetic_item()]))

    draft, _ = lib.extract("b", 1, 1, "questions")
    question = draft["questions"][0]
    assert not question.reviewed
    assert not question.key_verified

    pack = Pack(reviewed=True, questions=[question])
    with pytest.raises(ValueError, match="تأیید"):
        publish(pack)
    question.reviewed = True
    with pytest.raises(ValueError, match="تأیید"):
        publish(pack)
    question.key_verified = True
    assert publish(pack)["questions"] == 1


def test_question_extraction_resumes_cached_pages(monkeypatch):
    with db(True) as c:
        c.execute("insert into pages values ('b',1,'text',null,'صفحه یک مصنوعی',null)")
        c.execute("insert into pages values ('b',2,'text',null,'صفحه دو مصنوعی',null)")
    calls = []

    def ask(prompt, data):
        page = data["start_page"]
        calls.append(page)
        if page == 2 and calls.count(2) == 1:
            raise ValueError("وقفهٔ مصنوعی ارائه‌دهنده")
        return dict(questions=[synthetic_item(page)])

    monkeypatch.setattr(lib, "ask", ask)
    with pytest.raises(ValueError, match="وقفه"):
        lib.extract("b", 1, 2, "questions")
    assert calls == [1, 2]

    draft, _ = lib.extract("b", 1, 2, "questions")
    assert calls == [1, 2, 2], "صفحهٔ موفق اول نباید دوباره ارسال شود"
    assert len(draft["questions"]) == 2
    assert all(not q.reviewed and not q.key_verified for q in draft["questions"])


def test_scan_resumes_after_ocr_failure(monkeypatch):
    path = home() / "resume.pdf"
    canvas = Canvas(str(path))
    canvas.drawString(60, 450, "discover chromosomes and genome " * 8)
    canvas.showPage()
    canvas.showPage()
    canvas.save()
    calls = 0

    def ocr(image):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("OCR مصنوعی موقتاً در دسترس نیست")
        return "متن اسکن مصنوعی بازیابی شده", 88

    monkeypatch.setattr(lib, "local_ocr", ocr)
    first = lib.scan(path)
    assert (first["processed"], first["skipped"], first["failed"]) == (1, 0, 1)
    second = lib.scan(path)
    assert (second["processed"], second["skipped"], second["failed"]) == (1, 1, 0)
    third = lib.scan(path)
    assert (third["processed"], third["skipped"], third["failed"]) == (0, 2, 0)
    assert lib.page_text(first["book"], 2)["body"].startswith("متن اسکن")


def test_scan_folder_continues_after_corrupt_pdf():
    folder = home() / "incoming"
    folder.mkdir()
    (folder / "a-corrupt.pdf").write_bytes(b"not a real pdf")
    canvas = Canvas(str(folder / "b-valid.pdf"))
    canvas.drawString(60, 450, "a valid synthetic page with enough words " * 5)
    canvas.save()

    env = dict(os.environ, KONKOOR_HOME=str(home()))
    result = subprocess.run(
        [sys.executable, "-m", "konkoor.cli", "scan-folder", str(folder)],
        cwd=Path(__file__).parents[1],
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 2  # the corrupt file is reported, not hidden
    lines = [
        json.loads(line)
        for line in result.stdout.splitlines()
        if line.startswith("{") and '"file"' in line
    ]
    assert len(lines) == 2
    assert any(line.get("processed") == 1 for line in lines)
    assert any(line.get("failed") == 1 for line in lines)


def test_long_draft_ids_do_not_collide():
    a = lib.draft_question_id("b" * 24, 1, "x" * 120 + "a")
    b = lib.draft_question_id("b" * 24, 1, "x" * 120 + "b")
    assert len(a) <= 96 and len(b) <= 96
    assert a != b
