@echo off
setlocal
title ClipFarm AI setup
rem Started from PowerShell 7, Windows PowerShell would inherit a module path it cannot use.
set "PSModulePath="
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\install.ps1" %*
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
