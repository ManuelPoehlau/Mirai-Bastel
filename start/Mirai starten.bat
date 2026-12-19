@echo off
setlocal
call "%~dp0_pfade.cmd"
if not defined MIRAI_PYTHON goto kein_venv
cd /d "%REPO%"
"%MIRAI_PYTHON%" src\main.py %*
if errorlevel 1 pause
exit /b

:kein_venv
echo Mirais Python nicht gefunden: "%REPO%\.venv312\Scripts\python.exe"
echo Liegt das venv woanders: in start\lokal.cmd eintragen, siehe start\README.md.
pause
exit /b 1
