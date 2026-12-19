@echo off
rem Video auf diese Datei ziehen (oder doppelklicken = neueste Darts-session.mkv).
rem Macht die Arbeitskopie fuer Mirai und analysiert sie (CSV + Face Mesh), mit dem MediaPipe-venv.
setlocal
call "%~dp0_pfade.cmd"
if not defined MP_PYTHON goto kein_venv
cd /d "%FT%"
"%MP_PYTHON%" prepare_and_analyze.py %*
pause
exit /b

:kein_venv
echo MediaPipe-venv nicht gefunden: "%FT%\.venv-mp"
echo Einmalig anlegen: experiments\face_tracking_mediapipe\README.md, Schritt 1.
pause
exit /b 1
