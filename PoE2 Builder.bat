@echo off
rem Double-click to open PoE2 Builder in your browser. Keep the window open while you use it.
title PoE2 Builder
cd /d "%~dp0"
rem (11 Dec 2026, the user: the 1.0 tree by default from launch; "PoE2 Builder (0.5).bat" opens the 0.5 tree)
if not defined POE2_TREE set POE2_TREE=1.0
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m builder.web
) else (
    uv run python -m builder.web
)
if errorlevel 1 (
    echo.
    echo PoE2 Builder stopped with an error. See the message above.
    pause
)
