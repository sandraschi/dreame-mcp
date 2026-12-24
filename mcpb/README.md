# dreame-mcp (Claude Desktop bundle)

MCP server for Dreame robot vacuums via the DreameHome cloud.

## Usage

Open the `.mcpb` file with Claude Desktop and enter the login of the DreameHome phone app.
Dreame locks the account after 5 wrong passwords. The dashboard is not part of this bundle;
it comes with the [Windows app](https://github.com/sandraschi/dreame-mcp/releases/latest).

## Tools

- **dreame_tool**: status, battery, map, export_dxf, start_clean, stop, pause, go_home, find_robot

## Requirements

- uv (the bundle's `install.ps1` installs it when it is missing)

## Third-party code

`tasshack_ref/` holds files of [Tasshack/dreame-vacuum](https://github.com/Tasshack/dreame-vacuum)
v2.0.0b22, MIT license, see `tasshack_ref/LICENSE`.
