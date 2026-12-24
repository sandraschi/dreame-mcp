"""The DXF floor plan matches the grid it was traced from. Offline."""

from __future__ import annotations

import io

import numpy as np
import pytest
from ezdxf.filemanagement import read as read_dxf
from fastapi.testclient import TestClient

from dreame_mcp import server
from dreame_mcp.map_dxf import plan_to_dxf, trace_plan
from dreame_mcp.portmanteau import dreame_tool
from dreame_mcp.state import _state


def make_grid(cells: np.ndarray) -> dict:
    """cells[y][x] with y growing upwards, as on the robot's map."""
    return {
        "data": cells[::-1].ravel().tolist(),
        "width": cells.shape[1],
        "height": cells.shape[0],
        "resolution": 0.05,
        "origin": (-1.0, 2.0, 0.0),
    }


def room(noise: bool = False) -> np.ndarray:
    """A 3 m x 2 m room with one-cell walls and a 0.8 m door at the bottom."""
    cells = np.full((50, 70), -1)
    cells[4:46, 4:66] = 100
    cells[5:45, 5:65] = 0
    cells[4, 20:36] = 0
    if noise:
        cells[45, 30:33] = 0  # a short gap in the top wall
        cells[46, 40:50] = 100  # the top wall wobbles by one cell
        cells[45, 40:50] = 0
        cells[20, 20] = 100  # chair leg
    return cells


def bounds(points):
    x, y = zip(*points, strict=True)
    return min(x), min(y), max(x), max(y)


@pytest.mark.parametrize("noise", [False, True])
def test_a_room_becomes_one_wall_line_with_its_door_open(noise):
    plan = trace_plan(make_grid(room(noise)))
    assert len(plan["walls"]) == 1
    wall = plan["walls"][0]
    assert not wall["closed"]
    assert len(wall["points"]) == 6
    # Centers of the wall cells: x 4 and 65, y 4 and 45, 50 mm each, from (-1000, 2000).
    assert bounds(wall["points"]) == pytest.approx((-775, 2225, 2275, 4275), abs=20)
    for a, b in zip(wall["points"][:-1], wall["points"][1:], strict=True):
        assert a[0] == b[0] or a[1] == b[1], "walls along the grid stay exactly straight"
    ends = sorted(p[0] for p in (wall["points"][0], wall["points"][-1]))
    assert ends[1] - ends[0] == pytest.approx(850, abs=60), "the door is not closed"


def test_the_floor_is_a_closed_outline_and_small_marks_are_counted():
    plan = trace_plan(make_grid(room(noise=True)))
    assert plan["small_marks_left_out"] == 1
    assert len(plan["floor"]) == 1
    x, y = np.array(plan["floor"][0]).T
    area = float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum() / 2e6)
    assert area == pytest.approx(6.0, abs=0.2)


def test_a_slanted_wall_stays_slanted():
    cells = np.full((60, 60), -1)
    for i in range(40):
        cells[10 + i, 10 + i] = 100
    (wall,) = trace_plan(make_grid(cells))["walls"]
    assert len(wall["points"]) == 2
    (ax, ay), (bx, by) = wall["points"]
    assert abs(bx - ax) == pytest.approx(1950) and abs(by - ay) == pytest.approx(1950)


def test_an_island_is_a_hole_in_the_floor():
    cells = room()
    cells[20:28, 30:40] = -1
    plan = trace_plan(make_grid(cells))
    assert len(plan["floor"]) == 2


def test_an_empty_map_gives_an_empty_plan():
    plan = trace_plan(make_grid(np.full((10, 10), -1)))
    assert plan["walls"] == [] and plan["floor"] == []


def test_the_file_is_valid_dxf_in_millimeters():
    raw = plan_to_dxf(trace_plan(make_grid(room())))
    doc = read_dxf(io.StringIO(raw.decode("cp1252")))
    assert not doc.audit().has_errors
    assert doc.units == 4
    layers = [e.dxf.layer for e in doc.modelspace()]
    assert layers.count("WALLS") == 1 and layers.count("FLOOR") == 1


class Robot:
    connected = True

    async def get_map(self, include_grid=False):
        return {"success": True, "grid": make_grid(room())} if include_grid else {"success": True}


@pytest.fixture
def robot(monkeypatch):
    monkeypatch.setitem(_state, "client", Robot())


def test_the_download(robot):
    r = TestClient(server.app).get("/api/v1/map/dxf")
    assert r.status_code == 200
    assert "dreame_map.dxf" in r.headers["content-disposition"]
    assert b"WALLS" in r.content


async def test_the_tool_saves_a_file_and_says_where(robot, tmp_path):
    target = tmp_path / "flat.dxf"
    answer = await dreame_tool(operation="export_dxf", param1=str(target))
    assert str(target) in answer
    assert b"WALLS" in target.read_bytes()


async def test_the_tool_never_replaces_a_file_or_writes_other_types(robot, tmp_path):
    target = tmp_path / "flat.dxf"
    target.write_text("mine")
    assert "already exists" in await dreame_tool(operation="export_dxf", param1=str(target))
    assert target.read_text() == "mine"
    other = tmp_path / "flat.bat"
    assert ".dxf" in await dreame_tool(operation="export_dxf", param1=str(other))
    assert not other.exists()


async def test_the_tool_uses_the_home_folder_by_default(robot, tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    await dreame_tool(operation="export_dxf")
    assert len(list((tmp_path / "dreame-maps").glob("dreame_map_*.dxf"))) == 1


async def test_without_a_robot_the_tool_gives_the_reason(monkeypatch):
    monkeypatch.setitem(_state, "client", None)
    assert "ERROR" in await dreame_tool(operation="export_dxf")
