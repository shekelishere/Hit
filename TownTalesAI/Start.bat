@echo off
setlocal EnableExtensions
title TownTales AI
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
  echo TownTales AI is not installed yet. Run Install.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m towntales.server %*
if errorlevel 1 (
  echo.
  echo TownTales AI stopped because of an error. Details are in data\logs\server.log
  if not defined TOWNTALES_UNATTENDED pause
  exit /b 1
)
