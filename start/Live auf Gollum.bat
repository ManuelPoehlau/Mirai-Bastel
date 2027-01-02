@echo off
rem Live-Vorschau: wie "Live-Tracker Handy.bat", schickt aber jedes Ergebnis an das laufende Mirai
rem (dort: Bereich Animation, Abschnitt "Live-Vorschau", Haken "Live"). Q beendet.
rem Weitere Schalter werden angehaengt, z.B. --mode video
setlocal
call "%~dp0_pfade.cmd"
if not defined MP_PYTHON goto kein_venv
cd /d "%FT%"
"%MP_PYTHON%" tracker.py --mirai --mode live_stream --phone-start --camera-id 1 --orientation 270 --size 640x480 --serial b88e1d73 %*
if errorlevel 1 pause
exit /b

:kein_venv
echo MediaPipe-venv nicht gefunden: "%FT%\.venv-mp"
echo Einmalig anlegen: experiments\face_tracking_mediapipe\README.md, Schritt 1.
pause
exit /b 1
