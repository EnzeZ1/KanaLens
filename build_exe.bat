@echo off
setlocal
cd /d "%~dp0"
title KanaLens - Build Windows executable
if not exist ".venv\Scripts\python.exe" call setup.bat --quiet
if errorlevel 1 goto failed
echo Installing the build tool...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check "pyinstaller>=6.18,<7"
if errorlevel 1 goto failed
echo Building the application folder...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name KanaLens run.py
if errorlevel 1 goto failed
echo.
echo Built: dist\KanaLens\KanaLens.exe
echo Keep the entire dist\KanaLens folder together, including _internal.
pause
exit /b 0

:failed
echo.
echo Build did not finish. Read the error above. You can still use start.bat.
pause
exit /b 1
