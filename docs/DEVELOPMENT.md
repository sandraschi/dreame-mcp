# Development

## Stack

- Python 3.12+, FastMCP 3.4.x, FastAPI + uvicorn, pydantic v2
- Webapp: React 19 + Vite 5 + Tailwind 3 + Biome + TypeScript

## Setup

```powershell
git clone https://github.com/sandraschi/dreame-mcp
cd dreame-mcp
just bootstrap          # uv sync + pre-commit install
copy .env.example .env  # fill in credentials
```

The Tasshack reference clone (`DREAME_REF_PATH`) must exist locally for the
protocol layer (tag `v2.0.0b22`); without it the server starts but cannot reach the robot.

## Recipes

- `just serve` — fleet launcher (backend 10894 + webapp 10895)
- `just test` — mocked test suite
- `just lint` / `just fix` — ruff + biome
- `just e2e` — Playwright audit (webapp)
- `just check-discovery` — sweep the LAN for the robot's current IP
  (`scripts/discover.py`: ping sweep + UDP miio hello + mDNS)
- `just mcpb-pack` — Claude Desktop bundle
- `just build-native` + `just cua-nsis-test` — Tauri NSIS build + smoke test
- `just cua-webapp-test` — pre-Tauri browser walk

## Release

The packages carry the Tasshack files, which `scripts/stage_tasshack.py` copies from the clone at
a fixed commit. Fleet rules: `mcp-central-docs/standards/RELEASE_AND_PUBLISHING.md` (class A).

1. Set the version in `pyproject.toml`, `mcpb/pyproject.toml`, `src/dreame_mcp/__init__.py`,
   `native/Cargo.toml`, `native/tauri.conf.json`, `manifest.json`, `mcpb/manifest.json` and
   `glama.json` (a test compares them), and in the file names in README and INSTALL. Commit.
2. `just build-native`, then `just mcpb-pack`.
3. `just cua-nsis-test` installs the app, clicks through it and uninstalls it. It uses the mouse.
4. Copy the files in `dist/` to the names `dreame-mcp-<version>-setup.exe` and
   `dreame-mcp-<version>.mcpb`, then run `check-release-gate.ps1` with `-Local`.
5. `gh release create` with both files, `dreame-mcp.mcpb` and `install.ps1`.

`BUILD_LOG.md` records what went wrong and how it was fixed.

## Tests

Mocked tests run headless (no robot, no cloud): `uv run pytest tests/ -q`.
Live tests need `DREAME_LIVE=1` and a real hoover — never run in CI.

## Verification gates (five-gate)

```powershell
uv run ruff check src tests
uv run ruff format src --check
uv run pyright src
uv run pytest tests/ -q
cd webapp; npm run biome:ci; npx tsc --noEmit
```

## Architecture

- `src/dreame_mcp/server.py` — FastAPI app, REST routes, MCP registration, entry point
- `src/dreame_mcp/client.py` — DreameHome cloud / local miio client (Tasshack protocol bootstrap)
- `src/dreame_mcp/portmanteau.py` — `dreame_tool(operation=...)` + structured fetchers
- `src/dreame_mcp/agentic.py` — LLM sampling workflow
- `src/dreame_mcp/map_export.py` — PNG/PGM/YAML map export (ROS2 formats)
- `src/dreame_mcp/map_dxf.py` - DXF floor plan: traces walls and floor from the grid
- `src/dreame_mcp/activity_log.py` — in-memory log ring buffer + REST router
- `src/dreame_mcp/skills/` — skill:// resources
- `webapp/` — React dashboard
- `native/` — Tauri 2.0 shell (embedded PyInstaller backend)
