@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" call setup.bat --quiet
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6 import QtCore, QtGui, QtWidgets" >nul 2>&1
if not errorlevel 1 goto launch
call setup.bat --quiet
if errorlevel 1 goto failed

:launch
if not exist "run.py" goto incomplete
".venv\Scripts\python.exe" -c "from kana_lens import __version__; print('Starting Kana Lens ' + __version__)"
if errorlevel 1 goto incomplete
start "" ".venv\Scripts\pythonw.exe" "%~dp0run.py"
if errorlevel 1 goto failed
exit /b 0

:incomplete
echo This Kana Lens folder is incomplete.
echo Extract the complete download into a new folder and run start.bat there.
pause
exit /b 1

:failed
echo KanaLens could not start. Open start_debug.bat to see the error.
pause
exit /b 1
