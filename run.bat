@echo off
setlocal
set "SCRIPT_DIR=%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%SCRIPT_DIR%launcher.py" %*
    exit /b %errorlevel%
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%SCRIPT_DIR%launcher.py" %*
    exit /b %errorlevel%
)

echo Error: Python 3.9+ is required but was not found on PATH.
pause
exit /b 1
