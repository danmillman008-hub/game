import asyncio
from http.server import HTTPServer
import os
import sys
import threading

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from konkoor import library as lib
from konkoor import study as s
from konkoor import web
from konkoor.cli import demo
from konkoor.store import home


@pytest.fixture(autouse=True)
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("KONKOOR_HOME", str(tmp_path))
    monkeypatch.setenv("KONKOOR_MAZE", "0")
    monkeypatch.delenv("KONKOOR_PREVIEW", raising=False)
    monkeypatch.delenv("KONKOOR_COACH", raising=False)
    monkeypatch.delenv("KONKOOR_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("KONKOOR_MODEL", raising=False)
    demo()


def action(client, name, args=None):
    response = client.post(
        "/action",
        headers={"X-Konkoor": "1"},
        json={"action": name, "args": args or {}},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_http_and_real_stdio_mcp_share_cycle_and_coverage():
    server = HTTPServer(("127.0.0.1", 0), web.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{server.server_port}", timeout=10
        ) as client:
            page = client.get("/")
            assert page.status_code == 200
            assert 'dir="rtl"' in page.text
            initial = action(client, "state")
            assert initial["coverage"]["subjects"][0]["local_questions"] == 6
            assert initial["cycle"] is None
            created = action(
                client, "cycle_start", {"topic": "demo.cell", "path": "A"}
            )
            cid = created["cycle"]

        async def verify_mcp():
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "konkoor.cli", "serve"],
                env={
                    "KONKOOR_HOME": str(home()),
                    "KONKOOR_MAZE": "0",
                },
            )
            async with stdio_client(params) as (rx, tx), ClientSession(rx, tx) as client:
                await client.initialize()
                names = {tool.name for tool in (await client.list_tools()).tools}
                assert {
                    "coverage",
                    "cycle_start",
                    "cycle_status",
                    "cycle_advance",
                } <= names
                status = await client.call_tool("cycle_status", {"cycle": cid})
                assert not status.isError, status
                assert status.structuredContent["cycle"] == cid
                assert status.structuredContent["stage"] == "lesson"
                coverage = await client.call_tool("coverage", {})
                assert coverage.structuredContent["coverage_percent"] is None
                progress = await client.call_tool("progress", {})
                assert progress.structuredContent["cycle"]["cycle"] == cid

        asyncio.run(verify_mcp())
        with httpx.Client(
            base_url=f"http://127.0.0.1:{server.server_port}", timeout=10
        ) as client:
            reloaded = action(client, "cycle_status", {"cycle": cid})
            assert reloaded["cycle"] == cid
            assert reloaded["revision"] == created["revision"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_missing_coach_key_is_local_and_makes_no_network_request(monkeypatch):
    monkeypatch.setenv("KONKOOR_COACH", "1")
    status = web.coach_status()
    assert status["opted_in"] is True
    assert status["configured"] is False
    assert status["available"] is False

    def forbidden_network(*args, **kwargs):
        raise AssertionError("without a key no HTTP request is allowed")

    monkeypatch.setattr(lib.httpx, "post", forbidden_network)
    active = s.start("demo.cell")
    qid = active["questions"][0]["id"]
    s.answer(active["session"], qid, 1, 3)
    result = web.feedback(active["session"], qid)
    assert result["mode"] == "local"
    assert result["unverified"] is False
    assert "بدون درخواست شبکه" in result["provider"]
