#!/usr/bin/env python3
"""Dreame D20 Pro Plus MCP Server — FastMCP 3.1, DreameHome cloud, sampling, agentic workflow."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import signal
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastmcp import FastMCP
from fastmcp import __version__ as fastmcp_version
from fastmcp.server.server import ToolResult  # type: ignore[attr-defined]

from .activity_log import ActivityLog, create_log_router, install_log_handler
from .agentic import dreame_agentic_workflow
from .client import DreameHomeClient, client_from_env
from .paths import env_file
from .portmanteau import (
    _format_status_md,
    dreame_tool,
    execute_control_data,
    fetch_map_data,
    fetch_status_data,
    offline_reasons,
)
from .request_log import install_request_log
from .state import _state

if TYPE_CHECKING:
    from prefab_ui import PrefabApp  # type: ignore[attr-defined]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("dreame-mcp")
_started = time.monotonic()


def _mode(client) -> str:
    """The paths that work right now: hybrid/local/cloud, else unconfigured/offline."""
    if client:
        local, cloud = client.local_miot_ready(), client.cloud_ready()
        if local or cloud:
            return "hybrid" if (local and cloud) else ("local" if local else "cloud")
        return "offline"
    return "unconfigured" if not _state.get("configured", False) else "offline"


def _connection_snapshot(client) -> dict:
    """Startup snapshot so status stays honest when connect fails."""
    if client is None:
        return {"configured": False, "ip": None, "did": None, "has_cloud_creds": False, "cloud_error": None}
    return {
        "configured": True,
        "ip": client._ip,
        "did": client._did,
        "has_cloud_creds": bool(client._username and client._password),
        "cloud_error": client.cloud_error,
    }


def _read_env_file(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines(keepends=True)
    except OSError:
        return []


def update_dotenv(values: dict[str, str], path: Path | None = None) -> Path:
    """Merge keys into the .env (atomic write, .bak backup).

    Only keys present in `values` are touched; comments, blank lines and all
    other entries are preserved. Missing keys are appended.
    """
    target = path or env_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = _read_env_file(target)
    if target.is_file():
        backup = target.with_name(f"{target.name}.{datetime.now():%Y%m%d_%H%M%S}.bak")
        try:
            backup.write_bytes(target.read_bytes())
        except OSError:
            logger.warning("Could not back up %s before .env update", target)
    pending = dict(values)
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in pending:
                out.append(f"{key}={pending.pop(key)}\n")
                continue
        out.append(line)
    for key, value in pending.items():
        if not out or not out[-1].endswith("\n"):
            out.append("\n")
        out.append(f"{key}={value}\n")
    tmp = target.with_suffix(".tmp")
    tmp.write_text("".join(out), encoding="utf-8")
    tmp.replace(target)
    return target


_establish_lock = asyncio.Lock()


async def _establish(client):
    """Replace the live client with this one and record the outcome in _state.

    Shared by startup, the Settings endpoints and the reconnect loop.
    """
    async with _establish_lock:
        await _teardown()
        _state["client"] = None
        _state["configured"] = client is not None
        _state["password_rejected"] = False
        if client is None:
            _state["connection"] = _connection_snapshot(None)
            _state["startup_error"] = "No credentials (DREAME_IP/TOKEN or USER/PWD) - not configured"
            return
        ok = await client.connect()
        _state["connection"] = _connection_snapshot(client)
        if ok:
            _state["client"] = client
            _state["startup_error"] = None
            logger.info("Dreame client connected [%s] (DID=%s)", _mode(client), client._did)
        else:
            _state["password_rejected"] = client.password_rejected
            _state["startup_error"] = " | ".join(offline_reasons())
            client.disconnect()
            logger.warning("Dreame connect failed (%s)", _state["startup_error"])


RECONNECT_FIRST_WAIT = 30
RECONNECT_MAX_WAIT = 900


def _should_reconnect() -> bool:
    """True when another try can help. A rejected password needs a person: each
    further try would use up one of the few Dreame allows before a lockout."""
    if not _state.get("configured", False) or _state.get("password_rejected", False):
        return False
    client = _state.get("client")
    return client is None or not client.connected


async def _keep_connected() -> None:
    """Reconnect after the cloud or the network was away. One failed try at
    startup used to leave the server offline until somebody restarted it."""
    wait = RECONNECT_FIRST_WAIT
    while True:
        await asyncio.sleep(wait)
        if _establish_lock.locked() or not _should_reconnect():
            wait = RECONNECT_FIRST_WAIT
            continue
        logger.info("Dreame connection is down, reconnecting")
        try:
            await _establish(client_from_env())
        except Exception:
            logger.exception("Reconnect failed")
        wait = min(wait * 2, RECONNECT_MAX_WAIT)


@asynccontextmanager
async def _robot_connection():
    """Connect, stay connected while the server runs, disconnect on the way out."""
    await _establish(client_from_env())
    keeper = asyncio.create_task(_keep_connected())
    try:
        yield
    finally:
        keeper.cancel()
        await _teardown()


async def _teardown() -> None:
    """Disconnect the live client, if any."""
    c = _state.get("client")
    if c:
        try:
            c.disconnect()
        except Exception as e:
            logger.debug("disconnect failed: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("Dreame MCP starting")
    # mcp_app is mounted, and a mounted app's own lifespan does not run by itself.
    async with mcp_app.lifespan(mcp_app), _robot_connection():
        yield
    logger.info("Dreame MCP stopped")


#: The web app's own pages: its two local ports, the desktop app, and the same
#: machines on the home network or the tailnet. CORS and the guard on commands share it.
APP_ORIGINS = (
    "http://localhost:10894",
    "http://127.0.0.1:10894",
    "http://localhost:10895",
    "http://127.0.0.1:10895",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "tauri://localhost",
)
APP_ORIGIN_REGEX = r"https?://(?:[a-zA-Z0-9-]+\.ts\.net|.*?\.tail-[a-f0-9]+\.ts\.net|tauri\.localhost|localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|100\.\d{1,3}\.\d{1,3}\.\d{1,3})(?::\d+)?$|^tauri://localhost$"

app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(APP_ORIGINS),
    allow_origin_regex=APP_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _is_app_origin(origin: str) -> bool:
    return origin in APP_ORIGINS or re.fullmatch(APP_ORIGIN_REGEX, origin) is not None


def _origin_of(url: str | None) -> str | None:
    """'https://site.example' from a full address, or None."""
    parts = urlsplit(url or "")
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else None


def app_pages_only(request: Request) -> None:
    """Take a command only from the app's own pages, or from a program that is not a browser.

    A browser says which page a request came from (Origin, else Referer) and
    that it sent it (the Sec-Fetch headers). The page must be one of the app's
    own (APP_ORIGINS, APP_ORIGIN_REGEX); a program such as curl sends none of
    these headers and is accepted as before.
    """
    origin = request.headers.get("origin") or _origin_of(request.headers.get("referer"))
    from_browser = any(name.lower().startswith("sec-fetch-") for name in request.headers)
    refused = HTTPException(status_code=403, detail="Refused: this request did not come from the Dreame app.")
    if origin is not None and not _is_app_origin(origin):
        raise refused
    if origin is None and from_browser:
        raise refused


mcp_log = ActivityLog()
install_log_handler(mcp_log)
mcp_log.add("INFO", "Dreame MCP activity log ready", kind="server", meta={"service": "dreame-mcp"})
app.include_router(create_log_router(mcp_log), prefix="/api")
install_request_log(app)


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Catch-all for all crashes to prevent 502 Bad Gateway."""
    logger.exception("Global crash caught for %s %s", request.method, request.url)
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": "Internal Server Error", "detail": str(exc), "service": "dreame-mcp"},
    )


# Not FastMCP.from_fastapi(app): that turned every REST route existing at this
# point into a tool as well, "delete the logs" included.
mcp = FastMCP(name="Dreame D20 Pro Plus", version=version("dreame-mcp"))

_READ_ONLY = {"readonly": True}
_MUTATING = {}

# ---------------------------------------------------------------------------
# Help tool
# ---------------------------------------------------------------------------

_HELP_CATEGORIES = {
    "status": "Robot status (battery, state, area). dreame_tool(operation='status').",
    "map": "LIDAR map: rooms, robot position, trail, restricted zones. dreame_tool(operation='map'). "
    "The laser on top measures distances all around; the robot builds a grid of 5 cm cells from them. "
    "Positions are in millimeters, x to the right and y up. A moving robot is asked for a new map, "
    "a robot at rest returns its last one. The picture is on the LIDAR Map page or at /api/v1/map/png. "
    "dreame_tool(operation='export_dxf') saves a floor plan for CAD programs (DXF, also at /api/v1/map/dxf). "
    "Rooms and no-go zones are edited in the DreameHome app, not here.",
    "control": "start_clean, stop, pause, go_home, find_robot. Sent through the Dreame cloud, "
    "or directly when the robot answers on the home network.",
    "connection": "Set DREAME_USER/DREAME_PASSWORD (the DreameHome app login) in .env. "
    "DREAME_IP/DREAME_TOKEN only help robots whose firmware still answers miio on the home network.",
    "agentic": "dreame_agentic_workflow(goal=...) — LLM plans and executes multi-step goals via sampling.",
}


async def dreame_help(category: str | None = None, topic: str | None = None) -> dict:
    """Multi-level help for Dreame D20 Pro Plus MCP.

    ## Return Format
    {"help": str, "connected": bool, "mode": str, "did": str|null,
     "categories": {category: description}} — or {"error": str, "available": [...]}
    for an unknown category.

    ## Examples
    dreame_help()
    dreame_help(category="status")
    """
    if not category:
        client = _state.get("client")
        conn = _state.get("connection", {}) or {}
        return {
            "help": "Dreame D20 Pro Plus MCP (Local/Cloud Hybrid)",
            "connected": client is not None and client.connected,
            "mode": _mode(client),
            "did": client._did if client else conn.get("did"),
            "categories": _HELP_CATEGORIES,
        }
    if category not in _HELP_CATEGORIES:
        return {"error": f"Unknown category: {category}", "available": list(_HELP_CATEGORIES.keys())}
    return {"category": category, "detail": _HELP_CATEGORIES[category]}


# ---------------------------------------------------------------------------
# Register MCP tools + prompts
# ---------------------------------------------------------------------------

mcp.tool(annotations=_MUTATING)(dreame_tool)
mcp.tool(annotations=_READ_ONLY)(dreame_help)
mcp.tool(annotations=_MUTATING)(dreame_agentic_workflow)


@mcp.tool(annotations=_READ_ONLY)
async def dreame_shutdown() -> dict:
    """Gracefully disconnect the Dreame client and stop the MCP server.

    ## Return Format
    {"success": bool, "message": str}

    ## Examples
    dreame_shutdown()
    """
    logger.info("dreame_shutdown requested")
    await _teardown()
    _state["client"] = None
    if _server is not None:
        _server.should_exit = True
    elif _serving_stdio:
        asyncio.get_running_loop().call_later(0.5, sys.exit, 0)
    else:
        # Started as `uvicorn dreame_mcp.server:app`: there is no server object
        # here to stop, so ask the process the way Ctrl+C does.
        asyncio.get_running_loop().call_later(0.5, signal.raise_signal, signal.SIGINT)
    return {"success": True, "message": "Dreame MCP shutting down"}


def _status_card(heading: str, rows: list[tuple[str, str]]) -> PrefabApp:
    """Build the status card that MCP clients render.

    prefab_ui takes the content tree as `view=`, and `Row` is a flex container
    rather than a label/value pair, so each entry is a Row holding a bold label
    and its value. The card used to be passed as `components=` with
    `Row(label=..., value=...)`, and prefab_ui ignores both of those silently:
    the card has always rendered empty.
    """
    from prefab_ui import PrefabApp  # type: ignore[attr-defined]
    from prefab_ui.components import Column, Heading, Row, Text  # type: ignore[attr-defined]

    return PrefabApp(
        title="Dreame Robot",
        view=Column(
            gap=2,
            children=[
                Heading(heading),
                *[Row(children=[Text(label, bold=True), Text(value)]) for label, value in rows],
            ],
        ),
    )


@mcp.tool(app=True, annotations=_READ_ONLY)
async def show_dreame_status_app() -> ToolResult:
    """Show live Dreame robot status as a rich card.

    ## Return Format
    ToolResult with a Prefab card (status, battery, state, charging, fan speed)
    plus a plain-text fallback.

    ## Examples
    show_dreame_status_app()
    """
    client = _state.get("client")
    if client is None:
        if not _state.get("configured", False):
            heading, detail = (
                "Not configured",
                "Set DREAME_USER/DREAME_PASSWORD or DREAME_IP in .env, then restart the backend.",
            )
        else:
            heading = "Offline"
            detail = " | ".join(offline_reasons())
        return ToolResult(
            content=f"Robot {heading.lower()} — {detail}",
            structured_content=_status_card(heading, [("Status", detail)]),
        )
    try:
        st = await client.get_status()
    except Exception as e:
        return ToolResult(content=f"Status fetch failed: {e}")

    if st.error:
        return ToolResult(
            content=f"Status unavailable: {st.error}",
            structured_content=_status_card("Status unavailable", [("Error", st.error)]),
        )
    rows = [
        ("State", str(st.state)),
        ("Battery", f"{st.battery}%"),
        ("Charging", "YES" if st.is_charging else "NO"),
        ("Cleaning", "ACTIVE" if st.is_cleaning else "IDLE"),
        ("Suction", str(st.fan_speed)),
        ("This clean", f"{st.cleaned_area:g} m2 in {st.cleaning_time // 60} min"),
        ("Robot error", st.robot_error or "none"),
    ]
    content = "## Dreame Robot Status\n" + "\n".join(f"- {label}: {value}" for label, value in rows)
    return ToolResult(
        content=content,
        structured_content=_status_card("Live status", rows),
    )


@mcp.prompt
def dreame_quick_start() -> str:
    """Setup and connect instructions for Dreame D20 Pro Plus."""
    return """You are helping set up the Dreame D20 Pro Plus MCP server.

This server uses the DreameHome cloud API - no local token required.

1. Set these in .env (the same login as the DreameHome app):
   DREAME_USER=your@email.com
   DREAME_PASSWORD=yourpassword
   DREAME_COUNTRY=eu

   DREAME_REF_PATH=D:/Dev/repos/external/tasshack_dreame_vacuum_ref   (source checkout only)

2. Start server: uv run python -m dreame_mcp --mode dual --port 10894
3. Open dashboard: http://localhost:10895
4. MCP client: connect to http://localhost:10894/mcp, then dreame_tool(operation='status')
5. Agentic: dreame_agentic_workflow(goal='clean the living room then return to dock')"""


@mcp.prompt
def dreame_diagnostics() -> str:
    """Diagnostic checklist for Dreame D20 Pro Plus."""
    return """Run a quick diagnostic. These steps only read; none of them moves the robot:

1. GET /api/v1/health - connected: true, DID present, otherwise cloud_error says why
2. dreame_tool(operation='status') - battery, state and any error the robot reports
3. dreame_tool(operation='map') - LIDAR map retrieval
4. dreame_help(category='connection') - ENV reference
5. Dashboard: http://localhost:10895

Send start_clean, pause, stop or go_home only when the user asks for it."""


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------


@mcp.resource("dreame://status")
async def dreame_status_resource() -> str:
    """Live Dreame robot status as Markdown (read via resource://)."""
    client = _state.get("client")
    if client is None:
        if not _state.get("configured", False):
            return "**Robot:** not configured (set DREAME_USER/DREAME_PASSWORD or DREAME_IP in .env)"
        return "**Robot offline:** " + " | ".join(offline_reasons())
    st = await client.get_status()
    if st.error:
        return f"**Status unavailable:** {st.error}"
    return (
        f"**State:** {st.state} | **Battery:** {st.battery}% | "
        f"**Charging:** {'yes' if st.is_charging else 'no'} | "
        f"**Cleaning:** {'active' if st.is_cleaning else 'idle'}"
    )


# ---------------------------------------------------------------------------
# REST API
# ---------------------------------------------------------------------------


@app.get("/api/v1/health")
async def health():
    client = _state.get("client")
    conn = _state.get("connection", {}) or {}
    control = _control_status(client)
    return {
        "status": "ok",
        "service": "dreame-mcp",
        "connected": client is not None and client.connected,
        "local_miot": client.local_miot_ready() if client else False,
        "mode": _mode(client),
        "did": client._did if client else conn.get("did"),
        "control": control,
        "cloud_error": getattr(client, "cloud_error", None) if client else conn.get("cloud_error"),
        "startup_error": _state.get("startup_error"),
        "settings_file": str(env_file()),
        "timestamp": datetime.now().isoformat(),
    }


def _control_status(client) -> dict:
    """Why control may be unavailable right now — one of the most-asked questions."""
    if client is None:
        reasons = offline_reasons()
        out: dict = {"available": False, "reason": " | ".join(reasons)}
        out["unconfigured"] = not _state.get("configured", False)
        out["offline"] = bool(_state.get("configured", False))
        return out
    if client.local_miot_ready():
        return {"available": True, "path": "local (UDP miio)"}
    if client.cloud_ready():
        return {"available": True, "path": "cloud (DreameHome)"}
    return {"available": False, "reason": client.cloud_error or "the connection dropped; reconnecting"}


@app.get("/api/capabilities")
async def capabilities():
    """Industrial capability discovery for fleet managers."""
    return {
        "mcp_version": fastmcp_version,
        "capabilities": {
            "tools": [t.name for t in await mcp.list_tools()],
            "prompts": [p.name for p in await mcp.list_prompts()],
            "resources": [str(r.uri) for r in await mcp.list_resources()],
            "features": {
                "sampling": True,
                "agentic_workflow": True,
                "lidar_mapping": True,
                "prefab_ui": True,
            },
        },
        "endpoints": {
            "mcp": MCP_PATH,
            "health": "/api/v1/health",
            "status": "/api/v1/status",
            "map": "/api/v1/map",
            "map_png": "/api/v1/map/png",
        },
    }


@app.get("/api/v1/status")
async def api_status():
    try:
        client = _state.get("client")
        out = await fetch_status_data(client)
        if not out.get("success"):
            return JSONResponse(status_code=502, content=out)
        return out
    except Exception as e:
        logger.exception("Route status failed")
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


def _connection_info() -> dict:
    """Public connection snapshot for Settings — never includes secrets."""
    client = _state.get("client")
    conn = _state.get("connection", {}) or {}
    return {
        "mode": _mode(client),
        "connected": client is not None and client.connected,
        "configured": bool(_state.get("configured", False)),
        "ip": client._ip if client else conn.get("ip"),
        "did": client._did if client else conn.get("did"),
        "user_set": bool((client._username if client else None) or os.environ.get("DREAME_USER")),
        "password_set": bool(os.environ.get("DREAME_PASSWORD")),
        "country": os.environ.get("DREAME_COUNTRY", "eu") or "eu",
        "cloud_error": getattr(client, "cloud_error", None) if client else conn.get("cloud_error"),
        "startup_error": _state.get("startup_error"),
        "settings_file": str(env_file()),
    }


@app.get("/api/v1/connection")
async def api_connection_get():
    return _connection_info()


def _file_env() -> dict[str, str]:
    """Current .env values (file truth — process env may be narrower)."""
    values: dict[str, str] = {}
    for line in _read_env_file(env_file()):
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, _, value = stripped.partition("=")
            values[key.strip()] = value.strip()
    return values


@app.post("/api/v1/connection/test", dependencies=[Depends(app_pages_only)])
async def api_connection_test(payload: dict):
    """Dry-run: try the given (or currently stored) settings WITHOUT saving.

    Merges the body over the .env file values in memory only, connects a
    throwaway client, then disconnects. Nothing is written, _state untouched.
    NOTE: a test with a wrong cloud password still costs one login attempt.
    """
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    allowed = {"ip", "user", "password", "country"}
    unknown = set(payload) - allowed
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown keys: {sorted(unknown)}")
    file_env = _file_env()

    def pick(form_key: str, env_key: str, default: str = "") -> str:
        raw = payload.get(form_key)
        if raw is not None and str(raw).strip():
            return str(raw).strip()
        return file_env.get(env_key, default)

    probe = DreameHomeClient(
        username=pick("user", "DREAME_USER") or None,
        password=pick("password", "DREAME_PASSWORD") or None,
        country=pick("country", "DREAME_COUNTRY", "eu") or "eu",
        ip=pick("ip", "DREAME_IP") or None,
        token=file_env.get("DREAME_TOKEN") or None,
        did=file_env.get("DREAME_DID") or None,
        auth_key=file_env.get("DREAME_AUTH_KEY") or None,
        ref_path=Path(file_env["DREAME_REF_PATH"]) if file_env.get("DREAME_REF_PATH") else None,
    )
    try:
        ok = await probe.connect()
        mode = _mode(probe)  # disconnect() below closes the paths it looks at
    finally:
        try:
            probe.disconnect()
        except Exception:
            pass
    if ok:
        return {"success": True, "mode": mode, "did": probe._did}
    reasons = []
    if probe.cloud_error:
        reasons.append(str(probe.cloud_error))
    if probe._ip:
        reasons.append(f"no miio answer at {probe._ip}:54321")
    return {"success": False, "error": " | ".join(reasons) or "connect failed", "did": probe._did}


@app.post("/api/v1/connection/reconnect", dependencies=[Depends(app_pages_only)])
async def api_connection_reconnect():
    """Read .env again and connect. Use after editing .env by hand."""
    await _establish(client_from_env(reload=True))
    return _connection_info()


@app.post("/api/v1/connection", dependencies=[Depends(app_pages_only)])
async def api_connection_update(payload: dict):
    """Update connection settings (DREAME_IP/USER/PASSWORD/COUNTRY) and reconnect.

    Only keys present in the body are changed; an empty password means
    "leave unchanged". Persists to the repo-root .env, applies to the live
    process env, then reconnects. Returns the new connection snapshot.
    """
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON object expected")
    allowed = {"ip", "user", "password", "country"}
    unknown = set(payload) - allowed
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown keys: {sorted(unknown)}")
    env_map = {"ip": "DREAME_IP", "user": "DREAME_USER", "password": "DREAME_PASSWORD", "country": "DREAME_COUNTRY"}
    updates: dict[str, str] = {}
    for key in allowed:
        if key not in payload or payload[key] is None:
            continue
        value = str(payload[key]).strip()
        if key in ("user", "password") and not value:
            continue  # empty account or password = leave unchanged
        updates[env_map[key]] = value
    if not updates:
        return {"updated": [], "connection": _connection_info()}
    try:
        saved = update_dotenv(updates)
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Could not write .env: {e}") from e
    for env_key, value in updates.items():
        os.environ[env_key] = value
    logger.info("Connection settings updated (%s) — reconnecting", sorted(updates))
    await _establish(client_from_env())
    info = _connection_info()
    return {"updated": sorted(updates), "env_file": str(saved), "connection": info}


@app.get("/api/v1/map")
async def api_map():
    try:
        client = _state.get("client")
        out = await fetch_map_data(client)
        if not out.get("success"):
            return JSONResponse(status_code=502, content=out)
        return out
    except Exception as e:
        logger.exception("Route map failed")
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@app.get("/api/v1/map/png")
async def api_map_png():
    """Download rendered map as PNG image (direct binary, not JSON-wrapped).

    Returns the Tasshack-rendered floor plan PNG if available.
    Consumers: webapp <img> src, robotics-mcp, yahboom-mcp pipelines.
    """
    from fastapi.responses import Response

    from .map_export import map_response_to_png_bytes

    client = _state.get("client")
    out = await fetch_map_data(client)
    if not out.get("success"):
        raise HTTPException(status_code=502, detail=out.get("error", "Map unavailable"))
    png = map_response_to_png_bytes(out)
    if png is None:
        raise HTTPException(status_code=404, detail="No rendered PNG available (render_error or deps missing)")
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": "inline; filename=dreame_map.png",
        },
    )


async def _fetch_grid() -> dict:
    """The robot's own occupancy grid, for the ROS2 pair below."""
    out = await fetch_map_data(_state.get("client"), include_grid=True)
    if not out.get("success"):
        raise HTTPException(status_code=502, detail=out.get("error", "Map unavailable"))
    if not out.get("grid"):
        raise HTTPException(status_code=502, detail=f"Map could not be decoded: {out.get('render_error')}")
    return out["grid"]


@app.get("/api/v1/map/pgm")
async def api_map_pgm():
    """Export map as PGM — ROS2 nav2_map_server standard format.

    One pixel per map cell: walls black, floor white, unknown gray. Use with
    /api/v1/map/yaml for a complete ROS2 map_server compatible map pair.
    """
    from fastapi.responses import Response

    from .map_export import occupancy_to_pgm

    grid = await _fetch_grid()
    return Response(
        content=occupancy_to_pgm(grid["data"], grid["width"], grid["height"]),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": "attachment; filename=dreame_map.pgm",
        },
    )


@app.get("/api/v1/map/dxf")
async def api_map_dxf():
    """Floor plan for CAD programs: DXF in millimeters, layers WALLS and FLOOR."""
    from fastapi.responses import Response

    from .map_dxf import plan_to_dxf, trace_plan

    grid = await _fetch_grid()
    dxf = await asyncio.to_thread(lambda: plan_to_dxf(trace_plan(grid)))
    return Response(
        content=dxf,
        media_type="application/dxf",
        headers={"Content-Disposition": "attachment; filename=dreame_map.dxf"},
    )


@app.get("/api/v1/map/yaml")
async def api_map_yaml():
    """Export map YAML metadata — ROS2 nav2_map_server companion to PGM.

    Resolution and origin come from the robot's map, in meters.
    """
    from fastapi.responses import Response

    from .map_export import occupancy_to_yaml

    grid = await _fetch_grid()
    yaml_str = occupancy_to_yaml(
        image_filename="dreame_map.pgm",
        resolution=grid["resolution"],
        origin=grid["origin"],
    )
    return Response(
        content=yaml_str,
        media_type="text/yaml",
        headers={
            "Content-Disposition": "attachment; filename=dreame_map.yaml",
        },
    )


@app.post("/api/v1/control/{cmd}", dependencies=[Depends(app_pages_only)])
async def api_control(cmd: str):
    valid = ("start_clean", "stop", "pause", "go_home", "find_robot")
    if cmd not in valid:
        raise HTTPException(status_code=400, detail=f"Unknown command: {cmd}. Valid: {valid}")
    client = _state.get("client")
    out = await execute_control_data(client, cmd)
    if not out.get("success"):
        raise HTTPException(status_code=502, detail=out.get("error", "Control failed"))
    return out


@app.get("/api/v1/diagnostics")
async def api_diagnostics():
    """Full diagnostics for CUA-NSIS smoke testing: tools, system info, errors."""
    import platform

    client = _state.get("client")
    connected = client is not None and client.connected
    tools = await mcp.list_tools()
    return {
        "status": "ok",
        "server": "dreame-mcp",
        "version": version("dreame-mcp"),
        "uptime_seconds": round(time.monotonic() - _started),
        "tool_count": len(tools),
        "tools": [{"name": t.name} for t in tools],
        "system": {
            "platform": platform.system(),
            "python": platform.python_version(),
            "connected": connected,
            "mode": _mode(client),
        },
        "errors": [] if connected else offline_reasons(),
    }


@app.post("/api/v1/shutdown", dependencies=[Depends(app_pages_only)])
async def api_shutdown():
    """Graceful shutdown of the server (used by the MCP shutdown tool)."""
    out = await dreame_shutdown()
    return out


@app.get("/api/skills")
async def api_skills():
    """List available skills (skill:// resources) for skill-first chat."""
    skills_dir = Path(__file__).parent / "skills"
    if not skills_dir.is_dir():
        return {"skills": []}
    names = sorted(d.name for d in skills_dir.iterdir() if (d / "SKILL.md").is_file())
    return {"skills": [{"name": n, "uri": f"skill://{n}/SKILL.md"} for n in names]}


# ---------------------------------------------------------------------------
# LLM Chat endpoints (Ollama proxy)
# ---------------------------------------------------------------------------

import httpx

OLLAMA_BASE = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")


@app.get("/api/llm/providers")
async def llm_providers():
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{OLLAMA_BASE}/api/tags")
            r.raise_for_status()
            data = r.json()
            models = [m["name"] for m in data.get("models", [])]
    except Exception:
        models = []
    return {"providers": [{"name": "ollama", "models": models}]}


async def _ollama_generate(model: str, prompt: str, system: str) -> str:
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(
            f"{OLLAMA_BASE}/api/generate",
            json={"model": model, "prompt": prompt, "system": system, "stream": False},
        )
        if r.is_error:
            try:
                reason = r.json()["error"]
            except (ValueError, KeyError, TypeError):
                reason = f"HTTP {r.status_code}"
            raise RuntimeError(f"Ollama could not run {model}: {reason}")
        return r.json().get("response", "")


async def _chat_system_prompt(style: str) -> str:
    """The chosen style plus the facts, so the model has no need to invent them."""
    manual = Path(__file__).parent / "skills" / "dreame-operator" / "SKILL.md"
    status = _format_status_md(await fetch_status_data(_state.get("client")))
    return "\n\n".join(
        [
            f"Manual of this app:\n{manual.read_text(encoding='utf-8')}",
            # Last, because small models lose what stands before the long manual.
            f"Live status of the robot, read just now:\n{status}",
            "You answer questions about the user's Dreame robot vacuum from the manual and the live status "
            "above. Asked about 'you', answer for the robot. If neither states the answer, say that you do "
            "not know it. You can only talk: you cannot run tools or control the robot. When asked to start, "
            "stop, pause, dock or find the robot, say that the buttons are on the Controls page.",
            style,
        ]
    )


@app.post("/api/llm/chat")
async def llm_chat(body: dict):
    prompt = body.get("prompt", "")
    model = body.get("model", "llama3.2:3b")
    if not prompt:
        return {"error": "Missing prompt"}
    try:
        system = await _chat_system_prompt(body.get("system") or "")
        return {"response": await _ollama_generate(model, prompt, system)}
    except Exception as e:
        return {"error": str(e) or type(e).__name__}


# ---------------------------------------------------------------------------
# MCP over HTTP. Mounted last: a mount at "/" takes every path not matched above.
# ---------------------------------------------------------------------------

MCP_PATH = "/mcp"
mcp_app = mcp.http_app(path=MCP_PATH, host_origin_protection="auto", allowed_origins=list(APP_ORIGINS))
app.mount("/", mcp_app)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_server: uvicorn.Server | None = None


_serving_stdio = False


async def _run_stdio() -> None:
    """Serve MCP over stdio. No ASGI server runs the FastAPI lifespan here, so
    this connects to the robot itself; without it every tool reports "Not
    configured" however good the credentials are.
    """
    global _serving_stdio
    async with _robot_connection():
        _serving_stdio = True
        await mcp.run_stdio_async()


def main():
    import argparse

    p = argparse.ArgumentParser(description="Dreame D20 Pro Plus MCP Server")
    p.add_argument("--mode", default="dual", choices=("stdio", "http", "dual"))
    p.add_argument(
        "--port", type=int, default=int(os.environ.get("DREAME_MCP_PORT") or os.environ.get("MCP_PORT") or "10894")
    )
    args = p.parse_args()

    if args.mode == "stdio":
        import asyncio

        asyncio.run(_run_stdio())
        return

    global _server
    bind_host = os.environ.get("DREAME_MCP_HOST", "127.0.0.1")
    config = uvicorn.Config(app, host=bind_host, port=args.port, log_level="info")
    _server = uvicorn.Server(config)
    _server.run()


if __name__ == "__main__":
    main()
