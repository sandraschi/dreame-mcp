# Dreame D20 Pro Plus Operator Skill

## Scope
Operate the **Dreame D20 Pro Plus** robot vacuum (`dreame.vacuum.r2566a`) via the
dreame-mcp server (FastMCP 3.1, DreameHome cloud API). Uses the portmanteau tool
`dreame_tool(operation=...)` and the agentic workflow for high-level goals.

No local token or miio required — all communication goes via the DreameHome cloud.

## Device facts
- Model: dreame.vacuum.r2566a
- DID: 2045852486
- Navigation: LDS LiDAR (Pathfinder)
- Suction: 13,000 Pa Vormax
- Brush: HyperStream DuoBrush (anti-tangle, no hair wrapping)
- Mop: plate mop, 350ml water tank, 32 moisture levels
- Auto-empty: 5L bag station, ~150 days capacity
- App: DreameHome (EU region, Alibaba Cloud)

## Tools

- **dreame_tool(operation, param1, param2, payload)** - Single operation:
  - `status` — battery %, state, charging, cleaned area (m²), time (s)
  - `battery` — battery % only
  - `map` — LIDAR map: JSON with `raw_b64` (on successful cloud download) + optional `image` (base64 render from Tasshack decoder + `DreameVacuumMapRenderer`). Same as `GET /api/v1/map`. See `docs/MAP_AND_ROBOTICS.md`.
  - `start_clean` — start full clean ✅ confirmed
  - `stop` — stop cleaning
  - `pause` — pause cleaning
  - `go_home` - return to dock (uses the action ID of the Tasshack reference; not re-tested on the robot since it was corrected)
  - `find_robot` — play locator sound

- **dreame_help(category, topic)** — Drill-down help:
  - categories: status, map, control, connection, agentic

- **dreame_agentic_workflow(goal)** — High-level goal; LLM plans and executes
  sub-steps with a robot tool offering the operations of `dreame_tool` via SEP-1577 sampling.

## Prompts
- **dreame_quick_start()** — Setup, env vars, ref clone, MCP client config.
- **dreame_diagnostics()** — Diagnostic checklist.

## Operator rules

1. Always call `dreame_tool(operation='status')` before starting a clean to verify battery > 20%.
2. After `go_home`, check with `status` that the state becomes `returning`.
3. Prefer `dreame_agentic_workflow` for multi-step goals (e.g. "clean then dock").
4. Map **download** uses DreameHome (signed-URL path first). MQTT helps live updates but is not strictly required for a one-off map fetch if the cloud can resolve the file.
5. Without `DREAME_USER`/`DREAME_PASSWORD` every operation fails with the reason; nothing returns
   made-up data. The health endpoint shows the same reason.
6. Map rendering requires `py-mini-racer` + `numpy` + `Pillow`. If unavailable, `raw_b64` is
   returned instead of a rendered PNG.

## Known issues
- `go_home`: the action ID was corrected to the reference value (3,1), but docking has not been re-tested
- Map decode/render: signed-URL + Tasshack decoder path verified for r2566a; if only `raw_b64` appears, check `render_error` and Python deps
- Auth key not persisted — server re-auths on every restart (adds ~3s to startup)
