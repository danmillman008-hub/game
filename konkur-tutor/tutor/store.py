"""Plain-file, inspectable storage. LearnHarness principle: learning records are
plain files you can open and read. JSON for state, JSONL for append-only logs."""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path


class Store:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.state = self.root / "state"
        self.state.mkdir(parents=True, exist_ok=True)
        self.content = self.root / "knowledge" / "konkur-tajrobi" / "content"
        self.raw = self.root / "knowledge" / "konkur-tajrobi" / "raw"
        self.content.mkdir(parents=True, exist_ok=True)
        self.raw.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # ── JSON state ──────────────────────────────────────────────
    def _p(self, name: str) -> Path:
        return self.state / name

    def load_json(self, name: str, default):
        p = self._p(name)
        if not p.exists():
            return default
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return default

    def save_json(self, name: str, obj) -> None:
        p = self._p(name)
        fd, tmp = tempfile.mkstemp(dir=str(self.state), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, p)

    # ── Append-only JSONL logs ──────────────────────────────────
    def append_jsonl(self, name: str, obj) -> None:
        with self._lock:
            with open(self._p(name), "a", encoding="utf-8") as f:
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    def read_jsonl(self, name: str) -> list[dict]:
        p = self._p(name)
        if not p.exists():
            return []
        out = []
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                pass
        return out

    # ── content / raw resource dirs ─────────────────────────────
    def save_raw(self, filename: str, text: str) -> Path:
        p = self.raw / filename
        p.write_text(text, encoding="utf-8")
        return p

    def save_content(self, filename: str, text: str) -> Path:
        p = self.content / filename
        p.write_text(text, encoding="utf-8")
        return p
