"""Turn the robot's occupancy grid into a DXF floor plan for CAD programs.

Layers, in millimeters, in the robot's own coordinates:
    WALLS  centerlines of the walls, open or closed polylines
    FLOOR  closed outlines of the floor the robot saw, holes included

The robot already turns its map so that walls run along the grid. Lines that
are nearly horizontal or vertical are therefore made exactly so.
"""

from __future__ import annotations

import io
import itertools
from typing import Any

import numpy as np
from ezdxf.filemanagement import new as new_dxf

Point = tuple[float, float]

TOLERANCE = 1.5  # cells a wall may wobble and still count as straight
MAX_GAP = 3  # cells of a dashed wall that get closed; doors are far wider
MIN_WALL = 6  # cells; smaller marks are chair legs and noise
MIN_FLOOR = 100  # cells; smaller floor patches are glimpses under furniture
MIN_HOLE = 16  # cells; smaller holes in the floor are filled

_AROUND = ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))


def _regions(mask: np.ndarray, diagonal: bool) -> list[list[tuple[int, int]]]:
    """Connected groups of cells."""
    steps = _AROUND if diagonal else _AROUND[::2]
    left = {(int(y), int(x)) for y, x in np.argwhere(mask)}
    groups = []
    while left:
        group = [left.pop()]
        for y, x in group:  # grows while it is walked
            for dy, dx in steps:
                cell = (y + dy, x + dx)
                if cell in left:
                    left.remove(cell)
                    group.append(cell)
        groups.append(group)
    return groups


def _keep_regions(mask: np.ndarray, smallest: int, diagonal: bool) -> tuple[np.ndarray, int]:
    """The mask without groups under `smallest` cells, and how many were dropped."""
    kept = np.zeros_like(mask)
    dropped = 0
    for group in _regions(mask, diagonal):
        if len(group) < smallest:
            dropped += 1
        else:
            kept[tuple(np.array(group).T)] = True
    return kept, dropped


def _close_gaps(walls: np.ndarray) -> np.ndarray:
    """Join two stretches of wall in one row or column with a short gap between them."""
    out = walls.copy()
    for source, target in ((walls, out), (walls.T, out.T)):
        for line, result in zip(source, target, strict=True):
            edges = np.flatnonzero(np.diff(np.concatenate(([0], line.astype(int), [0]))))
            runs = edges.reshape(-1, 2)
            for (a, b), (c, d) in itertools.pairwise(runs):
                if c - b <= MAX_GAP and b - a >= 3 and d - c >= 3:
                    result[b:c] = True
    return out


def _thin(walls: np.ndarray) -> np.ndarray:
    """Zhang-Suen thinning: walls become one cell wide."""
    img = np.pad(walls, 1).astype(np.uint8)
    while True:
        changed = False
        for first in (True, False):
            # Neighbors clockwise from the row above.
            n = [np.roll(img, (-dy, -dx), (0, 1)) for dy, dx in _AROUND]
            e, se, s, sw, w, nw, no, ne = n
            ring = [no, ne, e, se, s, sw, w, nw]
            count = sum(r.astype(int) for r in ring)
            turns = sum(((ring[i] == 0) & (ring[(i + 1) % 8] == 1)).astype(int) for i in range(8))
            if first:
                free = (no * e * s == 0) & (e * s * w == 0)
            else:
                free = (no * e * w == 0) & (no * s * w == 0)
            gone = (img == 1) & (count >= 2) & (count <= 6) & (turns == 1) & free
            if gone.any():
                img[gone] = 0
                changed = True
        if not changed:
            return img[1:-1, 1:-1].astype(bool)


def _wall_chains(walls: np.ndarray) -> list[list[tuple[int, int]]]:
    """Walk along thin walls, straight on at junctions, using every link once."""
    cells = {(int(y), int(x)) for y, x in np.argwhere(walls)}
    links: dict[tuple[int, int], set[tuple[int, int]]] = {c: set() for c in cells}
    for y, x in cells:
        for dy, dx in _AROUND:
            other = (y + dy, x + dx)
            # A diagonal counts only where no straight step goes the same way.
            if other in cells and (0 in (dy, dx) or not {(y + dy, x), (y, x + dx)} & cells):
                links[(y, x)].add(other)

    def walk(start: tuple[int, int]) -> list[tuple[int, int]]:
        chain = [start]
        while links[chain[-1]]:
            here = chain[-1]
            back = chain[max(0, len(chain) - 4)]
            heading = (here[0] - back[0], here[1] - back[1])
            step = max(
                sorted(links[here]),
                key=lambda c: (
                    ((c[0] - here[0]) * heading[0] + (c[1] - here[1]) * heading[1])
                    / float(np.hypot(c[0] - here[0], c[1] - here[1]))
                ),
            )
            links[here].remove(step)
            links[step].remove(here)
            chain.append(step)
        return chain

    chains = [walk(c) for c in sorted(cells) if len(links[c]) == 1]
    for c in sorted(cells):  # rings and what is left at junctions
        while links[c]:
            chains.append(walk(c))
    return [c for c in chains if len(c) > 1]


def _outlines(mask: np.ndarray) -> list[list[Point]]:
    """Closed outlines along the cell edges, as (x, y) corners."""
    padded = np.pad(mask, 1)
    following: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for y, x in np.argwhere(mask):
        y, x = int(y), int(x)
        # The floor stays on the left of every edge.
        if not padded[y, x + 1]:
            following.setdefault((x, y), []).append((x + 1, y))
        if not padded[y + 1, x + 2]:
            following.setdefault((x + 1, y), []).append((x + 1, y + 1))
        if not padded[y + 2, x + 1]:
            following.setdefault((x + 1, y + 1), []).append((x, y + 1))
        if not padded[y + 1, x]:
            following.setdefault((x, y + 1), []).append((x, y))
    loops = []
    while following:
        start = next(iter(following))
        loop = [start]
        while True:
            here = loop[-1]
            choices = following[here]
            if len(choices) > 1 and len(loop) > 1:
                # Two cells touch at this corner: turn left to stay on the same one.
                dx, dy = here[0] - loop[-2][0], here[1] - loop[-2][1]
                choices.sort(key=lambda c: c == (here[0] - dy, here[1] + dx))
            step = choices.pop()
            if not choices:
                del following[here]
            if step == start:
                break
            loop.append(step)
        loops.append([(float(x), float(y)) for x, y in loop])
    return loops


def _corners(points: np.ndarray) -> list[int]:
    """Douglas-Peucker: indices of the points that must stay."""
    keep = {0, len(points) - 1}
    todo = [(0, len(points) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        line = points[b] - points[a]
        rest = points[a + 1 : b] - points[a]
        length = float(np.hypot(*line))
        off = (
            np.abs(line[0] * rest[:, 1] - line[1] * rest[:, 0]) / length if length else np.hypot(rest[:, 0], rest[:, 1])
        )
        worst = int(np.argmax(off))
        if off[worst] > TOLERANCE:
            keep.add(a + 1 + worst)
            todo += [(a, a + 1 + worst), (a + 1 + worst, b)]
    return sorted(keep)


def _straighten(chain: list[Point], closed: bool) -> list[Point]:
    """Few corners, and exact horizontals and verticals."""
    points = np.array(chain, dtype=float)
    if closed:
        # Start at a real corner, so that no wall is cut in two.
        middle = points.mean(axis=0)
        points = np.roll(points, -int(np.argmax(np.hypot(*(points - middle).T))), axis=0)
        points = np.vstack([points, points[:1]])
    index = _corners(points)

    # Each side: axis (0 = x is fixed, 1 = y is fixed, None = slanted), where, weight, ends.
    sides: list[list[Any]] = []
    for a, b in itertools.pairwise(index):
        dx, dy = np.abs(points[b] - points[a])
        axis = 1 if dy <= max(1.0, dx * 0.15) and dx > dy else 0 if dx <= max(1.0, dy * 0.15) and dy > dx else None
        where = float(np.median(points[a : b + 1, axis])) if axis is not None else 0.0
        side = [axis, where, b - a, points[a].copy(), points[b].copy()]
        last = sides[-1] if sides else None
        if last and axis is not None and last[0] == axis and abs(last[1] - where) <= 1.0:
            last[1] = (last[1] * last[2] + where * side[2]) / (last[2] + side[2])
            last[2] += side[2]
            last[4] = side[4]
        else:
            sides.append(side)

    def on(side: list[Any], point: np.ndarray) -> np.ndarray:
        moved = point.copy()
        if side[0] is not None:
            moved[side[0]] = side[1]
        return moved

    out: list[np.ndarray] = [] if closed else [on(sides[0], sides[0][3])]
    pairs = list(itertools.pairwise(sides)) + ([(sides[-1], sides[0])] if closed else [])
    for one, two in pairs:
        corner = one[4]
        if one[0] is not None and one[0] == two[0]:
            out += [on(one, corner), on(two, corner)]  # a step between two parallel sides
        else:
            out.append(on(two, on(one, corner)))
    if not closed:
        out.append(on(sides[-1], sides[-1][4]))

    result: list[Point] = []
    for p in out:
        point = (float(p[0]), float(p[1]))
        if not result or result[-1] != point:
            result.append(point)
    if closed and len(result) > 1 and result[0] == result[-1]:
        result.pop()
    return result


def trace_plan(grid: dict[str, Any]) -> dict[str, Any]:
    """Walls and floor outlines in millimeters, from the grid of `get_map(include_grid=True)`."""
    cells = np.array(grid["data"]).reshape(grid["height"], grid["width"])[::-1]  # y grows upwards
    size = grid["resolution"] * 1000
    left, bottom = grid["origin"][0] * 1000, grid["origin"][1] * 1000

    def to_mm(points: list[Point], shift: float) -> list[Point]:
        return [(round(left + (x + shift) * size, 1), round(bottom + (y + shift) * size, 1)) for x, y in points]

    walls, small = _keep_regions(_close_gaps(cells == 100), MIN_WALL, diagonal=True)
    wall_lines = []
    for chain in _wall_chains(_thin(walls)):
        closed = len(chain) > 3 and chain[0] == chain[-1]
        points = [(float(x), float(y)) for y, x in (chain[:-1] if closed else chain)]
        line = to_mm(_straighten(points, closed), 0.5)
        if closed and len(line) < 3:
            closed = False
        if len(line) > 1:
            wall_lines.append({"points": line, "closed": closed})

    floor, _ = _keep_regions(cells == 0, MIN_FLOOR, diagonal=False)
    holes, _ = _keep_regions(~floor, MIN_HOLE, diagonal=True)
    floor = ~holes
    outlines = [to_mm(_straighten(loop, True), 0.0) for loop in _outlines(floor)]
    return {
        "walls": wall_lines,
        "floor": [o for o in outlines if len(o) > 2],
        "floor_m2": round(float((cells == 0).sum()) * (size / 1000) ** 2, 1),
        "small_marks_left_out": small,
    }


def plan_to_dxf(plan: dict[str, Any]) -> bytes:
    """DXF R2000 with the layers WALLS and FLOOR, units millimeters."""
    doc = new_dxf("R2000", units=4)
    doc.layers.add("WALLS", color=7)
    doc.layers.add("FLOOR", color=8)
    space = doc.modelspace()
    for wall in plan["walls"]:
        space.add_lwpolyline(wall["points"], close=wall["closed"], dxfattribs={"layer": "WALLS"})
    for outline in plan["floor"]:
        space.add_lwpolyline(outline, close=True, dxfattribs={"layer": "FLOOR"})
    out = io.StringIO()
    doc.write(out)
    return out.getvalue().encode(doc.output_encoding, errors="dxfreplace")
