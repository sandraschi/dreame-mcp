"""Entry point of the packaged backend (PyInstaller).

* default: web server with REST and MCP at /mcp. The Windows app starts it like this.
* ``--stdio`` or ``MCP_TRANSPORT=stdio``: MCP over stdio, for an MCP client that starts
  the installed backend itself. Logs go to stderr; stdout carries JSON-RPC only.
"""

import _datetime  # noqa: F401  (PyInstaller misses these two when they are imported late)
import _strptime  # noqa: F401
import os
import sys

import mcp.types  # noqa: F401  (must load before fastmcp in a frozen build)

from dreame_mcp.server import main

if __name__ == "__main__":
    stdio = "--stdio" in sys.argv[1:] or os.environ.get("MCP_TRANSPORT", "").lower() == "stdio"
    sys.argv = [sys.argv[0], "--mode", "stdio" if stdio else "http"]
    main()
