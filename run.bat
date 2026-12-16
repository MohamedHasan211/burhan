@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
:menu
echo.
echo  ==================  burhan  ==================
echo   1  Add one day of numbers
echo   2  Show the records
echo   3  Which series exist
echo   4  Judge one series
echo   5  Judge every series
echo   6  Is this value outside my record?
echo   7  Before and after a date
echo   8  A ratio with its interval
echo   9  Report (one HTML file, opens)
echo  10  Read a folder of CSV exports
echo  11  Settings (alpha, power)
echo  12  Demo (labelled, kept apart)
echo  13  Doctor
echo  14  Self-test
echo  15  Update
echo  16  Open the window (no commands)
echo   0  Exit
echo.
set /p choice="  choose: "
if "%choice%"=="1" goto add
if "%choice%"=="2" goto list
if "%choice%"=="3" goto series
if "%choice%"=="4" goto judge
if "%choice%"=="5" goto judgeall
if "%choice%"=="6" goto point
if "%choice%"=="7" goto compare
if "%choice%"=="8" goto ratio
if "%choice%"=="9" goto report
if "%choice%"=="10" goto ingest
if "%choice%"=="11" goto settings
if "%choice%"=="12" goto demo
if "%choice%"=="13" goto doctor
if "%choice%"=="14" goto selftest
if "%choice%"=="15" goto update
if "%choice%"=="16" goto window
if "%choice%"=="0" exit /b 0
goto menu

:add
set /p d="  date (YYYY-MM-DD, empty for today): "
set /p p="  platform (empty for none): "
echo  Enter numbers as key=value separated by spaces, e.g.  reach=2200 likes=40 saves=9
set /p kv="  numbers: "
python burhan.py add --date "%d%" --platform "%p%" --set %kv%
pause
goto menu

:list
python burhan.py list
pause
goto menu

:series
python burhan.py series
pause
goto menu

:judge
set /p m="  metric (e.g. reach): "
python burhan.py judge --metric "%m%"
pause
goto menu

:judgeall
python burhan.py judge --all
pause
goto menu

:point
set /p m="  metric: "
set /p v="  value to judge: "
python burhan.py point --metric "%m%" --value %v%
pause
goto menu

:compare
set /p m="  metric: "
set /p c="  cut date (YYYY-MM-DD): "
python burhan.py compare --metric "%m%" --cut "%c%"
pause
goto menu

:ratio
python burhan.py ratio --key engagement_rate
pause
goto menu

:report
python burhan.py report --open
pause
goto menu

:ingest
set /p dir="  folder with CSV exports: "
python burhan.py ingest --dir "%dir%"
pause
goto menu

:settings
set /p a="  alpha (empty keeps it): "
set /p pw="  power (empty keeps it): "
python burhan.py settings --alpha %a% --power %pw%
pause
goto menu

:demo
python burhan.py demo --open
pause
goto menu

:doctor
python burhan.py doctor
pause
goto menu

:selftest
python burhan.py selftest
pause
goto menu

:update
python burhan.py update
pause
goto menu

:window
python burhan.py ui
pause
goto menu
