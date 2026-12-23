# dreame-mcp — Claude Code Guide

## Overview
FastMCP 3.4 MCP server and webapp for Dreame robot vacuums via DreameHome cloud

## Standards
- FastMCP 3.4+ portmanteau tool pattern: tools use `operation` enum param
- Responses: structured dicts with `success`, `message`, domain-specific fields
- Two transports: stdio (`python -m dreame_mcp --mode stdio`) and streamable HTTP at `http://localhost:10894/mcp` (default mode)
- See [mcp-central-docs](https://github.com/sandraschi/mcp-central-docs) for fleet-wide coding standards

## Key Files
- `README.md` — full documentation
- `pyproject.toml` — build config and entry points
- `AGENTS.md` — OpenAI Codex agent context (if present)
