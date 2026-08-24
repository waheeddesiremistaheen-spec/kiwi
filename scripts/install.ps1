# ============================================================
#  KiwiHub — install script (Windows PowerShell)
#  Creates the Python venv, installs backend + frontend deps.
#  Usage:  .\scripts\install.ps1
# ============================================================
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Write-Host "==> KiwiHub installer — project root: $root" -ForegroundColor Green

# ---------- Python ----------
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) {
    Write-Host "ERROR: Python 3.10+ not found. Install from https://python.org" -ForegroundColor Red
    exit 1
}
$pyCmd = if ($py.Name -eq "py.exe") { "py -3" } else { "python" }
& $pyCmd --version
if ($LASTEXITCODE -ne 0) { exit 1 }

# ---------- Node.js ----------
try { node --version | Out-Null }
catch {
    Write-Host "ERROR: Node.js 18+ not found. Install from https://nodejs.org" -ForegroundColor Red
    exit 1
}
node --version

# ---------- backend venv ----------
$venv = Join-Path $root "backend\.venv"
if (-not (Test-Path $venv)) {
    Write-Host "==> Creating virtual environment…" -ForegroundColor Cyan
    & $pyCmd -m venv $venv
    if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: could not create venv" -ForegroundColor Red; exit 1 }
}
$pip = Join-Path $venv "Scripts\pip.exe"

Write-Host "==> Installing backend packages…" -ForegroundColor Cyan
& $pip install --upgrade pip
& $pip install -r (Join-Path $root "backend\requirements.txt")
if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: backend pip install failed" -ForegroundColor Red; exit 1 }

# ---------- frontend ----------
Write-Host "==> Installing frontend packages…" -ForegroundColor Cyan
Push-Location (Join-Path $root "frontend")
try {
    if (-not (Test-Path "node_modules")) { npm install }
    else { npm update --no-audit --no-fund 2>$null; npm install --no-audit --no-fund }
    if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: npm install failed" -ForegroundColor Red; exit 1 }
}
finally { Pop-Location }

# ---------- .env ----------
$envFile = Join-Path $root "backend\.env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root "backend\.env.example") $envFile
    Write-Host "==> Created backend\.env with defaults (edit to taste)" -ForegroundColor Yellow
}

# ---------- runtime dirs ----------
foreach ($d in @("data", "downloads", "logs")) {
    New-Item -ItemType Directory -Force -Path (Join-Path $root $d) | Out-Null
}

Write-Host ""
Write-Host "Installation complete. Start the app with:  .\scripts\start.ps1   (or double-click start.bat)" -ForegroundColor Green
