# Installation

## Windows app (recommended)

1. Download `dreame-mcp-0.3.0-setup.exe` from the [Releases page](https://github.com/sandraschi/dreame-mcp/releases/latest) and run it. It installs for your user only and needs no administrator.
2. The installer is not signed, so Windows SmartScreen warns you: click **More info > Run anyway**.
3. Start **Dreame MCP** from the Start menu, open **Settings** and enter the login of the DreameHome phone app under *Robot connection*. Dreame locks the account after 5 wrong passwords.

The login is stored as plain text in `%LOCALAPPDATA%\dreame-mcp\.env`. Uninstalling the app leaves this file; delete it yourself if you want it gone. The chat needs [Ollama](https://ollama.com), which is not part of the installer.

MCP clients connect to `http://127.0.0.1:11326/mcp` while the app runs.

## Claude Desktop only

This installs the MCP server into Claude Desktop, without the dashboard. Restart Claude Desktop afterwards and enter the DreameHome login under *Settings > Extensions > dreame-mcp*:

```powershell
irm https://github.com/sandraschi/dreame-mcp/releases/latest/download/install.ps1 | iex
```

Or download `dreame-mcp-0.3.0.mcpb` from the Releases page and open it with Claude Desktop.

---

## From source

### With `just`

```powershell
# Install just if you don't have it
winget install Casey.Just    # Windows
# scoop install just          # Windows (alternative)
# brew install just           # macOS
# sudo apt install just       # Debian/Ubuntu
# cargo install just          # Linux (Rust)

git clone https://github.com/sandraschi/dreame-mcp
cd dreame-mcp
just
```

`just` lists all recipes. Then:

1. Install all dependencies:
   ```powershell
   just bootstrap
   ```
2. Clone the Tasshack dreame-vacuum reference repo (protocol + map layer). Use the tag `v2.0.0b22`: newer releases (checked with v2.0.5) do not load here.
   ```powershell
   git clone --branch v2.0.0b22 https://github.com/Tasshack/dreame-vacuum D:\Dev\repos\external\tasshack_dreame_vacuum_ref
   ```
   This is the default path. If you use another one, set `DREAME_REF_PATH` accordingly.
3. Copy `.env.example` to `.env` and fill in your details:
   ```ini
   DREAME_USER=your@email.com
   DREAME_PASSWORD=yourpassword
   DREAME_COUNTRY=eu
   ```
   Dreame locks the account after 5 wrong passwords. Use exactly the password of the phone app.
4. Start backend and webapp together:
   ```powershell
   just serve
   ```
   Without `just`, run `.\webapp\start.ps1`. The dashboard is at `http://localhost:10895`.

You need Git, [uv](https://docs.astral.sh/uv/) and Node.js as well. `just test` runs the mocked test suite.

> **Why not `pip install`?** MCP servers bundle webapps, configs, project scaffolding, and tooling that a flat Python package can't deliver. PyPI offers no safety advantage: it doesn't audit packages either. `just` gives you the complete, ready-to-run stack.

---

### Without `just`

If you prefer not to use `just`:

1. Install [Python 3.12+](https://python.org) and [uv](https://docs.astral.sh/uv/)
2. Clone and enter the repo:
   ```powershell
   git clone https://github.com/sandraschi/dreame-mcp
   cd dreame-mcp
   ```
3. Clone the reference repo, which holds the robot protocol, and create your `.env` (see [above](#with-just)):
   ```powershell
   git clone --branch v2.0.0b22 https://github.com/Tasshack/dreame-vacuum D:\Dev\repos\external\tasshack_dreame_vacuum_ref
   copy .env.example .env
   ```
4. Install dependencies:
   ```powershell
   uv sync --all-extras
   ```
5. Start the server:
   ```powershell
   # stdio mode (for MCP clients like Claude Desktop)
   uv run python -m dreame_mcp --mode stdio

   # HTTP mode (for web dashboard)
   uv run uvicorn dreame_mcp.server:app --port 10894
   ```

6. (optional) Start the frontend:
   ```powershell
   cd webapp
   npm install
   npm run dev
   ```

7. Open the dashboard at `http://localhost:10895`. The backend API is at `http://localhost:10894/docs`, and MCP over HTTP at `http://localhost:10894/mcp`.

---

## Troubleshooting

| Issue | Fix |
|---|---|
| `just` not found | Install via `winget install Casey.Just`, `scoop install just`, or `brew install just` |
| Port conflict | Stop the program that uses port 10894 or 10895; see [Troubleshooting](docs/TROUBLESHOOTING.md) |
| Dependencies out of sync | `uv sync --all-extras` |
| Something else | [Open a GitHub issue](https://github.com/sandraschi/dreame-mcp/issues) |

---

*See the main [README](README.md) for feature overview and documentation.*
