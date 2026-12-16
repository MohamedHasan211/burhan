@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
python --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python is not installed on this machine.
  echo Install Python 3 from python.org, then double-click this file again.
  echo.
  pause
  exit /b 1
)
start "" pythonw "%~dp0burhan_ui.py"
