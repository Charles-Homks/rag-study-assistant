@echo off
REM ============================================================
REM RAG Study Assistant - Windows First-Time Setup
REM Run this once before start_app.bat
REM ============================================================

setlocal
cd /d "%~dp0"

echo.
echo ============================================================
echo  RAG Study Assistant - First-Time Setup
echo ============================================================
echo.

REM --- Check Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    echo Install Python 3.11 or 3.12 from python.org and re-run.
    echo Tick "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [INFO] Found Python %PYVER%

REM --- Check we're in the right folder ---
if not exist "requirements.txt" (
    echo [ERROR] requirements.txt not found.
    echo This script must live in the same folder as the project.
    pause
    exit /b 1
)

REM --- Create venv if missing ---
if exist ".venv\Scripts\activate.bat" (
    echo [INFO] Virtual environment already exists at .venv\
    set /p RECREATE="Recreate it? This deletes the old one. [y/N]: "
    if /i "!RECREATE!"=="y" (
        echo [INFO] Removing old venv...
        rmdir /s /q .venv
    ) else (
        echo [INFO] Keeping existing venv. Will reinstall requirements.
        goto :install
    )
)

echo [INFO] Creating virtual environment at .venv\
python -m venv .venv
if errorlevel 1 (
    echo [ERROR] Failed to create venv.
    pause
    exit /b 1
)

:install
echo [INFO] Activating venv...
call ".venv\Scripts\activate.bat"

echo [INFO] Upgrading pip...
python -m pip install --upgrade pip

echo [INFO] Installing dependencies. This will take 3-5 minutes...
echo.
pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] Dependency installation failed.
    echo See output above. Common fixes:
    echo  - Check internet connection
    echo  - Try a different Python version ^(3.11 or 3.12 recommended^)
    echo  - If faiss-cpu fails, try: pip install faiss-cpu==1.8.0
    pause
    exit /b 1
)

echo.
echo [INFO] Pre-downloading embedding model ^(first-run speed-up^)...
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
if errorlevel 1 (
    echo [WARN] Model pre-download failed - app will download on first use instead.
)

REM --- .env scaffolding ---
if not exist ".env" (
    if exist ".env.example" (
        echo [INFO] Creating .env from .env.example. Edit it to add your OpenAI key.
        copy /Y ".env.example" ".env" >nul
    )
)

echo.
echo ============================================================
echo  Setup complete.
echo  Double-click start_app.bat to launch the app.
echo  App will be available at http://localhost:8000
echo ============================================================
echo.
pause
