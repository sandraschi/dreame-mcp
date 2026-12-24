# dreame-operator — Dreame Robot Vacuum Operations

## What this server does

Control a Dreame D20 Pro Plus robot vacuum through the DreameHome cloud API
(and optionally local miio in hybrid mode). Provides device status telemetry,
LIDAR map retrieval with room/path/zone data, cleaning controls, and an
agentic workflow that plans multi-step cleaning goals via LLM sampling.

## Tools

### `dreame_tool(operation=...)` — portmanteau
- `status` — full telemetry: battery, state, cleaned area, cleaning time, charging, fan speed
- `battery` — battery percentage only
- `map` — LIDAR map summary: rooms, robot position, movement trail, restricted zones
- `export_dxf` - save the map as a DXF floor plan for CAD; returns the file path
- `start_clean`, `stop`, `pause`, `go_home`, `find_robot` — navigation & control

### `dreame_help(category=...)`
Multi-level help. Categories: `status`, `map`, `control`, `connection`, `agentic`.

### `dreame_agentic_workflow(goal=...)`
LLM plans and executes multi-step goals via MCP sampling (e.g. "check battery
and start cleaning if above 20%"). The planner calls back into `dreame_tool`.

### `dreame_shutdown()`
Gracefully disconnects the client and stops the server.

## Best practices

1. Start with `dreame_tool(operation='status')` to verify connectivity before control ops.
2. Use `dreame_agentic_workflow` for compound goals; use `dreame_tool` directly for single commands.
3. `map` may take up to 60s on slow cloud links — the server serializes map fetches.
4. Control commands go through the cloud unless the robot answered on the home network at connect
   (current D20 Pro Plus firmware does not).

## Configuration

- `DREAME_USER` / `DREAME_PASSWORD` / `DREAME_COUNTRY` — DreameHome cloud credentials (required for maps)
- `DREAME_DID` — optional device id (auto-discovered when a single device)
- `DREAME_IP` / `DREAME_TOKEN` - optional local miio (null-token trick when token blank; current D20 Pro Plus firmware does not answer on the LAN)
- `DREAME_MCP_PORT` — backend port (default 10894)
- `DREAME_REF_PATH` — path to the Tasshack dreame-vacuum reference clone

## LIDAR and mapping

- The turret on top holds a spinning laser that measures distances all around.
- It sees one flat slice about 10 cm above the floor. It misses cables, socks and other low things.
- It works in the dark. Glass, mirrors and very dark surfaces can confuse it.
- The robot builds the map and finds its own position on it at the same time (SLAM).
- The map is a grid of 5 x 5 cm cells: floor, wall or unknown.
- The map comes through the DreameHome cloud. A moving robot is asked for a new map each time;
  a robot at rest returns its last one.
- To see the map, open the LIDAR Map page of the webapp.
- On the picture: gray is wall, colored areas are rooms, the dark round marker is the robot, green
  is the dock, the line is the trail, white is unknown.
- Positions are in millimeters, x to the right, y up. The zero point is not the dock.
- Only "Room 1" on the map means it has not been divided into rooms yet.
- To add a no-go zone, a no-mop zone or a virtual wall, use the DreameHome app on the phone. The
  webapp only shows them; its LIDAR Map page cannot be edited.
- To divide or name rooms, or to keep maps of several floors, use the DreameHome app on the phone.
- For a good map: open all doors, let the first run finish, do not move the dock, keep the turret clean.
- The back-and-forth lanes a robot vacuum drives are called boustrophedon ("as the ox turns").
- CAD export: `dreame_tool(operation="export_dxf")` saves a DXF floor plan, or use the "DXF for CAD" button on the LIDAR Map page. Units are millimeters, layers WALLS and FLOOR, accurate to about 5 cm. There is no SVG or STEP export.

## Background: robot vacuums and their makers (as of December 2026)

History:
- 2001: Electrolux Trilobite, the first robot vacuum on sale. Expensive, sold little.
- 2002: iRobot (USA, founded 1990) released the Roomba and made robot vacuums popular.
- January 2024: Amazon gave up buying iRobot after opposition from regulators.
- December 2025: iRobot filed for bankruptcy (Chapter 11).
- January 2026: the Chinese company Picea, which already built Roombas for iRobot, became the
  owner of iRobot. Roomba is still sold.

Chinese companies dominate the market. The top five are Roborock, Dreame, Ecovacs, Xiaomi and
Mova. All five together shipped 75% of the world's robot vacuums in the second quarter of 2026
(IDC). Roborock is first with 23.7%; the shares of the other four are not known here.

Dreame: from Suzhou, founder Yu Hao, usually dated 2017, backed early by Xiaomi. It built robots
for Xiaomi and then sold its own. Mova is its sub-brand (2023). In December 2026 Dreame was short
of money, with reports of unpaid suppliers and staff; JD.com announced an investment on 22 December.
What this means for the DreameHome cloud, which this app needs, is not known.

Who really builds it (the name on the lid is often not the maker):
- Xiaomi 1C, 1T, Vacuum-Mop 2 Ultra and X10 Plus: made by Dreame.
- Xiaomi V1: made by Roborock.
- Xiaomi Vacuum-Mop P: made by Picea.
- Viomi V6 and Viomi SE: made by Picea.
- Cecotec Conga 3290 and 3790: made by Picea.
- Proscenic M6 Pro: made by Picea.
- Commodore CVR 200: made by Picea.
- IKOHS Netbot LS22: made by Picea.
- iRobot Roomba: many made by Picea. Shark and Eufy: some reportedly made by Picea.
- Eureka: a brand of Midea.
- Picea was called 3irobotix before. Its rebadged robots above are all the same model, CRL-200S.
- Own brands, not rebadges: Roborock, Ecovacs, Dreame, Narwal.

Sources: Valetudo supported robots list, IDC via Seoul Economic Daily (29 September 2026), iRobot
press release (23 January 2026), Caixin (23 December 2026), Wikipedia.

## REST endpoints

`GET /api/v1/health`, `GET /api/v1/status`, `GET /api/v1/map`,
`GET /api/v1/map/png` (PNG download), `POST /api/v1/control/{cmd}`,
`GET /api/v1/diagnostics`, `POST /api/v1/shutdown`, `GET /api/skills`,
`GET /api/llm/providers`, `POST /api/llm/chat`.
