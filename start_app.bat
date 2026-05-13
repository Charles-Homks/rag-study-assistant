@echo off
REM ============================================================
REM RAG Study Assistant - Windows Launcher (V2: FastAPI)
REM Double-click to start the app at http://localhost:8000
REM ============================================================

setlocal enabledelayedexpansion
cd /d "%~dp0"

echo.
echo ============================================================
echo  RAG Study Assistant - FUT Minna CSC 2026
echo ============================================================
echo.

REM --- Check we're in the right folder ---
if not exist "main.py" (
    echo [ERROR] main.py not found in this folder.
    echo This launcher must live in the same folder as main.py.
    echo Current folder: %CD%
    echo.
    pause
    exit /b 1
)

REM --- Check the venv exists ---
if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found at .venv\
    echo.
    echo First-time setup needed. Run setup.bat once, then re-run this script.
    echo.
    pause
    exit /b 1
)

REM --- Activate the venv ---
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Could not activate the virtual environment.
    pause
    exit /b 1
)

REM --- Sanity check that uvicorn is installed ---
python -c "import uvicorn, fastapi" 2>nul
if errorlevel 1 (
    echo [ERROR] FastAPI or uvicorn is not installed in this venv.
    echo Run setup.bat to install dependencies.
    echo.
    pause
    exit /b 1
)

REM --- .env hint ---
if not exist ".env" (
    echo [INFO] No .env file found. App will run in Fallback mode.
    echo        To enable LLM mode either:
    echo          - copy .env.example to .env and add your OpenAI key, OR
    echo          - paste the key in the Settings dialog at top-right of the UI.
    echo.
) else (
    echo [INFO] .env file detected. Settings will be loaded from it.
)

echo.
echo [INFO] Starting Uvicorn at http://localhost:8000
echo [INFO] To stop the app, close this window or press Ctrl+C.
echo.

REM --- Launch ---
uvicorn main:app --host 0.0.0.0 --port 8000

REM --- Pause on exit so any error stays readable ---
echo.
echo App has stopped.
pause
