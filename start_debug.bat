@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" call setup.bat --quiet
if errorlevel 1 goto done
".venv\Scripts\python.exe" "%~dp0run.py"
:done
echo.
echo KanaLens has exited. Any error appears above.
pause
