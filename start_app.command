#!/bin/bash
# ============================================================
# RAG Study Assistant - Mac Launcher
# Double-click to start the app
# ============================================================

# Move to the folder this script lives in
cd "$(dirname "$0")"

echo
echo "============================================================"
echo " RAG Study Assistant - FUT Minna CSC 2026"
echo "============================================================"
echo

# --- Check we're in the right folder ---
if [ ! -f "app.py" ]; then
    echo "[ERROR] app.py not found in this folder."
    echo "This launcher must live in the same folder as app.py."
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

# --- Quick sanity check ---
if ! python -c "import streamlit" 2>/dev/null; then
    echo "[ERROR] Streamlit is not installed in this venv."
    echo "Run setup.command to install dependencies."
    echo
    read -p "Press Enter to close..."
    exit 1
fi

# --- Show LLM mode status ---
if [ -n "$OPENAI_API_KEY" ]; then
    echo "[INFO] OPENAI_API_KEY is set - app will run in LLM mode."
else
    echo "[INFO] OPENAI_API_KEY is NOT set - app will run in Fallback mode."
    echo "       To enable LLM mode, set the env var before launching:"
    echo "       export OPENAI_API_KEY=sk-your-key-here"
fi

echo
echo "[INFO] Starting Streamlit. Browser will open automatically."
echo "[INFO] To stop the app, close this window or press Ctrl+C."
echo

# --- Launch ---
streamlit run app.py

# --- Pause on exit ---
echo
echo "App has stopped."
read -p "Press Enter to close..."
