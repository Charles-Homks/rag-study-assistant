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

# -- API: generation ------------------------------------------------------

@app.post("/api/summary")
def generate_summary():
    """Multi-paragraph summary of the indexed corpus, with citations."""
    a = get_assistant()
    t0 = time.time()
    try:
        result = a.generate_summary()
        elapsed = time.time() - t0
        metrics.log_query(kind="summary", mode=result.get("mode"),
                          elapsed=elapsed, citation_count=len(result.get("citations", [])))
        return result
    except Exception as e:
        log.exception("Summary generation failed")
        raise HTTPException(500, str(e))

@app.post("/api/key-points")
def generate_key_points():
    """List of key learning points, with citations."""
    a = get_assistant()
    t0 = time.time()
    try:
        result = a.generate_key_points()
        elapsed = time.time() - t0
        metrics.log_query(kind="key_points", mode=result.get("mode"),
                          elapsed=elapsed, citation_count=len(result.get("citations", [])))
        return result
    except Exception as e:
        log.exception("Key points generation failed")
        raise HTTPException(500, str(e))

@app.post("/api/query")
def query(req: QueryRequest):
    """
    Grounded answer to a free-text question, with the retrieved evidence
    chunks returned alongside the answer (the UI expands these in a panel).
    """
    a = get_assistant()
    t0 = time.time()
    try:
        result = a.query(
            question=req.question,
            top_k=req.top_k,
            source_file_filter=req.source_file_filter,
            source_type_filter=req.source_type_filter,
        )
        elapsed = time.time() - t0
        metrics.log_query(kind="qa", mode=result.get("mode"),
                          elapsed=elapsed, citation_count=len(result.get("citations", [])))
        return result
    except Exception as e:
        log.exception("Query failed")
        raise HTTPException(500, str(e))

@app.post("/api/exam-pack")
def generate_exam_pack(n_questions: int = Form(default=5)):
    """Exam-style questions with model answers."""
    a = get_assistant()
    t0 = time.time()
    try:
        result = a.generate_exam_pack(n_questions=n_questions)
        elapsed = time.time() - t0
        metrics.log_query(
            kind="exam_pack",
            mode=result.get("mode"),
            elapsed=elapsed,
            citation_count=sum(len(q.get("citations", [])) for q in result.get("questions", [])),
        )
        return result
    except Exception as e:
        log.exception("Exam pack generation failed")
        raise HTTPException(500, str(e))


# -- API: settings --------------------------------------------------------

@app.post("/api/settings")
def update_settings(s: SettingsUpdate):
    """
    Update runtime settings. Setting any of chunk_size / chunk_overlap /
    embedding_model invalidates the current index and rebuilds the pipeline.
    Setting openai_api_key flips the mode badge immediately, no restart.
    """
    a = get_assistant()
    pipeline_changed = False
    if s.chunk_size is not None:
        a.chunk_size = s.chunk_size
        pipeline_changed = True
    if s.chunk_overlap is not None:
        a.chunk_overlap = s.chunk_overlap
        pipeline_changed = True
    if s.top_k is not None:
        a.top_k = s.top_k
    if s.embedding_model is not None and s.embedding_model != a.embedding_model:
        a.embedding_model = s.embedding_model
        pipeline_changed = True
    if s.openai_api_key is not None:
        # Empty string is allowed and unsets LLM mode.
        os.environ["OPENAI_API_KEY"] = s.openai_api_key.strip()
    if s.openai_model is not None:
        os.environ["OPENAI_MODEL"] = s.openai_model.strip()
    if pipeline_changed:
        a.clear_index()
        a.rebuild_pipeline()
    return {"index_invalidated": pipeline_changed, "status": get_status()}


# -- API: metrics ---------------------------------------------------------

@app.get("/api/metrics")
def get_metrics():
    """Operational telemetry for the Project metrics tab."""
    return metrics.snapshot()


# -- API: exports ---------------------------------------------------------
EXPORT_DIR = Path(__file__).parent / "exports"
EXPORT_DIR.mkdir(exist_ok=True)
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

@app.post("/api/export/summary")
def export_summary():
    a = get_assistant()
    result = a.generate_summary()
    path = EXPORT_DIR / "summary.docx"
    summary_to_docx(result, str(path))
    return FileResponse(path, filename="study_summary.docx", media_type=DOCX_MIME)

@app.post("/api/export/key-points")
def export_key_points():
    a = get_assistant()
    result = a.generate_key_points()
    path = EXPORT_DIR / "key_points.docx"
    key_points_to_docx(result, str(path))
    return FileResponse(path, filename="key_points.docx", media_type=DOCX_MIME)

@app.post("/api/export/query")
def export_query(req: QueryRequest):
    a = get_assistant()
    result = a.query(
        question=req.question,
        top_k=req.top_k,
        source_file_filter=req.source_file_filter,
        source_type_filter=req.source_type_filter,
    )
    path = EXPORT_DIR / "answer.docx"
    qa_to_docx(result, str(path))
    return FileResponse(path, filename="answer.docx", media_type=DOCX_MIME)

@app.post("/api/export/exam-pack")
def export_exam_pack(n_questions: int = Form(default=5)):
    a = get_assistant()
    result = a.generate_exam_pack(n_questions=n_questions)
    path = EXPORT_DIR / "exam_pack.docx"
    exam_pack_to_docx(result, str(path))
    return FileResponse(path, filename="exam_pack.docx", media_type=DOCX_MIME)


# -- Subsequent phases will add more endpoints below this line ------------
