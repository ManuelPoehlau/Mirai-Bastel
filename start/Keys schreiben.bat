@echo off
rem Gespeicherte Szene (.mirai.json) auf diese Datei ziehen: schreibt SZENE_tracked.mirai.json daneben,
rem aus recordings\session.csv. Mit Mirais Python (track_to_keys braucht src\, kein MediaPipe).
setlocal
call "%~dp0_pfade.cmd"
if not defined MIRAI_PYTHON goto kein_venv
if "%~1"=="" goto keine_szene
cd /d "%REPO%"
"%MIRAI_PYTHON%" experiments\face_tracking_mediapipe\track_to_keys.py %*
pause
exit /b

:keine_szene
echo Bitte eine gespeicherte Szene (.mirai.json) auf "Keys schreiben.bat" ziehen.
pause
exit /b 1

:kein_venv
echo Mirais Python nicht gefunden: "%REPO%\.venv312\Scripts\python.exe"
echo Liegt das venv woanders: in start\lokal.cmd eintragen, siehe start\README.md.
pause
exit /b 1
