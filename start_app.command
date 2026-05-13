#!/bin/bash
# ============================================================
# RAG Study Assistant - Mac Launcher (V2: FastAPI)
# Double-click to start the app at http://localhost:8000
# ============================================================

cd "$(dirname "$0")"

echo
echo "============================================================"
echo " RAG Study Assistant - FUT Minna CSC 2026"
echo "============================================================"
echo

# --- Check we're in the right folder ---
if [ ! -f "main.py" ]; then
    echo "[ERROR] main.py not found in this folder."
    echo "This launcher must live in the same folder as main.py."
    echo "Current folder: $(pwd)"
    echo
    read -p "Press Enter to close..."
    exit 1
fi

# --- Check the venv exists ---
if [ ! -f ".venv/bin/activate" ]; then
    echo "[ERROR] Virtual environment not found at .venv/"
    echo
    echo "First-time setup needed. Run setup.command once, then re-run this script."
    echo
    read -p "Press Enter to close..."
    exit 1
fi

# --- Activate the venv ---
source ".venv/bin/activate"

# --- Sanity check that fastapi + uvicorn are installed ---
if ! python -c "import uvicorn, fastapi" 2>/dev/null; then
    echo "[ERROR] FastAPI or uvicorn is not installed in this venv."
    echo "Run setup.command to install dependencies."
    echo
    read -p "Press Enter to close..."
    exit 1
fi

# --- .env hint ---
if [ ! -f ".env" ]; then
    echo "[INFO] No .env file found. App will run in Fallback mode."
    echo "       To enable LLM mode either:"
    echo "         - copy .env.example to .env and add your OpenAI key, OR"
    echo "         - paste the key in the Settings dialog at top-right of the UI."
    echo
else
    echo "[INFO] .env file detected. Settings will be loaded from it."
fi

echo
echo "[INFO] Starting Uvicorn at http://localhost:8000"
echo "[INFO] To stop the app, close this window or press Ctrl+C."
echo

# --- Launch ---
uvicorn main:app --host 0.0.0.0 --port 8000

# --- Pause on exit ---
echo
echo "App has stopped."
read -p "Press Enter to close..."
