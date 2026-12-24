#Requires -Version 5.1
# Shim -> canonical fleet pack script (fleet-mcpb-pack.ps1). Do not vendor logic here;
# fixes reach the whole fleet at once. See mcp-central-docs/standards/PACKAGING.md section 2.
param([string]$RepoRoot = (Split-Path -Parent $PSScriptRoot))
$ErrorActionPreference = 'Stop'
$fleet = Join-Path (Split-Path -Parent $RepoRoot) 'mcp-central-docs\scripts\fleet-mcpb-pack.ps1'
# The bundle carries the Tasshack protocol files, so no clone is needed on the user's PC.
& "$RepoRoot\.venv\Scripts\python.exe" "$RepoRoot\scripts\stage_tasshack.py"
if ($LASTEXITCODE -ne 0) { throw 'Staging the Tasshack files failed' }
& $fleet -RepoRoot $RepoRoot
