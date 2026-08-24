@echo off
rem ============================================================
rem  KiwiHub — one-double-click starter (Windows)
rem  Checks deps, creates the venv if needed, installs anything
rem  missing, starts backend + frontend and opens the browser.
rem ============================================================
title KiwiHub
echo.
echo   ================================
echo     KiwiHub - starting up...
echo   ================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 (
        echo ERROR: Python not found. Install Python 3.10+ from https://python.org
        pause
        exit /b 1
    )
)

where node >nul 2>nul
if errorlevel 1 (
    echo ERROR: Node.js not found. Install Node 18+ from https://nodejs.org
    pause
    exit /b 1
)

rem Create venv + install backend deps if this is the first run
if not exist "%~dp0backend\.venv\Scripts\python.exe" (
    echo First run detected - installing dependencies ^(this takes a few minutes^)...
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install.ps1"
)

if not exist "%~dp0frontend\node_modules" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install.ps1"
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
