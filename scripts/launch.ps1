# One-click Framepilot launcher. Double-click Framepilot.bat, or run this script.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Host.UI.RawUI.WindowTitle = "Framepilot"

function Fail([string]$Message) {
    Write-Host $Message -ForegroundColor Red
    exit 1
}

Write-Host "Framepilot"
Write-Host ""

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Fail "Node.js 20 or later is required and was not found. Install it from https://nodejs.org/ and try again."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Fail "npm was not found. Reinstall Node.js 20 or later and try again."
}

$nodeVersion = (& node -v).Trim()
if ($nodeVersion -notmatch '^v(\d+)\.' -or [int]$Matches[1] -lt 20) {
    Fail "Node.js 20 or later is required. Found $nodeVersion."
}

$venvPython = Join-Path $Root ".venv\Scripts\python.exe"
$frontendModules = Join-Path $Root "frontend\node_modules"
if (-not (Test-Path $venvPython) -or -not (Test-Path $frontendModules)) {
    Write-Host "Dependencies are missing. Running first-time setup..."
    Write-Host ""
    & npm run setup
    if ($LASTEXITCODE -ne 0) {
        Fail "Setup failed."
    }
    Write-Host ""
}

Write-Host "Starting Framepilot..."
Write-Host "Close this window or press Ctrl+C to stop."
Write-Host ""

& npm start
exit $LASTEXITCODE
