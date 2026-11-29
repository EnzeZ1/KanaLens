@echo off
setlocal
cd /d "%~dp0"
title KanaLens - Setup
set "KANALENS_PY="
py -3 -c "import sys,struct; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
if not errorlevel 1 set "KANALENS_PY=py -3"
if not defined KANALENS_PY call :try_launcher 3.14
if not defined KANALENS_PY call :try_launcher 3.13
if not defined KANALENS_PY call :try_launcher 3.12
if not defined KANALENS_PY call :try_launcher 3.11
if not defined KANALENS_PY call :try_launcher 3.10
if defined KANALENS_PY goto python_ready
python -c "import sys,struct; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
if not errorlevel 1 set "KANALENS_PY=python"
if defined KANALENS_PY goto python_ready
echo Python 3.10 through 3.14 was not found. Python 3.12 or 3.13 is recommended.
echo Install 64-bit Python from https://www.python.org/downloads/windows/
echo Enable the Python launcher or "Add python.exe to PATH", then run setup.bat again.
goto failed

:python_ready
if exist ".venv\Scripts\python.exe" goto install_dependencies
echo Creating the local Python environment...
%KANALENS_PY% -m venv ".venv"
if errorlevel 1 goto failed

:install_dependencies
".venv\Scripts\python.exe" -c "import sys,struct; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) and struct.calcsize('P') == 8 else 1)"
if errorlevel 1 goto incompatible_environment
echo Installing KanaLens dependencies. Internet is required for this step.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "from PySide6 import QtCore, QtGui, QtWidgets; print('Qt is ready:', QtCore.__version__)"
if errorlevel 1 goto failed
echo.
echo Setup complete. Double-click start.bat to launch KanaLens.
if /I "%~1"=="--quiet" exit /b 0
pause
exit /b 0

:try_launcher
py -%~1 -c "import sys,struct; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) and struct.calcsize('P') == 8 else 1)" >nul 2>&1
if not errorlevel 1 set "KANALENS_PY=py -%~1"
exit /b 0

:incompatible_environment
echo The existing .venv uses an unsupported Python version.
echo Rename or remove only this project's .venv folder, then run setup.bat again.
goto failed

:failed
echo.
echo Setup did not finish. Read the error above and run setup.bat again after fixing it.
pause
exit /b 1
