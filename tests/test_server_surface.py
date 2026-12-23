"""The server offers what its documentation and pages say it offers. Offline."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client

from dreame_mcp import server
from dreame_mcp.agentic import dreame_agentic_workflow
from dreame_mcp.map_export import pixels_to_occupancy
from dreame_mcp.state import _state

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
GRID = {"data": [0, 100, -1, 0], "width": 2, "height": 2, "resolution": 0.05, "origin": (-6.6, -2.3, 0.0)}


class Fake:
    connected = True
    cloud_error = None
    password_rejected = False
    _did, _ip, _username = "1", None, "user"

    def local_miot_ready(self):
        return False

    def cloud_ready(self):
        return True

    async def get_status(self):
        return SimpleNamespace(
            error=None,
            state="sweeping",
            battery=61,
            cleaned_area=9.0,
            cleaning_time=780,
            is_charging=False,
            is_cleaning=True,
            fan_speed="strong",
            robot_error=None,
        )

    async def get_map(self, include_grid=False):
        return {"success": True, "raw_b64": "", **({"grid": GRID} if include_grid else {})}


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setitem(_state, "client", Fake())
    monkeypatch.setitem(_state, "configured", True)
    return TestClient(server.app)


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setitem(_state, "client", None)
    monkeypatch.setitem(_state, "configured", True)
    monkeypatch.setitem(
        _state, "connection", {"ip": "192.0.2.1", "cloud_error": "Dreame rejected the password", "did": "1"}
    )
    return TestClient(server.app)


async def test_mcp_is_served_over_http():
    """Both /mcp and the documented /sse answered 404."""
    import httpx

    async with server.mcp_app.lifespan(server.mcp_app):
        transport = httpx.ASGITransport(app=server.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:10894") as c:
            r = await c.post("/mcp", json=INITIALIZE, headers={"Accept": "application/json, text/event-stream"})
    assert r.status_code == 200
    assert "serverInfo" in r.text


async def test_diagnostics_lists_the_tools_that_exist(online):
    async with Client(server.mcp) as c:
        real = {t.name for t in await c.list_tools()}
    body = await asyncio.to_thread(lambda: online.get("/api/v1/diagnostics").json())
    assert {t["name"] for t in body["tools"]} == real
    assert body["tool_count"] == len(real)
    assert "clear_logs_api_logs_delete" not in real


def test_offline_diagnostics_report_the_error(offline):
    assert "password" in " ".join(offline.get("/api/v1/diagnostics").json()["errors"])


def test_offline_map_and_control_give_the_real_reason(offline):
    assert "rejected the password" in offline.get("/api/v1/map").json()["error"]
    assert "rejected the password" in offline.post("/api/v1/control/pause").json()["detail"]


def test_yaml_describes_the_real_map(online, offline):
    _state["client"] = Fake()
    assert "origin: [-6.6, -2.3, 0.0]" in online.get("/api/v1/map/yaml").text


def test_yaml_is_an_error_when_there_is_no_map(offline):
    assert offline.get("/api/v1/map/yaml").status_code == 502


def test_pgm_uses_the_grid(online):
    r = online.get("/api/v1/map/pgm")
    assert r.content == b"P5\n2 2\n255\n" + bytes([254, 0, 205, 254])


def test_pixels_become_occupancy_with_the_top_row_first():
    # pixels[x][y]: y grows upwards on the robot's map, a PGM starts at the top.
    pixels = [[1, 255], [0, 254]]
    assert pixels_to_occupancy(pixels, 2, 2) == [100, 0, 0, -1]


@pytest.mark.parametrize("route", ["/api/v1/shutdown", "/api/v1/connection", "/api/v1/connection/reconnect"])
def test_other_sites_cannot_change_or_stop_the_server(online, route):
    r = online.post(route, headers={"Origin": "https://other.example"}, json={})
    assert r.status_code == 403


def test_chat_passes_the_live_status_and_the_system_prompt(online, monkeypatch):
    seen = {}

    async def fake_generate(model, prompt, system):
        seen.update(model=model, prompt=prompt, system=system)
        return "ok"

    monkeypatch.setattr(server, "_ollama_generate", fake_generate)
    r = online.post("/api/llm/chat", json={"prompt": "battery?", "model": "m", "system": "Be concise."})
    assert r.json() == {"response": "ok"}
    assert "Be concise." in seen["system"]
    assert "61" in seen["system"]


def test_chat_passes_on_the_reason_ollama_gives(online, monkeypatch):
    import httpx

    real_client = httpx.AsyncClient

    def fake_client(**kwargs):
        answer = httpx.MockTransport(lambda request: httpx.Response(500, json={"error": "out of memory"}))
        return real_client(transport=answer, **kwargs)

    monkeypatch.setattr(server.httpx, "AsyncClient", fake_client)
    reply = TestClient(server.app).post("/api/llm/chat", json={"prompt": "hi", "model": "big"}).json()
    assert reply == {"error": "Ollama could not run big: out of memory"}


async def test_the_agentic_workflow_can_really_act():
    """It used to sample without tools, so the model could only claim to have acted."""
    seen = {}

    class Ctx:
        async def sample(self, prompt, tools=None, **_):
            seen["tools"] = [t.__name__ for t in tools or []]
            return SimpleNamespace(text="done")

    assert await dreame_agentic_workflow("check the battery", Ctx()) == "done"
    assert seen["tools"] == ["robot"]


async def test_reconnect_leaves_a_rejected_password_alone(monkeypatch):
    monkeypatch.setitem(_state, "configured", True)
    monkeypatch.setitem(_state, "client", None)
    monkeypatch.setitem(_state, "password_rejected", True)
    assert server._should_reconnect() is False
    monkeypatch.setitem(_state, "password_rejected", False)
    assert server._should_reconnect() is True
    monkeypatch.setitem(_state, "client", Fake())
    assert server._should_reconnect() is False
