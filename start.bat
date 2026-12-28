
@echo off
chcp 65001 >nul
cd /d "%~dp0"
title NEXUS Userbot

:START
echo.
echo [NEXUS] Starting...

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    py main.py
)

echo.
echo [NEXUS] Process stopped.
echo [NEXUS] Restarting in 3 seconds...
powershell -NoProfile -Command "Start-Sleep -Seconds 3"
goto START
