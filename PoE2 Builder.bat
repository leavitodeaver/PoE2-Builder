@echo off
rem Double-click to open PoE2 Builder in its own window. Closing that window stops it.
rem (Its messages go to a log file: Settings in PoE2 Builder shows it. "PoE2 Builder.bat" --browser opens your browser instead.)
cd /d "%~dp0"
rem (11 Dec 2026, the user: the 1.0 tree by default from launch)
if not defined POE2_TREE set POE2_TREE=1.0
if exist ".venv\Scripts\pythonw.exe" goto start
title PoE2 Builder, first start
echo Getting PoE2 Builder ready. This is done once and can take a few minutes.
uv sync --no-dev
if errorlevel 1 (
    echo.
    echo That did not work. See the message above.
    pause
    exit /b 1
)
:start
start "" ".venv\Scripts\pythonw.exe" -m builder.start %*
