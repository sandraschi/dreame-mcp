# LIDAR and mapping

How the Dreame D20 Pro Plus finds its way, what its map contains, and how to read it.
For the JSON fields and the ROS2 export see [Map data and fleet robotics](MAP_AND_ROBOTICS.md).

## How the robot sees

- The round turret on top holds a **laser distance sensor (LDS)**, a simple form of LIDAR. It
  spins and measures the distance to whatever the laser hits, all around the robot.
- It measures in **one flat slice**, at the height of the turret (roughly 10 cm above the floor).
  Walls, furniture legs and doors show up. Cables, socks and thresholds below the slice do not.
- It needs no light, so the robot also finds its way in the dark.
- Lower things are left to the front obstacle sensor, the bumper and the cliff sensors. Sources
  disagree on the front sensor of this model (single-line laser or 3D structured light), so do not
  rely on it for cables or pet mess.

Laser sensors have typical weak spots: glass and mirrors (the beam passes through or is
reflected), very dark or shiny surfaces, and furniture that is lower than the turret.

## How it builds the map

The robot compares each laser scan with the ones before it. From that it works out both where the
walls are and where it is itself. The technique is called **SLAM** (simultaneous localization and
mapping). The wheels and the scan together keep the position from drifting.

The result is a grid. Each cell is **5 x 5 cm** and is either floor, wall or unknown.

If the robot is carried to another place, or furniture has moved a lot, it first has to find itself
again on the map. Until then its position is unknown, and this app reports it as `null`.

## The path it drives

Robot vacuums usually drive along the edges of an area first and then fill it with parallel
back-and-forth lanes. That lane pattern is called **boustrophedon**, Greek for "as the ox turns"
when ploughing; early Greek texts were written in the same alternating way. In robotics the task is
*coverage path planning*. The classic method, *boustrophedon cellular decomposition*
([Choset and Pignon, 1997](https://www.ri.cmu.edu/publications/coverage-path-planning-the-boustrophedon-decomposition)),
splits the floor into cells without obstacles and mows each cell in lanes.

Dreame does not publish which method this robot uses. The trail on the map shows the lanes it drove.

## How the map reaches this app

1. The robot uploads its map to the DreameHome cloud. It does not send it over the home network.
2. **While the robot moves**, this app asks it for a new map on each request (about 3 seconds).
3. **At rest**, the robot returns its last map. `captured_at` tells how old it is.
4. The app decodes the map with the Tasshack code and draws the picture.

A map only exists after the robot has cleaned or mapped at least once.

## Reading the picture

Open **LIDAR Map** in the webapp, or `http://localhost:10894/api/v1/map/png`.

| On the picture | Meaning |
|---|---|
| Gray outline | Walls and other things the laser hit |
| Colored area with a label | A room, as the robot has divided the map |
| Dark round marker | The robot |
| Green marker | The dock |
| Line | The trail of the current clean |
| White | Unknown: never seen, or outside |

Ragged edges and small islands are normal. They are chair legs, plants and glimpses through doors.

**Only "Room 1"?** Then the map has not been divided yet. Do that in the DreameHome app; the
rooms then show up here too.

## Reading the numbers

`GET /api/v1/map` returns `map_data`:

- **Positions** (`robot_position`, `charger_position`, `path`, zones) are in **millimeters**, x to
  the right and y up. The zero point is set by the robot and is not the dock.
- **`dimensions`** gives the size in cells (`width`, `height`), the cell size (`grid_size`, 50 mm)
  and the position of the lower left corner (`left`, `top`) in millimeters.
- From a position to a cell: `column = (x - left) / grid_size`, `row from the bottom = (y - top) / grid_size`.
- **Size of the map** in meters: `width * grid_size / 1000` by `height * grid_size / 1000`. This is
  the whole rectangle, not the floor area.
- **`rooms`** is the number of rooms.

Example: with `left` = -5000 and `grid_size` = 50, a robot at x = 1000 is in column 120.

## What you can and cannot do here

| Task | Where |
|---|---|
| See the map, robot, trail and zones | This app |
| Use the map in ROS2 (PGM and YAML) | This app, see [Map data and fleet robotics](MAP_AND_ROBOTICS.md) |
| Save the map as a floor plan for CAD (DXF) | This app |
| Divide, merge and name rooms | DreameHome app |
| Draw no-go zones, no-mop zones and virtual walls | DreameHome app |
| Keep maps of several floors | DreameHome app |
| Clean one room or zone | DreameHome app (planned here) |

## Into a CAD program

The app traces the map into a DXF floor plan. Three ways to get it:

- **Webapp:** "DXF for CAD" on the LIDAR Map page.
- **MCP:** `dreame_tool(operation="export_dxf")` saves the file on the computer that runs the server,
  in `dreame-maps` in the home folder. `param1` sets another path. An existing file is never replaced.
- **REST:** `GET /api/v1/map/dxf`

| Layer | Content | Good for |
|---|---|---|
| `WALLS` | Centerlines of the walls | Programs that give a line a thickness, such as `qcad-mcp` |
| `FLOOR` | Closed outlines of the floor, with holes | Solids and areas, such as in FreeCAD |

Units are millimeters, in the robot's own coordinates. The app makes walls that wobble by one cell
straight, closes gaps of up to 15 cm in a straight wall and leaves out small marks such as chair legs.
Doors stay open. The laser sees a closed door as a wall.

Tested with a real map: `qcad-mcp` (`plan` tool, `extrude`) made 3D walls from it, and FreeCAD read
the `FLOOR` layer as one solid with the right area. For FreeCAD, hide or delete `WALLS` first: closed
rings on that layer become extra solids.

There is no SVG or STEP export. For an exact copy of the grid use `GET /api/v1/map/pgm`
(1 pixel is 5 cm), and `/api/v1/map/yaml` for its scale and origin.

How far to trust it: walls are accurate to about one cell (5 cm) at best. Furniture that reaches the
laser counts as wall, and there are no door, window or ceiling heights. It is a good base for a
furniture plan, not for ordering a fitted kitchen.

## Tips for a good map

- Let the first run finish. Open all doors and pick up cables first.
- Leave the dock where it is. The robot expects to start from there.
- Keep the turret clean and free. A towel or a curtain on it blinds the robot.
- Put no-go zones in front of mirrors, glass and cables that cause trouble.

## Sources

Checked in this repo and on the robot: cloud path, refresh while moving, cell size, axes, units and
fields. From a third-party [review of the D20 Pro+](https://robot-review.com/reviews/dreame-d20-pro-plus/):
the spinning LIDAR, the height of the slice and maps of several floors. The weak spots and tips
are general to laser robots and were not tested on this one.
