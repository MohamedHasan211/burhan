@echo off
rem Burhan -- double-click this to open the window.
rem Every step writes to a log in %TEMP%\burhan-start.log, so a launch that fails says
rem why instead of disappearing: pythonw has no console to print to.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
rem With arguments this file is the `burhan` command, so `burhan judge --all` keeps
rem working on an install made before this file existed. With none it opens the window.
if not "%~1"=="" goto cli
if not defined BURHAN_START_LOG set "BURHAN_START_LOG=%TEMP%\burhan-start.log"
echo [%DATE% %TIME%] starting in "%~dp0">"%BURHAN_START_LOG%"
python --version >nul 2>nul
if errorlevel 1 goto nopython
where pythonw >>"%BURHAN_START_LOG%" 2>&1
if errorlevel 1 goto nopythonw
start "" pythonw "%~dp0burhan_ui.py" 1>>"%BURHAN_START_LOG%" 2>&1
echo [%DATE% %TIME%] pythonw started>>"%BURHAN_START_LOG%"
exit /b 0

:nopython
echo Python is not installed on this machine.>>"%BURHAN_START_LOG%"
echo.
echo Python is not installed on this machine.
echo Install Python 3 from python.org, then double-click this file again.
echo The details are in %BURHAN_START_LOG%
echo.
pause
exit /b 1

:nopythonw
echo pythonw was not found next to python.>>"%BURHAN_START_LOG%"
echo.
echo pythonw was not found, so the window cannot open without a console.
echo Reinstall Python from python.org and tick "Add python.exe to PATH".
echo The details are in %BURHAN_START_LOG%
echo.
pause
exit /b 1

:cli
python "%~dp0burhan.py" %*
exit /b %ERRORLEVEL%
