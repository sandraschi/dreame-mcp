# Build log

Problems found while building the packages, and their fixes. Newest first.

## 2026-12-24 - 0.3.0, first release

### Found in the audit before the build

| # | Problem | Fix |
|---|---------|-----|
| 1 | The server needs the Tasshack files, and an installed copy had no way to get them: it looked in `D:\Dev\repos`. | `scripts/stage_tasshack.py` copies the six needed files and the MIT license from the tagged commit into both packages. |
| 2 | The Settings page wrote the login next to the code. In the frozen app that is a temporary folder, gone at the next start. | `paths.py`: installed copies use `%LOCALAPPDATA%\dreame-mcp\.env`. |
| 3 | The app used the port of a source checkout (10894) and would have stopped that backend at every start. | Own port 11326, claimed as `dreame-mcp-native`. |
| 4 | `free_port` in `backend.rs` had an escaped `$_`, so stopping a program by port did nothing. | Escape removed. |
| 5 | The spec dropped all package metadata, but the server reads its own version from it at import. | `copy_metadata` for the packages that need it. |
| 6 | `run_server.py --stdio` did not connect to the robot, and `console=False` leaves no usable stdio. | It calls the normal entry point; `console=True`, started without a window by the app. |
| 7 | Both manifests used `${PWD}`, which Claude Desktop passes on literally. | `${__dirname}`, and `user_config` for the login. |
| 8 | `scripts/mcpb-pack.ps1` packed the repo root. | Shim to the fleet pack script. |
| 9 | Freeing the port blocked the window for seconds at start. | The backend starts on its own thread. |
| 10 | The backend had no request log, so the installer test could not prove that pages reach it. | `GET /api/v1/request-log`. |

### Found by the trial builds

| # | Problem | Fix |
|---|---------|-----|
| 11 | PyInstaller stopped: `wheel` was in `excludes`, but setuptools carries its own copy under that name. | Removed from `excludes`. |
| 12 | The backend reported version 0.2.0 from stale package metadata. | `build.ps1` runs `uv sync --frozen` first. |
| 13 | A Tasshack clone on the PC was preferred to the bundled files, which would have hidden a broken bundle. | Bundled files come first. |
| 14 | The Help page showed the device ID of the development robot, and the "not configured" message asked for an edit of `.env`. Both were only visible in the screenshots of the installer test. | ID removed; the message names the Settings page. |

### Known leftovers

- `src-tauri/` is an older, unused copy of the installer shell; `native/` is the one that is built.
- The prompt files in `mcpb/assets/prompts` are unwritten templates and stay out of the bundle.
- The installer is not signed.
