@echo off
setlocal EnableExtensions
title TownTales AI - Install
cd /d "%~dp0"
echo.
echo   TownTales AI installer
echo   ----------------------
echo   Installs everything into this folder. Nothing else on the PC is changed.
echo.

if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" if /i not "%PROCESSOR_ARCHITEW6432%"=="AMD64" (
  echo ERROR: This needs 64-bit Windows 10 or 11.
  goto :failed
)

set "FREE="
for /f %%F in ('powershell -NoProfile -Command "[math]::Floor((Get-Item -LiteralPath '.').PSDrive.Free/1GB)"') do set "FREE=%%F"
if not defined FREE set "FREE=0"
echo   Free disk space here: %FREE% GB
if %FREE% LSS 4 (
  echo ERROR: At least 4 GB is needed before the AI models are even considered.
  echo        Plan for about 20 GB in total.
  goto :failed
)

if not exist "%SystemRoot%\System32\vcruntime140_1.dll" (
  echo   Installing the Microsoft Visual C++ runtime. Windows may ask for permission.
  winget install --id Microsoft.VCRedist.2015+.x64 -e --accept-source-agreements --accept-package-agreements
  if not exist "%SystemRoot%\System32\vcruntime140_1.dll" (
    echo ERROR: Install it from https://aka.ms/vs/17/release/vc_redist.x64.exe and run Install.bat again.
    goto :failed
  )
)

set "UV_VERSION=0.11.32"
set "UV_PYTHON_INSTALL_DIR=%CD%\.uv\python"
set "UV_CACHE_DIR=%CD%\.uv\cache"
set "UV_PYTHON_PREFERENCE=only-managed"
set "PYTHONUTF8=1"

if not exist "tools\uv.exe" (
  echo.
  echo [1/4] Getting the Python installer
  if not exist tools mkdir tools
  curl.exe -fL --retry 4 -o "tools\uv.zip" "https://github.com/astral-sh/uv/releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip" || goto :nonet
  "%SystemRoot%\System32\tar.exe" -xf "tools\uv.zip" -C tools || goto :failed
  del "tools\uv.zip"
)

echo.
echo [2/4] Setting up Python 3.12
if not exist ".venv\Scripts\python.exe" (
  "tools\uv.exe" venv --python 3.12 .venv || goto :nonet
)

echo.
echo [3/4] Installing Python packages
"tools\uv.exe" pip install --python ".venv\Scripts\python.exe" -r requirements.win.txt || goto :nonet

echo.
echo [4/4] Downloading the AI engines and models
echo       About 12 GB. If it stops, run Install.bat again and it continues.
".venv\Scripts\python.exe" -m towntales.models install %* || goto :failed

echo.
echo Checking the installation
".venv\Scripts\python.exe" -m towntales.doctor || goto :failed

rmdir /s /q ".uv\cache" 2>nul
echo.
echo   Done. Double-click Start.bat to open TownTales AI.
echo.
if not defined TOWNTALES_UNATTENDED pause
exit /b 0

:nonet
echo.
echo ERROR: A download failed. Check the internet connection and run Install.bat again.
:failed
echo.
echo   The installation did not finish.
if not defined TOWNTALES_UNATTENDED pause
exit /b 1
