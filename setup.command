#!/bin/bash
# ============================================================
# RAG Study Assistant - Mac First-Time Setup
# Run this once before start_app.command
# ============================================================

cd "$(dirname "$0")"

echo
echo "============================================================"
echo " RAG Study Assistant - First-Time Setup"
echo "============================================================"
echo

# --- Check Python ---
if ! command -v python3 &>/dev/null; then
    echo "[ERROR] python3 is not installed or not on PATH."
    echo "Install Python 3.11 or 3.12 from python.org or via Homebrew:"
    echo "  brew install python@3.12"
    echo
    read -p "Press Enter to close..."
    exit 1
fi

PYVER=$(python3 --version 2>&1 | awk '{print $2}')
echo "[INFO] Found Python $PYVER"

# --- Check we're in the right folder ---
if [ ! -f "requirements.txt" ]; then
    echo "[ERROR] requirements.txt not found."
    echo "This script must live in the same folder as the project."
    read -p "Press Enter to close..."
    exit 1
fi

# --- Create venv if missing ---
if [ -d ".venv" ]; then
    echo "[INFO] Virtual environment already exists at .venv/"
    read -p "Recreate it? This deletes the old one. [y/N]: " RECREATE
    if [[ "$RECREATE" =~ ^[Yy]$ ]]; then
        echo "[INFO] Removing old venv..."
        rm -rf .venv
    else
        echo "[INFO] Keeping existing venv. Will reinstall requirements."
    fi
fi

if [ ! -d ".venv" ]; then
    echo "[INFO] Creating virtual environment at .venv/"
    python3 -m venv .venv
    if [ $? -ne 0 ]; then
        echo "[ERROR] Failed to create venv."
        read -p "Press Enter to close..."
        exit 1
    fi
fi

echo "[INFO] Activating venv..."
source ".venv/bin/activate"

echo "[INFO] Upgrading pip..."
python -m pip install --upgrade pip

echo "[INFO] Installing dependencies. This will take 3-5 minutes..."
echo
pip install -r requirements.txt
if [ $? -ne 0 ]; then
    echo
    echo "[ERROR] Dependency installation failed."
    echo "See output above. Common fixes:"
    echo " - Check internet connection"
    echo " - Try a different Python version (3.11 or 3.12 recommended)"
    echo " - On Apple Silicon, faiss-cpu may need: pip install faiss-cpu==1.8.0"
    read -p "Press Enter to close..."
    exit 1
fi

echo
echo "[INFO] Pre-downloading embedding model (first-run speed-up)..."
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "[WARN] Model pre-download failed - app will download on first use instead."
fi

# --- .env scaffolding ---
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    echo "[INFO] Creating .env from .env.example. Edit it to add your OpenAI key."
    cp .env.example .env
fi

echo
echo "============================================================"
echo " Setup complete."
echo " Double-click start_app.command to launch the app."
echo " App will be available at http://localhost:8000"
echo "============================================================"
echo
read -p "Press Enter to close..."
