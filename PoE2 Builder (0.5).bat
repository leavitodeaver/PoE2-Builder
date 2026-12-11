@echo off
rem Double-click to open PoE2 Builder in your browser. Keep the window open while you use it.
title PoE2 Builder (0.5 tree)
cd /d "%~dp0"
rem (11 Dec 2026) Opens PoE2 Builder on the 0.5 tree; "PoE2 Builder.bat" opens the 1.0 tree.
set POE2_TREE=0.5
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
