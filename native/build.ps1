$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$RepoName = Split-Path -Leaf $Root
$Triple = "x86_64-pc-windows-msvc"
$ResourceDir = "$PSScriptRoot\resources"
$DevDir = "$PSScriptRoot\binaries"
New-Item -ItemType Directory -Force -Path $ResourceDir, $DevDir | Out-Null

Write-Host "=== ${RepoName} Tauri Release Build ===" -ForegroundColor Cyan

# Refreshes the package metadata too: the backend reports the version it finds there.
Push-Location $Root
uv sync --frozen
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }
Pop-Location

# Step 1: TypeScript lint gate + frontend build
$frontendDirs = @("web_sota", "webapp/frontend", "webapp")
foreach ($dir in $frontendDirs) {
    $frontend = Join-Path $Root $dir
    if (Test-Path "$frontend\package.json") {
        Write-Host "-> [1/4] Building frontend ($dir)..." -ForegroundColor Yellow
        Push-Location $frontend
        npm install --silent 2>$null

        Write-Host "  tsc --noEmit..." -ForegroundColor Gray
        $tscOut = npx tsc --noEmit 2>&1
        $tscExit = $LASTEXITCODE
        if ($tscExit -ne 0) {
            Write-Host "  TypeScript compilation FAILED - fix errors before building NSIS" -ForegroundColor Red
            Write-Host $tscOut
            throw "TypeScript compilation failed - fix all errors before building NSIS installer"
        }

        # The installed app has its own backend port: same value as backend.rs BACKEND_PORT.
        $env:VITE_DREAME_API_BASE = "http://127.0.0.1:11326"
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
        Pop-Location
        break
    }
}

# Step 2: PyInstaller backend (onefile)
Write-Host "-> [2/4] PyInstaller backend..." -ForegroundColor Yellow
$specFile = "$Root\${RepoName}-backend.spec"
if (Test-Path $specFile) {
    Push-Location $Root
    # Patch fastmcp to not crash on missing metadata (dist-info stripped below)
    $fm = "$Root\.venv\Lib\site-packages\fastmcp\__init__.py"
    if (Test-Path $fm) {
        $c = Get-Content $fm -Raw
        if ($c -match 'except PackageNotFoundError:\s+    __version__ = _version\("fastmcp"\)') {
            $c = $c -replace 'except PackageNotFoundError:\s+    __version__ = _version\("fastmcp"\)', 'except PackageNotFoundError:
    try:
        __version__ = _version("fastmcp")
    except PackageNotFoundError:
        __version__ = "0.0.0"'
            Set-Content $fm -Value $c -Encoding utf8
            Write-Host "  Patched fastmcp metadata fallback" -ForegroundColor Yellow
        }
    }
    # PyInstaller MUST run from the project venv, not `uv run pyinstaller` --
    # that resolves to the isolated global uv-tool environment (no project
    # packages visible there), so copy_metadata("fastmcp") in the spec file
    # silently fails and the frozen exe crashes with PackageNotFoundError at
    # import time. See TAURI_PRODUCTION_PITFALLS.md sec 13 #12-13.
    $pyiExe = "$Root\.venv\Scripts\pyinstaller.exe"
    if (-not (Test-Path $pyiExe)) { throw "pyinstaller missing from project venv - run: uv sync" }
    & "$Root\.venv\Scripts\python.exe" "$Root\scripts\stage_tasshack.py"
    if ($LASTEXITCODE -ne 0) { throw "Staging the Tasshack files failed" }
    Remove-Item "$Root\dist\${RepoName}-backend.exe" -Force -ErrorAction SilentlyContinue
    & $pyiExe "$specFile" --clean --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
    Pop-Location
} else {
    Write-Host "  WARNING: spec file not found at $specFile - using existing backend exe if present" -ForegroundColor DarkYellow
}

# Step 3: Embed in Tauri resources (+ dev fallback)
Write-Host "-> [3/4] Embedding backend..." -ForegroundColor Yellow
$src = "$Root\dist\${RepoName}-backend.exe"
if (-not (Test-Path $src)) { throw "Backend exe not found at $src - PyInstaller step failed" }
# tauri.conf.json bundles .env.example only. The real .env holds the Dreame login and must never ship.
Remove-Item "$ResourceDir\.env" -Force -ErrorAction SilentlyContinue
Copy-Item "$Root\.env.example" "$ResourceDir\.env.example" -Force

# Smoke test of the frozen backend, with an empty settings folder so that it never logs in to Dreame.
Write-Host "  Smoke-testing the frozen backend..." -ForegroundColor Yellow
$smokeDir = Join-Path ([IO.Path]::GetTempPath()) ("dreame-smoke-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $smokeDir | Out-Null
$saved = @{}
foreach ($k in "LOCALAPPDATA", "DREAME_MCP_PORT", "DREAME_USER", "DREAME_PASSWORD", "DREAME_IP") { $saved[$k] = [Environment]::GetEnvironmentVariable($k) }
$proc = $null
try {
    $env:LOCALAPPDATA = $smokeDir; $env:DREAME_USER = ""; $env:DREAME_PASSWORD = ""; $env:DREAME_IP = ""
    & "$Root\.venv\Scripts\python.exe" "$Root\scripts\smoke_stdio.py" $src --stdio
    if ($LASTEXITCODE -ne 0) { throw "Frozen backend: MCP handshake over stdio failed" }
    $env:DREAME_MCP_PORT = "11999"
    $proc = Start-Process -FilePath $src -WorkingDirectory $smokeDir -WindowStyle Hidden -PassThru -RedirectStandardError "$smokeDir\err.log"
    $health = $null
    for ($i = 0; $i -lt 30 -and -not $health; $i++) {
        Start-Sleep -Seconds 2
        if ($proc.HasExited) { throw "Frozen backend exited ($($proc.ExitCode)):`n$(Get-Content "$smokeDir\err.log" -Raw)" }
        try { $health = Invoke-RestMethod "http://127.0.0.1:11999/api/v1/health" -TimeoutSec 5 } catch { }
    }
    if (-not $health) { throw "Frozen backend did not answer within 60 s:`n$(Get-Content "$smokeDir\err.log" -Raw)" }
    Invoke-RestMethod "http://127.0.0.1:11999/api/v1/diagnostics" -TimeoutSec 10 | Out-Null
    Write-Host "  Frozen backend answers over HTTP and stdio" -ForegroundColor Green
} finally {
    if ($proc -and -not $proc.HasExited) { taskkill /F /PID $proc.Id /T 2>$null | Out-Null }
    foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    Start-Sleep -Seconds 1
    Remove-Item $smokeDir -Recurse -Force -ErrorAction SilentlyContinue
}
Copy-Item $src "$ResourceDir\${RepoName}-backend.exe" -Force
Copy-Item $src "$DevDir\${RepoName}-backend-$Triple.exe" -Force
Write-Host "  Backend exe: $((Get-Item $src).Length / 1MB) MB"

# Bundle .env.example (NOT .env - dev .env has personal API keys)
$envExample = "$Root\.env.example"
if (Test-Path $envExample) {
    Copy-Item $envExample "$ResourceDir\.env.example" -Force
    Write-Host "  Bundled .env.example OK" -ForegroundColor Green
} else {
    Write-Host "  WARNING: .env.example not found at repo root" -ForegroundColor DarkYellow
}

# Step 4: Single NSIS installer
Write-Host "-> [4/4] Tauri NSIS bundle..." -ForegroundColor Yellow
Push-Location $PSScriptRoot
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
npx @tauri-apps/cli build --bundles nsis
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed with exit code $LASTEXITCODE" }
Pop-Location

# Stage to repo dist/
$distDir = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$nsisDir = "$PSScriptRoot\target\release\bundle\nsis"
if (Test-Path $nsisDir) { Copy-Item "$nsisDir\*-setup.exe" "$distDir\" -Force }
$strayExe = "$PSScriptRoot\target\release\dreame-mcp-backend.exe"
if (Test-Path $strayExe) { Remove-Item $strayExe -Force; Write-Host "  Cleaned stray: $strayExe" -ForegroundColor DarkGray }

Write-Host "=== Build complete ===" -ForegroundColor Green
Write-Host "Ship: $nsisDir\*.exe"

