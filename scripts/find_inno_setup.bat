@echo off
REM Sets INNO_PATH to ISCC.exe. Exit 0 if found, 1 if not.
setlocal enabledelayedexpansion

if defined INNO_SETUP_PATH (
    if exist "!INNO_SETUP_PATH!" (
        endlocal & set "INNO_PATH=%INNO_SETUP_PATH%" & exit /b 0
    )
)

for %%P in (
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles(x86)%\Inno Setup 5\ISCC.exe"
    "%ProgramFiles%\Inno Setup 5\ISCC.exe"
    "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
    "C:\InnoSetup\ISCC.exe"
) do (
    if exist %%P (
        endlocal & set "INNO_PATH=%%~fP" & exit /b 0
    )
)

where iscc >nul 2>&1
if not errorlevel 1 (
    for /f "delims=" %%I in ('where iscc 2^>nul') do (
        endlocal & set "INNO_PATH=%%~fI" & exit /b 0
    )
)

for %%K in (
    "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
    "HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
    "HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1"
) do (
    for /f "tokens=2,*" %%A in ('reg query %%K /v InstallLocation 2^>nul ^| findstr /i InstallLocation') do (
        if exist "%%B\ISCC.exe" (
            endlocal & set "INNO_PATH=%%B\ISCC.exe" & exit /b 0
        )
    )
)

REM Last resort: ask user (only when interactive)
if /i "%~1"=="prompt" (
    echo.
    echo Inno Setup not found in standard locations.
    echo Example: C:\Program Files ^(x86^)\Inno Setup 6\ISCC.exe
    set /p "USER_INNO=Enter full path to ISCC.exe ^(or Enter to skip^): "
    if defined USER_INNO (
        if exist "!USER_INNO!" (
            for /f "delims=" %%X in ("!USER_INNO!") do (
                endlocal & set "INNO_PATH=%%~fX" & exit /b 0
            )
        )
        echo [WARN] File not found: !USER_INNO!
    )
)

exit /b 1
