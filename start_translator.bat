@echo off
setlocal
cd /d "%~dp0"

rem 1. Use local .venv if present
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py"
    exit /b 0
)

rem 2. Use shared user .venv if already installed once before
set "SHARED_VENV=%LOCALAPPDATA%\LiveSubtitleTranslator\.venv"
if exist "%SHARED_VENV%\Scripts\pythonw.exe" (
    start "" "%SHARED_VENV%\Scripts\pythonw.exe" "main.py"
    exit /b 0
)

rem 3. If system Python already has all packages, launch directly without creating .venv
py -c "import PySide6, google.genai, pyaudiowpatch, zhconv, dotenv, httpx, speech_recognition" >nul 2>&1
if not errorlevel 1 (
    start "" pyw "main.py"
    exit /b 0
)

rem 4. First-time setup on a fresh PC: install ONCE into shared user .venv
echo First launch: installing required packages once to %SHARED_VENV% ...
py -m venv "%SHARED_VENV%"
if errorlevel 1 (
    echo ERROR: Python 3.11+ not found. Please install Python first.
    pause
    exit /b 1
)
"%SHARED_VENV%\Scripts\python.exe" -m pip install --no-cache-dir --upgrade pip
"%SHARED_VENV%\Scripts\python.exe" -m pip install --no-cache-dir -r requirements.txt
if errorlevel 1 (
    echo ERROR: Package installation failed. Check network or permissions.
    pause
    exit /b 1
)

start "" "%SHARED_VENV%\Scripts\pythonw.exe" "main.py"
exit /b 0
