"""Agentic workflow for Dreame robot vacuum (FastMCP 3.1 / SEP-1577).

Hands the goal to the client's LLM together with one tool, robot(), which the
LLM calls through ctx.sample() to read from or command the robot.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastmcp import Context
from pydantic import Field

from .portmanteau import _DreameOperation, dreame_tool, fetch_status_data
from .state import _state

logger = logging.getLogger("dreame-mcp.agentic")


async def robot(operation: _DreameOperation) -> str:
    """Read from or command the robot vacuum.

    status, battery and map only read. export_dxf saves the map as a floor plan
    file for CAD. start_clean, stop, pause, go_home
    (return to the dock) and find_robot (play a sound) make it act.
    """
    return await dreame_tool(operation=operation)


async def dreame_agentic_workflow(
    goal: Annotated[
        str, Field(description="Natural language goal, e.g. 'check battery and start cleaning if above 20%'.")
    ],
    ctx: Annotated[Context, Field(description="FastMCP sampling context (auto-injected).")],
) -> str:
    """Achieve a high-level Dreame robot vacuum goal via LLM planning (SEP-1577 sampling).

    The client's LLM receives the goal, a status snapshot and a robot tool with
    the operations of dreame_tool. The client must support MCP sampling with
    tools; with one that does not, call dreame_tool directly.

    ## Return Format
    Markdown summary of the planned steps and outcome, or "Workflow failed: <err>"
    when sampling is unavailable.

    ## Examples
    dreame_agentic_workflow(goal="check battery and start cleaning if above 20%")
    """
    # Build a concise status snapshot to give the planner context
    try:
        status_result = await fetch_status_data(_state.get("client"))
        status_summary = (
            f"battery={status_result.get('battery', '?')}%, "
            f"state={status_result.get('state', '?')}, "
            f"charging={status_result.get('is_charging', '?')}"
        )
    except Exception:
        status_summary = "status unavailable"

    prompt = (
        f"Current robot status: {status_summary}\n\n"
        f"Goal: {goal}\n\n"
        "Call the robot tool to achieve the goal, one step at a time, and send only the "
        "commands the goal asks for. Then summarize what the tool results show. "
        "Report a step as done only if you called the tool and it said so."
    )

    try:
        result = await ctx.sample(prompt, tools=[robot])
        text = getattr(result, "text", None)
        return text or str(result)
    except Exception as e:
        logger.warning("Agentic workflow unavailable: %s", e)
        return f"Workflow failed: {e}"
