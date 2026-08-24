# ============================================================
#  KiwiHub — start script (Windows PowerShell)
#  Starts backend (FastAPI :8000) + frontend (Vite :3000) and
#  opens http://localhost:3000 in your browser.
#
#  Usage:
#    .\scripts\start.ps1              # dev mode (two background processes)
#    .\scripts\start.ps1 -Build       # production mode: builds the frontend
#                                     # and serves EVERYTHING from :8000
# ============================================================
param([switch]$Build)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$runDir = Join-Path $root "run"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null

function Assert-Tool($cmd, $hint) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        Write-Host "ERROR: $cmd not found. $hint  (run .\scripts\install.ps1 first)" -ForegroundColor Red
        exit 1
    }
}

Assert-Tool node "Install Node.js 18+."
$py = Join-Path $root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "ERROR: backend venv missing — run .\scripts\install.ps1 first." -ForegroundColor Red
    exit 1
}

function Stop-Old($name) {
    $pidFile = Join-Path $runDir "$name.pid"
    if (Test-Path $pidFile) {
        $old = Get-Content $pidFile -ErrorAction SilentlyContinue
        if ($old -and (Get-Process -Id $old -ErrorAction SilentlyContinue)) {
            Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
        }
        Remove-Item $pidFile -ErrorAction SilentlyContinue
    }
}

Stop-Old "backend"
Stop-Old "frontend"

if ($Build) {
    # ---------------- single-process production mode ----------------
    Write-Host "==> Building frontend…" -ForegroundColor Cyan
    Push-Location (Join-Path $root "frontend")
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: frontend build failed" -ForegroundColor Red; exit 1 }
    } finally { Pop-Location }

    Write-Host "==> Starting backend on http://localhost:8000 (serving the built app)…" -ForegroundColor Cyan
    $backend = Start-Process -FilePath $py -ArgumentList @(
        "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"
    ) -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden -PassThru
    $backend.Id | Out-File (Join-Path $runDir "backend.pid")
    Start-Sleep -Seconds 2
    Start-Process "http://localhost:8000"
    Write-Host "KiwiHub (production) running at http://localhost:8000  — stop with .\scripts\stop.ps1" -ForegroundColor Green
    return
}

# ---------------- dev mode (two processes) ----------------
if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) {
    Write-Host "ERROR: frontend deps missing — run .\scripts\install.ps1 first." -ForegroundColor Red
    exit 1
}

Write-Host "==> Starting backend on http://localhost:8000 …" -ForegroundColor Cyan
$backend = Start-Process -FilePath $py -ArgumentList @(
    "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"
) -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden -PassThru
$backend.Id | Out-File (Join-Path $runDir "backend.pid")

Write-Host "==> Starting frontend on http://localhost:3000 …" -ForegroundColor Cyan
$frontend = Start-Process -FilePath "cmd.exe" -ArgumentList @(
    "/c", "npm", "run", "dev", "--", "--port", "3000"
) -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden -PassThru
$frontend.Id | Out-File (Join-Path $runDir "frontend.pid")

# wait for the API to answer
$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { $ready = $true; break }
    } catch {}
}
if (-not $ready) {
    Write-Host "WARNING: backend did not answer /api/health within 20s — check logs\*.log" -ForegroundColor Yellow
}

Start-Sleep -Seconds 2
Start-Process "http://localhost:3000"
Write-Host ""
Write-Host "KiwiHub running:" -ForegroundColor Green
Write-Host "  frontend  http://localhost:3000"
Write-Host "  backend   http://localhost:8000  (docs at /docs)"
Write-Host "  stop with .\scripts\stop.ps1"
