@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Missing Python environment. See README.md.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m app.launch
if errorlevel 1 (
    pause
    exit /b 1
)
