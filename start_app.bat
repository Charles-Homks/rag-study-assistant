@echo off
REM ============================================================
REM RAG Study Assistant - Windows Launcher
REM Double-click to start the app
REM ============================================================

setlocal enabledelayedexpansion
cd /d "%~dp0"

echo.
echo ============================================================
echo  RAG Study Assistant - FUT Minna CSC 2026
echo ============================================================
echo.

REM --- Check we're in the right folder ---
if not exist "app.py" (
    echo [ERROR] app.py not found in this folder.
    echo This launcher must live in the same folder as app.py.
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

REM --- Quick sanity check that streamlit is installed ---
python -c "import streamlit" 2>nul
if errorlevel 1 (
    echo [ERROR] Streamlit is not installed in this venv.
    echo Run setup.bat to install dependencies.
    echo.
    pause
    exit /b 1
)

REM --- Show LLM mode status ---
if defined OPENAI_API_KEY (
    echo [INFO] OPENAI_API_KEY is set - app will run in LLM mode.
) else (
    echo [INFO] OPENAI_API_KEY is NOT set - app will run in Fallback mode.
    echo        To enable LLM mode, set the env var before launching:
    echo        set OPENAI_API_KEY=sk-your-key-here
)

echo.
echo [INFO] Starting Streamlit. Browser will open automatically.
echo [INFO] To stop the app, close this window or press Ctrl+C.
echo.

REM --- Launch ---
streamlit run app.py

REM --- Pause on exit so any error stays readable ---
echo.
echo App has stopped.
pause
