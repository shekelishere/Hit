@echo off
title ClipFarm AI
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo ClipFarm is not installed yet. Run Install.bat first.
  pause
  exit /b 1
)
set "PYTHONPATH=%~dp0backend"
".venv\Scripts\python.exe" -X utf8 -m clipfarm %*
if errorlevel 1 pause
