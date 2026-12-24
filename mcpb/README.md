# dreame-mcp (MCPB Bundle)

FastMCP 3.4 MCP server and webapp for Dreame robot vacuums via DreameHome cloud

## Usage

Add to `claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "dreame-mcp": {
      "command": "uv",
      "args": ["run", "--directory", "${__dirname}", "python", "-m", "dreame_mcp", "--mode", "stdio"],
      "env": { "PYTHONPATH": "${__dirname}/src" }
    }
  }
}
```

## Tools

- **dreame_tool**: status, battery, map, export_dxf, start_clean, stop, pause, go_home, find_robot

## Requirements

- Python 3.12+
- uv
