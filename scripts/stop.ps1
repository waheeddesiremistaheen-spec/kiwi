# ============================================================
#  KiwiHub — stop script (Windows PowerShell)
#  Stops the background backend/frontend started by start.ps1
#  Usage:  .\scripts\stop.ps1
# ============================================================
$root = Split-Path -Parent $PSScriptRoot
$runDir = Join-Path $root "run"

foreach ($name in @("backend", "frontend")) {
    $pidFile = Join-Path $runDir "$name.pid"
    if (Test-Path $pidFile) {
        $procId = Get-Content $pidFile -ErrorAction SilentlyContinue
        if ($procId) {
            # frontend is spawned via cmd.exe — stop the whole process tree
            try {
                Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue | ForEach-Object {
                    Get-CimInstance Win32_Process -Filter "ParentProcessId = $procId" -ErrorAction SilentlyContinue | ForEach-Object {
                        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
                    }
                }
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
                Write-Host "stopped $name (pid $procId)" -ForegroundColor Green
            } catch {
                Write-Host "$name was not running" -ForegroundColor DarkGray
            }
        }
        Remove-Item $pidFile -ErrorAction SilentlyContinue
    } else {
        Write-Host "$name was not running" -ForegroundColor DarkGray
    }
}

# safety net: kill anything still listening on our ports
foreach ($port in @(8000, 3000)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        try {
            $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
            if ($p -and $p.ProcessName -match "python|node") {
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
                Write-Host "killed $($p.ProcessName) (pid $($p.Id)) on port $port" -ForegroundColor Yellow
            }
        } catch {}
    }
}
Write-Host "done." -ForegroundColor Green
