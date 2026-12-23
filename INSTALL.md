# Installation

## 🚀 Quick Start (recommended)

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

`just` lists all recipes. Then run:

```powershell
just bootstrap   # install all dependencies
just serve       # start backend and webapp
```

> **Why not `pip install`?** MCP servers bundle webapps, configs, project scaffolding, and tooling that a flat Python package can't deliver. PyPI offers no safety advantage — it doesn't audit packages either. `just` gives you the complete, ready-to-run stack.

---

## 🐌 Traditional Setup

If you prefer not to use `just`:

1. Install [Python 3.12+](https://python.org) and [uv](https://docs.astral.sh/uv/)
2. Clone and enter the repo:
   ```powershell
   git clone https://github.com/sandraschi/dreame-mcp
   cd dreame-mcp
   ```
3. Clone the reference repo, which holds the robot protocol, and create your `.env` (see [README](README.md#quick-start)):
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

## ❓ Troubleshooting

| Issue | Fix |
|---|---|
| `just` not found | Install via `winget install Casey.Just`, `scoop install just`, or `brew install just` |
| Port conflict | Stop the program that uses port 10894 or 10895; see [Troubleshooting](docs/TROUBLESHOOTING.md) |
| Dependencies out of sync | `uv sync --all-extras` |
| Something else | [Open a GitHub issue](https://github.com/sandraschi/dreame-mcp/issues) |

---

*See the main [README](README.md) for feature overview and documentation.*
