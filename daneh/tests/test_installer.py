from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from konkoor import web


def test_source_only_normal_install_is_blocked_before_writes(tmp_path):
    root = Path(__file__).parents[1]
    shutil.copy(root / "install.py", tmp_path / "install.py")
    result = subprocess.run(
        [sys.executable, str(tmp_path / "install.py")],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert "BLOCKED" in result.stderr
    assert not (tmp_path / ".venv").exists()
    assert not (tmp_path / ".uv-tool").exists()
    assert not (tmp_path / "my-data").exists()


def test_nonlocal_web_requires_explicit_preview(monkeypatch):
    monkeypatch.delenv("KONKOOR_PREVIEW", raising=False)

    class ForbiddenServer:
        def __init__(self, *args):
            raise AssertionError("server must not bind without preview consent")

    monkeypatch.setattr(web, "HTTPServer", ForbiddenServer)
    with pytest.raises(ValueError, match="PREVIEW"):
        web.run(port=0, host="0.0.0.0")
