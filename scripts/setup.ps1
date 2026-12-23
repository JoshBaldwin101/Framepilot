# Framepilot setup. Creates a Python 3.13 venv and installs backend and frontend dependencies.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Fail($Message) {
    Write-Error $Message
    exit 1
}

Write-Host "Framepilot setup"

$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { Fail "Python launcher 'py' was not found. Install Python 3.13 from python.org and retry." }

$version = & py -3.13 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
if ($LASTEXITCODE -ne 0 -or $version -ne "3.13") {
    Fail "Python 3.13 is required. Install it, then run npm run setup again. Current default python may be older."
}

$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { Fail "Node.js was not found. Install Node.js 20 or later." }
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) { Fail "npm was not found." }

$nodeVersion = (& node -v).Trim()
if ($nodeVersion -notmatch '^v(\d+)\.') {
    Fail "Could not read the Node.js version. Install Node.js 20 or later."
}
if ([int]$Matches[1] -lt 20) {
    Fail "Node.js 20 or later is required. Found $nodeVersion."
}

$lockfile = Join-Path $Root "backend\requirements.lock"
if (-not (Test-Path $lockfile)) { Fail "backend\requirements.lock is missing." }

$venvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Creating .venv with Python 3.13"
    & py -3.13 -m venv .venv
    if ($LASTEXITCODE -ne 0) { Fail "Failed to create .venv" }
}

Write-Host "Installing backend dependencies"
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "pip upgrade failed" }
& $venvPython -m pip install -r $lockfile
if ($LASTEXITCODE -ne 0) { Fail "Backend dependency install failed" }
& $venvPython -m pip install -e (Join-Path $Root "backend")
if ($LASTEXITCODE -ne 0) { Fail "Editable backend install failed" }

Write-Host "Installing frontend dependencies"
$frontend = Join-Path $Root "frontend"
$frontendLock = Join-Path $frontend "package-lock.json"
Push-Location $frontend
if (Test-Path $frontendLock) {
    npm ci
} else {
    npm install
}
if ($LASTEXITCODE -ne 0) { Pop-Location; Fail "Frontend dependency install failed" }
Pop-Location

Write-Host "Setup complete. Start with: double-click Framepilot.bat, or run npm start"
