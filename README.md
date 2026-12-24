# Dreame D20 Pro Plus MCP Server

<p align="center">
  <strong>Ask Claude to vacuum. Watch the robot on a live floor plan.</strong><br>
  An MCP server, REST API and web dashboard for the Dreame D20 Pro Plus.
</p>

<p align="center">
  <a href="https://github.com/casey/just"><img src="https://img.shields.io/badge/just-ready_to_go-7c5cfc?style=flat-square&logo=just&logoColor=white" alt="Just"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json&style=flat-square" alt="Ruff"></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></a>
  <a href="https://biomejs.dev"><img src="https://img.shields.io/badge/Linted_with-Biome-60a5fa?style=flat-square&logo=biome&logoColor=white" alt="Biome"></a>
  <a href="https://github.com/PrefectHQ/fastmcp"><img src="https://img.shields.io/badge/FastMCP-3.4-7c5cfc?style=flat-square" alt="FastMCP"></a>
</p>

<p align="center">
  <a href="#features">Features</a> |
  <a href="#quick-start">Quick start</a> |
  <a href="#mcp-client-config">Connect Claude</a> |
  <a href="#connection-modes">Connection modes</a> |
  <a href="#map-lidar--floor-plan">Map</a> |
  <a href="#docs">Docs</a>
</p>

This FastMCP server and webapp controls the **Dreame D20 Pro Plus** robot vacuum with the same login as the DreameHome phone app. It uses the **DreameHome cloud API**; local **miio** is optional (hybrid mode: see [Connection modes](#connection-modes)).
The protocol layer comes from [Tasshack/dreame-vacuum](https://github.com/Tasshack/dreame-vacuum).

## Features

| Feature | Status |
|---|---|
| Start, pause, stop, return to dock, locate | Implemented, checked on the robot |
| Battery, state, area, time, suction level, robot errors | Implemented, checked on the robot |
| Live floor plan with robot position and trail | Implemented, checked on the robot |
| Map export for ROS2 (PGM + YAML) | Implemented |
| Floor plan export for CAD (DXF) | Implemented, tested with qcad-mcp and FreeCAD |
| Goals in plain language (`dreame_agentic_workflow`) | Implemented, needs an MCP host with sampling |
| Chat in the webapp | Implemented, needs a local Ollama; tested with `llama3.2:3b` |
| Set suction or water, clean single rooms or zones | Planned |
| Auto-empty, consumables, cleaning history | Planned |

**Try asking**

> How much battery does the hoover have, and what is it doing?

> Start cleaning if the battery is above 50%.

> Stop and go back to the dock.

**What is inside**

- **MCP tools**: `dreame_tool(operation=...)` with status, map, export_dxf, start_clean, stop, pause, go_home, find_robot, battery
- **More MCP tools**: `dreame_help(category)`, `dreame_agentic_workflow(goal)` with SEP-1577 sampling, `dreame_shutdown()`, `show_dreame_status_app()` (Prefab card)
- **Prompts**: `dreame_quick_start`, `dreame_diagnostics`
- **Skills**: `skill://dreame-operator/SKILL.md` (also `GET /api/skills`)
- **Resources**: `dreame://status`
- **REST API**: GET /api/v1/health, /api/v1/status, /api/v1/map (+ png/pgm/yaml/dxf), /api/v1/diagnostics; POST /api/v1/control/{cmd}, /api/v1/connection/reconnect, /api/v1/shutdown
- **Webapp**: Dashboard, LIDAR Map, Status, Controls, Settings, Help, MCP Tools, Logs

## Ports

| Port | Service |
|---|---|
| **10894** | Backend: REST, and MCP at `/mcp` (streamable HTTP) |
| **10895** | Dashboard (Vite dev server) |

## Quick Start

There is no packaged release yet, so you run it from source. The [Installation Guide](INSTALL.md) has the details and a setup without `just`.

### Prerequisites

You need Git, [uv](https://docs.astral.sh/uv/), Node.js, [just](https://github.com/casey/just) and a DreameHome account with the robot in it.

1. Clone **this** repo and install its dependencies:
   ```powershell
   git clone https://github.com/sandraschi/dreame-mcp.git
   Set-Location dreame-mcp
   just bootstrap
   ```

2. Clone the Tasshack dreame-vacuum reference repo (protocol + map layer). Use the tag `v2.0.0b22`: newer releases (checked with v2.0.5) do not load here.
   ```powershell
   git clone --branch v2.0.0b22 https://github.com/Tasshack/dreame-vacuum D:\Dev\repos\external\tasshack_dreame_vacuum_ref
   ```
   This is the default path. If you use another one, set `DREAME_REF_PATH` accordingly.

### Setup

1. **Configure credentials**: Copy `.env.example` to `.env` and fill in your details.
   ```ini
   DREAME_USER=your@email.com
   DREAME_PASSWORD=yourpassword
   DREAME_COUNTRY=eu
   ```

   > [!WARNING]
   > Dreame locks the account after 5 wrong passwords. Use exactly the password of the phone app.

2. **Start the system** (backend and webapp together):
   ```powershell
   just serve
   ```
   Without `just`, run `.\webapp\start.ps1`. The dashboard is at `http://localhost:10895`.

`just` alone lists all recipes; `just test` runs the mocked test suite.

## MCP client config

With the backend running, add this to your MCP client:

```json
{
  "mcpServers": {
    "dreame": {
      "type": "http",
      "url": "http://localhost:10894/mcp"
    }
  }
}
```

## Connection Modes

This server supports three operational modes depending on your `.env` configuration:

| Mode | Credentials | Commands | Lidar Map | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Cloud** | `DREAME_USER` + `DREAME_PASSWORD` | Cloud | Yes | **Recommended** for the D20 Pro Plus. Same login as the DreameHome app |
| **Local** | `DREAME_IP` | Local | No | Uses the **Null Token trick** (`000...000`); only for firmware that still answers miio |
| **Hybrid** | **Both** | Local or cloud | Yes | Local control where the robot answers, else everything uses the cloud |

<details>
<summary><b>The "Null Token" trick, and why it does not work on the D20 Pro Plus</b></summary>

### The "Null Token" Trick (Bypass)

> Checked 2026-12-23: the D20 Pro Plus on firmware 4.3.9_1609 answers no miio request (UDP 54321) and has no open TCP port, so this trick does not work on it. Use the cloud login.

For users avoiding the DreameHome cloud for controls, you do not need to extract a secret 32-character token. By providing only the `DREAME_IP`, the backend automatically uses a **Null Token** (`32 zeros`). This works on many bridged or circumvention-ready firmwares (like those used with the Tasshack protocol).

</details>

## Environment variables

`DREAME_USER` and `DREAME_PASSWORD` are enough for normal use. [Configuration](docs/CONFIGURATION.md) has the full reference.

<details>
<summary><b>All variables</b></summary>

| Variable | Required | Description |
|---|---|---|
| `DREAME_USER` | cloud | DreameHome email or phone |
| `DREAME_PASSWORD` | cloud | DreameHome password |
| `DREAME_COUNTRY` | no | Cloud region, default `eu` |
| `DREAME_DID` | no | Device ID, auto-discovered if single device |
| `DREAME_AUTH_KEY` | no | Refresh token from previous login (speeds up startup) |
| `DREAME_REF_PATH` | no | Path to tasshack ref clone (default: `D:/Dev/repos/external/tasshack_dreame_vacuum_ref`) |
| `DREAME_MCP_PORT` | no | Backend port (default: `10894`) |
| `DREAME_IP` / `DREAME_TOKEN` | local | Local miio (null token if token empty); hybrid with cloud for maps |

</details>

## Map (LIDAR / floor plan)

The **Map** page at `http://localhost:10895` shows the floor plan, the robot and its trail. While the robot moves, the server asks it for a new map on each request. Other programs get the same data from `GET http://localhost:10894/api/v1/map`.

**Map data does not require miIO** on this server: it uses DreameHome cloud + the Tasshack ref at `DREAME_REF_PATH`. Local miIO is optional and often unavailable on DreameHome-only firmware.

How the laser and the map work, and how to read the map: **[docs/LIDAR_AND_MAPPING.md](docs/LIDAR_AND_MAPPING.md)**.

See **[docs/MAP_AND_ROBOTICS.md](docs/MAP_AND_ROBOTICS.md)** for fleet integration, the JSON contract, and operations.

<details>
<summary><b>How the map is fetched and drawn</b></summary>

- **REST fields:** `image` (base64-encoded image when decode/render works), `raw_b64` (always on successful cloud fetch; use for custom decoders or **robotics-mcp / yahboom-mcp**), `captured_at`, optional `map_data`, optional `render_error` if the PNG path failed.
- **MCP:** `dreame_tool(operation='map')` returns a text summary of the same map.

**Download path (cloud):** matches Home Assistant's Tasshack integration: resolve **`OBJECT_NAME`** (property 6.3) when available, then **`get_interim_file_url` / `get_file`** (signed object storage). **`get_device_file`** is only a fallback; it often returns `80001` if the cloud cannot reach the device at that moment.

**Render path:** raw bytes are decoded with **`DreameVacuumMapDecoder.decode_map`** and drawn with **`DreameVacuumMapRenderer.render_map`** (not `DreameMapVacuumMapManager` methods, which only orchestrate HA state). The ref clone's `custom_components...` packages are given proper `__path__` at load time so `map.py` imports cleanly.

### Map rendering (dependencies)

The rendered image requires the Tasshack stack: `py-mini-racer`, `numpy`, `Pillow`, `cryptography`, and related pins from `uv.lock`. If the map answer has `render_error` but `raw_b64` is set, the fetch worked and only decode/render failed; check logs and dependencies.

</details>

## Troubleshooting

Start with the Dashboard: it shows the real reason when the robot is offline. After you correct `.env`, press **Reconnect**. See [Troubleshooting](docs/TROUBLESHOOTING.md) for common failures.

<details>
<summary><b><code>Unable to discover the device</code> / status 502</b></summary>

`GET /api/v1/health` includes **`local_miot`**: `true` only after a successful UDP miio handshake to `DREAME_IP` (port 54321). If you see **`Unable to discover the device` `192.168.x.x`** in logs or **`local_miot: false`**, the robot did not answer the standard miio discovery on the LAN. That is normal for the D20 Pro Plus and harmless while the cloud login works.

Typical causes: **DreameHome-only firmware** (no or limited LAN miio), **wrong IP**, **null token not accepted** (add a real **`DREAME_TOKEN`**), or **cloud login failed** (fix **`DREAME_USER` / `DREAME_PASSWORD` / `DREAME_COUNTRY`**, captcha, 2FA) so you get **`DREAME_DID`** and maps. Set **`DREAME_DID`** manually in `.env` when you know it from the app or cloud.

</details>

## Docs

| Doc | Contents |
|---|---|
| [Installation](INSTALL.md) | Quick start, manual setup |
| [Onboarding](docs/ONBOARDING.md) | First-run setup (DreameHome account) |
| [Configuration](docs/CONFIGURATION.md) | Env vars, connection modes, ports |
| [Tools & API](docs/TOOLS.md) | MCP tools, prompts, REST endpoints |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Common failures and fixes |
| [Architecture](docs/ARCHITECTURE.md) | Cloud and local paths, routing |
| [Map and fleet robotics](docs/MAP_AND_ROBOTICS.md) | HTTP/MCP consumption, miIO vs cloud, yahboom / robotics integration |
| [Development](docs/DEVELOPMENT.md) | Stack, recipes, five-gate verification |
| [PRD](docs/PRD.md) | Product context, ports, **section 5: Map API contract** |
| [The Dreame Robo Hoover Saga](docs/ROBO_HOOVER_SAGA.md) | How control worked, broke, and was restored (with the map!) |
| [Token and Home Assistant](docs/TOKEN_AND_HOME_ASSISTANT.md) | Historical miIO reference (v0.2+ uses cloud) |
| [Changelog](CHANGELOG.md) | What changed |

## Development and tests

<details>
<summary><b>Commands and test modes</b></summary>

- **Python** (repo root): `uv run ruff check src tests`, `uv run pytest` (CI sets `PYTHONPATH=src`; on Windows: `$env:PYTHONPATH = 'src'; uv run pytest tests`).
- **MCP tool `dreame_tool(operation=...)`** returns **Markdown** for LLM context. For **structured dicts** (same shapes as the REST handlers), import `fetch_status_data`, `fetch_map_data`, and `execute_control_data` from `dreame_mcp.portmanteau` (see `tests/test_map.py`).
- **Live tests** (real robot + cloud): set `DREAME_LIVE=1`, then `uv run pytest tests --live`.
- **Webapp** (`webapp/`): `npm ci` then `npm run biome:ci` and `npm run build`.

</details>

## Industrial Quality Stack

- **Python (Core)**: [Ruff](https://astral.sh/ruff) for linting and formatting. Zero-tolerance for `print` statements in core handlers (`T20`).
- **Python (Types)**: [Pyright](https://github.com/microsoft/pyright) static type checking (one of the five gates).
- **Webapp (UI)**: [Biome](https://biomejs.dev/) for linting and formatting.
- **Protocol Compliance**: `stdout/stderr` isolation, so log output cannot corrupt the JSON-RPC stream.
- **Automation**: [Justfile](./justfile) recipes for all fleet operations (`just lint`, `just fix`, `just serve`).
- **Security**: audit recipes for `bandit` (`just check-sec`) and `safety` (`just audit-deps`). Install both tools yourself; `uv sync` does not include them.

## License

See [LICENSE](LICENSE).
