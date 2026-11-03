@echo off
REM Build KanoonVault-Setup.exe only (requires dist\KanoonVault\ from PyInstaller first)
setlocal enabledelayedexpansion
title KanoonVault - Build Installer Only

cd /d "%~dp0"

if not exist "dist\KanoonVault\KanoonVault.exe" (
    echo [ERROR] dist\KanoonVault\KanoonVault.exe not found.
    echo Run build_windows_package.bat first, or:
    echo   py -3.10 -m PyInstaller kanoonvault.spec --distpath=dist --workpath=build --noconfirm
    pause
    exit /b 1
)

call "%~dp0scripts\find_inno_setup.bat"
if errorlevel 1 (
    echo.
    echo Could not find Inno Setup ISCC.exe.
    echo Install Inno Setup 6: https://jrsoftware.org/isdl.php
    echo Default path: C:\Program Files ^(x86^)\Inno Setup 6\ISCC.exe
    echo.
    echo Or set INNO_SETUP_PATH before running, e.g.:
    echo   set INNO_SETUP_PATH=C:\Path\To\Inno Setup 6\ISCC.exe
    pause
    exit /b 1
)

if not exist "installer-output" mkdir "installer-output"

echo.
echo Building wizard installer...
"%INNO_PATH%" /O"installer-output" /F"KanoonVault-Setup" "kanoonvault-installer.iss"
if errorlevel 1 (
    echo [ERROR] Inno Setup failed.
    pause
    exit /b 1
)

echo.
echo ========================================
echo   Installer ready
echo ========================================
echo.
echo   %CD%\installer-output\KanoonVault-Setup.exe
echo.
echo Double-click KanoonVault-Setup.exe to run the install wizard.
echo.
pause
exit /b 0
