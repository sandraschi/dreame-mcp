# MCP Tools

## `dreame_tool(operation=...)` — portmanteau

Unified control + telemetry. All operations return Markdown for LLM context.

| operation | Description |
|---|---|
| `status` | Full telemetry: battery, state, cleaned area, cleaning time, charging, fan speed |
| `battery` | Battery percentage only |
| `map` | LIDAR map summary: rooms, robot position, movement trail, restricted zones |
| `export_dxf` | Save the map as a DXF floor plan on the computer that runs the server. `param1`: a new path ending in `.dxf` (default: `dreame-maps` in the home folder) |
| `start_clean` | Start cleaning |
| `stop` | Stop cleaning |
| `pause` | Pause cleaning |
| `go_home` | Return to dock |
| `find_robot` | Play the locator sound |

## `dreame_help(category=...)`

Multi-level help. Categories: `status`, `map`, `control`, `connection`, `agentic`.

## `dreame_agentic_workflow(goal=...)`

LLM plans and executes multi-step goals via MCP sampling
(e.g. "check battery and start cleaning if above 20%"). The planner calls back
into `dreame_tool` as needed.

## `dreame_shutdown()`

Gracefully disconnects the Dreame client and stops the server.

## `show_dreame_status_app()`

Live robot status as a rich Prefab card (state, battery, charging, cleaning,
fan speed) with a plain-text fallback.

## Resources

- `dreame://status` — live status as Markdown (read via `resources/read`).

## Prompts

- `dreame_quick_start` — setup and connect instructions
- `dreame_diagnostics` — diagnostic checklist

## REST endpoints

| Endpoint | Purpose |
|---|---|
| `POST /mcp` | MCP over streamable HTTP |
| `GET /api/v1/health` | Liveness probe |
| `GET /api/v1/status` | Robot status JSON |
| `GET /api/v1/map` | Map JSON (rooms, path, zones, image) |
| `GET /api/v1/map/png` | Rendered floor plan PNG |
| `GET /api/v1/map/pgm` / `yaml` | ROS2 nav2_map_server pair; scaled grid, 1 pixel is 5 cm |
| `GET /api/v1/map/dxf` | Floor plan for CAD: millimeters, layers `WALLS` and `FLOOR` |
| `POST /api/v1/control/{cmd}` | start_clean/stop/pause/go_home/find_robot |
| `GET /api/v1/diagnostics` | Tool list, system info (CUA smoke testing) |
| `GET` / `POST /api/v1/connection` | Read or change the connection settings |
| `POST /api/v1/connection/reconnect` | Read `.env` again and connect |
| `POST /api/v1/shutdown` | Graceful shutdown |
| `GET /api/skills` | Skill list (`skill://` resources) |
| `GET /api/logs` (+ export) | Activity log ring buffer |
| `GET /api/llm/providers` | Ollama model discovery |
| `POST /api/llm/chat` | Ollama chat completion |
