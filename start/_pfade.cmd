@echo off
rem Shared by the launchers in this folder: finds the repo and both Pythons; never activates a venv.
rem Local overrides (not in git): start\lokal.cmd, see start\README.md.
for %%I in ("%~dp0..") do set "REPO=%%~fI"
set "FT=%REPO%\experiments\face_tracking_mediapipe"
if exist "%~dp0lokal.cmd" call "%~dp0lokal.cmd"
if not defined MIRAI_PYTHON if exist "%REPO%\.venv312\Scripts\python.exe" set "MIRAI_PYTHON=%REPO%\.venv312\Scripts\python.exe"
if not defined MIRAI_PYTHON if exist "%REPO%\.venv\Scripts\python.exe" set "MIRAI_PYTHON=%REPO%\.venv\Scripts\python.exe"
if not defined MP_PYTHON if exist "%FT%\.venv-mp\Scripts\python.exe" set "MP_PYTHON=%FT%\.venv-mp\Scripts\python.exe"
exit /b 0
