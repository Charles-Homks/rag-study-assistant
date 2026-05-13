"""Word-document export for any of the four generation tabs (task 7).

Produces an in-memory .docx as bytes so Streamlit can hand it to the user
via ``st.download_button`` without touching disk.

Each export contains exactly the data the brief requires:
    tab title · query · generated content · citations · evidence excerpts
    (first 300 chars each) · generation timestamp · mode · model name (LLM only)
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

from docx import Document
from docx.shared import Pt, RGBColor

from study_assistant import ChunkRecord


DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)

# Brand-aligned colour for headings (gold from the design tokens).
_GOLD = RGBColor(0xD4, 0xAF, 0x37)


def _trim(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def build_docx(
    tab_title: str,
    query: str,
    sections: Sequence[Tuple[str, str]],
    chunks: Sequence[ChunkRecord],
    mode: str,
    model_name: Optional[str] = None,
    generated_at: Optional[datetime] = None,
) -> bytes:
    """Render a .docx and return its raw bytes.

    Parameters
    ----------
    tab_title  : e.g. ``"Study summary"`` — appears as the document title.
    query      : the user-supplied topic / question.
    sections   : list of ``(subheading, body)`` pairs in render order.
                 For a summary this is ``[("Summary", text)]``; for an
                 exam pack it interleaves question/model-answer pairs.
    chunks     : the retrieved evidence used to produce ``sections``.
    mode       : "llm" or "fallback".
    model_name : model identifier shown only when mode == "llm".
    generated_at : optional override for the timestamp (mainly for tests).
    """
    ts = generated_at or datetime.now(timezone.utc)
    doc = Document()

    # --- Title --------------------------------------------------------------
    title = doc.add_heading(tab_title, level=0)
    for run in title.runs:
        run.font.color.rgb = _GOLD

    # --- Meta block ---------------------------------------------------------
    meta = doc.add_paragraph()
    meta.add_run("Generated: ").bold = True
    meta.add_run(ts.strftime("%Y-%m-%d %H:%M:%S UTC") + "    ")
    meta.add_run("Mode: ").bold = True
    meta.add_run(mode)
    if mode == "llm" and model_name:
        meta.add_run("    ")
        meta.add_run("Model: ").bold = True
        meta.add_run(model_name)

    # --- Query --------------------------------------------------------------
    doc.add_heading("Query", level=1)
    doc.add_paragraph(query or "(no query supplied)")

    # --- Generated content sections -----------------------------------------
    doc.add_heading("Generated content", level=1)
    if not sections:
        doc.add_paragraph("(no content)")
    for subheading, body in sections:
        if subheading:
            doc.add_heading(subheading, level=2)
        if body:
            for line in str(body).splitlines() or [str(body)]:
                doc.add_paragraph(line)

    # --- Citations ----------------------------------------------------------
    doc.add_heading("Citations", level=1)
    if not chunks:
        doc.add_paragraph("(no citations)")
    else:
        seen = set()
        for chunk in chunks:
            cit = chunk.citation()
            if cit in seen:
                continue
            seen.add(cit)
            doc.add_paragraph(cit, style="List Bullet")

    # --- Evidence excerpts --------------------------------------------------
    doc.add_heading("Evidence excerpts", level=1)
    if not chunks:
        doc.add_paragraph("(no evidence)")
    else:
        for idx, chunk in enumerate(chunks, start=1):
            sub = doc.add_paragraph()
            sub.add_run(f"{idx}. {chunk.citation()}").bold = True
            doc.add_paragraph(_trim(chunk.text, 300))

    # --- Footer note --------------------------------------------------------
    footer = doc.add_paragraph()
    note = footer.add_run(
        "Exported from the RAG Study Assistant — verify against original "
        "sources before citing in coursework or examinations."
    )
    note.italic = True
    note.font.size = Pt(9)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# --- Convenience builders --------------------------------------------------
# Each generation tab calls these to assemble the right ``sections`` shape.

def sections_for_summary(summary_text: str) -> List[Tuple[str, str]]:
    return [("Summary", summary_text)]


def sections_for_key_points(points: Iterable[str]) -> List[Tuple[str, str]]:
    return [(f"Key point {i}", p) for i, p in enumerate(points, start=1)]


def sections_for_answer(answer_text: str) -> List[Tuple[str, str]]:
    return [("Answer", answer_text)]


def sections_for_exam_pack(
    questions: Iterable[str], answers: Iterable[str]
) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for i, (q, a) in enumerate(zip(questions, answers), start=1):
        out.append((f"Question {i}", q))
        out.append((f"Model answer {i}", a))
    return out


# === V2 FastAPI adapter ======================================================
# The brief V2 main.py imports four ``*_to_docx`` functions. Each takes the
# JSON-shaped result dict that a generation endpoint produced, plus an output
# path, and writes a .docx to disk. They are thin wrappers on top of
# ``build_docx`` above — no separate document logic.

def _citations_as_chunks_facade(citations):
    """Adapt a list of citation dicts to objects with a ``.citation()`` method
    and a ``.text`` attribute, which is what ``build_docx`` expects.
    Phase 3 result shape: each citation has ``file``, ``type``, ``loc``,
    ``score`` and optionally ``excerpt``.
    """
    class _Stub:
        def __init__(self, c):
            self.source_name = c.get("file", "?")
            self.source_type = c.get("type", "?")
            self.location = c.get("loc", "")
            self.text = c.get("excerpt", "") or c.get("text", "")
        def citation(self) -> str:
            return f"{self.source_name} — {self.location}".strip(" —")
    return [_Stub(c) for c in (citations or [])]


def _resolve_model(result: dict) -> Optional[str]:
    if result.get("mode") == "llm":
        return result.get("model") or "gpt-4o-mini"
    return None


def summary_to_docx(result: dict, path: str) -> str:
    body = "\n\n".join(result.get("paragraphs") or [])
    data = build_docx(
        tab_title="Study summary",
        query=result.get("query") or "(corpus-wide summary)",
        sections=sections_for_summary(body),
        chunks=_citations_as_chunks_facade(result.get("citations")),
        mode=result.get("mode", "fallback"),
        model_name=_resolve_model(result),
    )
    Path(path).write_bytes(data)
    return path


def key_points_to_docx(result: dict, path: str) -> str:
    data = build_docx(
        tab_title="Key points",
        query=result.get("query") or "(corpus-wide key points)",
        sections=sections_for_key_points(result.get("points") or []),
        chunks=_citations_as_chunks_facade(result.get("citations")),
        mode=result.get("mode", "fallback"),
        model_name=_resolve_model(result),
    )
    Path(path).write_bytes(data)
    return path


def qa_to_docx(result: dict, path: str) -> str:
    body = "\n\n".join(result.get("paragraphs") or [])
    data = build_docx(
        tab_title="Question and answer",
        query=result.get("question") or result.get("query") or "(question)",
        sections=sections_for_answer(body),
        chunks=_citations_as_chunks_facade(result.get("citations")),
        mode=result.get("mode", "fallback"),
        model_name=_resolve_model(result),
    )
    Path(path).write_bytes(data)
    return path


def exam_pack_to_docx(result: dict, path: str) -> str:
    questions = [q.get("q", "") for q in (result.get("questions") or [])]
    answers = [q.get("a", "") for q in (result.get("questions") or [])]
    # Flatten citations across all exam questions for the evidence section.
    flat_citations = []
    for q in (result.get("questions") or []):
        flat_citations.extend(q.get("citations") or [])
    data = build_docx(
        tab_title="Exam pack",
        query=result.get("query") or "(corpus-wide exam pack)",
        sections=sections_for_exam_pack(questions, answers),
        chunks=_citations_as_chunks_facade(flat_citations),
        mode=result.get("mode", "fallback"),
        model_name=_resolve_model(result),
    )
    Path(path).write_bytes(data)
    return path
