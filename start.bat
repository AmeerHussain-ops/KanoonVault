@echo off
title KanoonVault - Legal Memory OS
color 0B

echo.
echo  ========================================
echo   KanoonVault - Legal Memory OS
echo  ========================================
echo.

cd /d "%~dp0"

:: Check Python
set "PYTHON=python"
for /f "tokens=2 delims= " %%A in ('%PYTHON% --version 2^>^&1') do set "PY_VERSION=%%A"

if not defined PY_VERSION (
    echo [ERROR] Python not found. Please install Python 3.10+ from python.org
    pause
    exit /b 1
)

echo [OK] Python %PY_VERSION% found

:: Install dependencies if not already done
if not exist ".deps_installed" (
    echo [*] Installing dependencies (first run - this may take a while)...
    %PYTHON% -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies.
        pause
        exit /b 1
    )
    echo. > .deps_installed
    echo [OK] Dependencies installed.
)

:: Create uploads directory
if not exist "uploads" mkdir uploads

echo [*] Starting KanoonVault on http://localhost:8000
echo [*] Press Ctrl+C to stop.
echo.
echo  Open your browser at: http://localhost:8000
echo.

:: Start FastAPI
%PYTHON% -m uvicorn main:app --host 127.0.0.1 --port 8000

pause
