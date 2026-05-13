"""
RAG Study Assistant — FastAPI backend.

Replaces the previous Streamlit app. Serves the React HTML at /, and exposes
the RAG core through a small JSON API at /api/*. The RAG core itself is
unchanged — it lives in study_assistant.py and is called from these handlers.
"""

import os
import time
import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

# Local imports — these modules are untouched by this migration
from study_assistant import StudyAssistant
from metrics import MetricsLogger
from exporters import (
    summary_to_docx, key_points_to_docx,
    qa_to_docx, exam_pack_to_docx,
)

# -- Setup ----------------------------------------------------------------
load_dotenv()

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("rag-api")

app = FastAPI(title="RAG Study Assistant", version="2.0.0")

# Permissive CORS during defence — tighten before any public deployment
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# -- Singleton state ------------------------------------------------------
# Single-user, single-session, in-memory. Resets when the server restarts.
assistant: Optional[StudyAssistant] = None
metrics = MetricsLogger()

def get_assistant() -> StudyAssistant:
    """Lazy singleton — first call constructs, subsequent calls return cached."""
    global assistant
    if assistant is None:
        assistant = StudyAssistant(
            chunk_size=int(os.getenv("DEFAULT_CHUNK_SIZE", "220")),
            chunk_overlap=int(os.getenv("DEFAULT_CHUNK_OVERLAP", "40")),
            top_k=int(os.getenv("DEFAULT_TOP_K", "5")),
            embedding_model=os.getenv("DEFAULT_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
        )
    return assistant

# -- Pydantic models ------------------------------------------------------
class QueryRequest(BaseModel):
    question: str
    top_k: Optional[int] = None
    source_file_filter: Optional[str] = None
    source_type_filter: Optional[str] = None

class SettingsUpdate(BaseModel):
    chunk_size: Optional[int] = None
    chunk_overlap: Optional[int] = None
    top_k: Optional[int] = None
    embedding_model: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None

# -- Static files ---------------------------------------------------------
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
def root():
    """Serve the React HTML directly."""
    return FileResponse(STATIC_DIR / "index.html")

# -- API: status ----------------------------------------------------------
@app.get("/api/status")
def get_status():
    """Returns current mode, model, settings, and indexed file summary."""
    a = get_assistant()
    has_key = bool(os.getenv("OPENAI_API_KEY"))
    return {
        "mode": "llm" if has_key else "fallback",
        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini") if has_key else "deterministic",
        "settings": {
            "chunk_size": a.chunk_size,
            "chunk_overlap": a.chunk_overlap,
            "top_k": a.top_k,
            "embedding_model": a.embedding_model,
        },
        "index": a.index_summary() if hasattr(a, "index_summary") else None,
    }

# -- API: file upload + indexing ------------------------------------------
UPLOAD_DIR = Path(__file__).parent / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

@app.post("/api/upload")
async def upload_files(files: list[UploadFile] = File(...)):
    """
    Receive one or more files. Save to UPLOAD_DIR. Does NOT index them yet —
    indexing is a separate endpoint so the UI can show file list before indexing
    starts, matching the React mockup's "Index uploaded materials" button.
    """
    saved = []
    for f in files:
        ext = Path(f.filename).suffix.lower()
        if ext not in {".pdf", ".docx", ".pptx", ".csv", ".xlsx", ".xls", ".txt", ".md"}:
            raise HTTPException(400, f"Unsupported file type: {ext}")
        dest = UPLOAD_DIR / f.filename
        with dest.open("wb") as out:
            out.write(await f.read())
        saved.append({"name": f.filename, "size": dest.stat().st_size, "type": ext.lstrip(".")})
    return {"uploaded": saved}

@app.post("/api/index")
def build_index():
    """
    Index everything currently in UPLOAD_DIR. Returns index summary stats
    that the UI uses to populate the four metric cards (Files / Source units /
    Chunks / Index time).
    """
    a = get_assistant()
    files = sorted(UPLOAD_DIR.glob("*"))
    if not files:
        raise HTTPException(400, "No files to index")
    t0 = time.time()
    result = a.build_index([str(f) for f in files])
    elapsed = time.time() - t0
    metrics.log_index(file_count=len(files), elapsed=elapsed,
                      chunk_count=result.get("chunk_count", 0))
    return {
        "files": [{"name": f.name, "type": f.suffix.lstrip(".").lower(),
                   "units": result["file_units"].get(f.name, 0),
                   "chunks": result["file_chunks"].get(f.name, 0)}
                  for f in files],
        "total_files": len(files),
        "total_units": result.get("unit_count", 0),
        "total_chunks": result.get("chunk_count", 0),
        "index_time_seconds": round(elapsed, 2),
    }

@app.post("/api/clear")
def clear_index():
    """Drop all uploaded files and rebuild a fresh empty index."""
    a = get_assistant()
    for f in UPLOAD_DIR.glob("*"):
        f.unlink()
    a.clear_index()
    return {"cleared": True}

# -- Subsequent phases will add more endpoints below this line ------------
