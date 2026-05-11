from __future__ import annotations

import time
from typing import List, Tuple

import streamlit as st

from study_assistant import RAGStudyAssistant, ChunkRecord
from metrics import log_indexing, log_query, load_metrics
from exporters import (
    DOCX_MIME,
    build_docx,
    sections_for_summary,
    sections_for_key_points,
    sections_for_answer,
    sections_for_exam_pack,
)


# --- Task 10 helpers: keep uploaded files alive across settings changes ---

class _StashedFile:
    """Adapter so bytes cached in session_state look like an uploaded file.

    ``RAGStudyAssistant.ingest_uploaded_files`` only needs ``.name`` and
    one of ``.read`` / ``.getvalue``. This minimal adapter satisfies both,
    so task 10's auto-re-ingest can replay the original upload without
    asking the user.
    """

    def __init__(self, name: str, data: bytes) -> None:
        self.name = name
        self._data = data

    def read(self) -> bytes:
        return self._data

    def getvalue(self) -> bytes:
        return self._data


def _snapshot_uploads(uploaded_files) -> List[Tuple[str, bytes]]:
    """Read every Streamlit UploadedFile into ``(name, bytes)`` pairs."""
    out: List[Tuple[str, bytes]] = []
    for uf in uploaded_files or []:
        if hasattr(uf, "getvalue"):
            data = uf.getvalue()
        else:
            data = uf.read()
        out.append((getattr(uf, "name", "uploaded_file"), data))
    return out


def _clear_generation_results() -> None:
    """Drop cached tab outputs (citations from prior index are now stale)."""
    for key in ("result_summary", "result_key_points",
                "result_ask", "result_exam_pack"):
        st.session_state.pop(key, None)


def _resolve_mode(assistant: RAGStudyAssistant) -> str:
    return assistant.generator.last_mode or (
        "llm" if assistant.generator._openai_available else "fallback"
    )


# Task 9: shown when the two-axis filter excludes every chunk.
EMPTY_FILTER_MSG = (
    "No matching evidence in the selected sources. "
    "Try a broader filter or different keywords."
)


def _record_query(assistant: RAGStudyAssistant, tab: str, query: str,
                  start: float, chunks: List[ChunkRecord]) -> None:
    """Latency + mode + retrieval count for one generation call."""
    latency_ms = (time.perf_counter() - start) * 1000.0
    mode = assistant.generator.last_mode or (
        "llm" if assistant.generator._openai_available else "fallback"
    )
    log_query(
        tab=tab,
        query=query,
        mode=mode,
        latency_ms=latency_ms,
        chunks_retrieved=len(chunks),
    )


st.set_page_config(
    page_title="RAG Study Assistant",
    page_icon="📚",
    layout="wide",
)


@st.cache_resource(show_spinner=False)
def get_assistant(chunk_size: int, overlap: int, embedding_model: str) -> RAGStudyAssistant:
    return RAGStudyAssistant(chunk_size=chunk_size, overlap=overlap, embedding_model=embedding_model)


def render_citations(chunks: List[ChunkRecord]) -> None:
    if not chunks:
        st.info("No evidence chunks were retrieved.")
        return
    st.markdown("### Source-aware citations")
    seen = set()
    for chunk in chunks:
        citation = chunk.citation()
        if citation not in seen:
            seen.add(citation)
            st.write(f"- {citation}")


def render_evidence(chunks: List[ChunkRecord]) -> None:
    if not chunks:
        return
    st.markdown("### Supporting evidence")
    for idx, chunk in enumerate(chunks, start=1):
        with st.expander(f"Evidence {idx}: {chunk.citation()}"):
            st.write(chunk.text)


_GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }
h1, h2, h3 { font-family: 'Fraunces', serif; font-weight: 600; letter-spacing: -0.01em; }
code, .mono { font-family: 'IBM Plex Mono', monospace; }

/* Soften card edges and accent buttons */
.stButton > button { border: 1px solid #3A3D44; border-radius: 8px; }
.stButton > button:hover { border-color: #D4AF37; color: #D4AF37; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.stExpander { border: 1px solid #3A3D44; border-radius: 8px; }
</style>
"""


def _inject_global_css() -> None:
    """Inject Fraunces / IBM Plex Sans + button styling once per script run."""
    st.markdown(_GLOBAL_CSS, unsafe_allow_html=True)


def _render_top_bar(assistant: RAGStudyAssistant) -> None:
    """Title + LLM/Fallback mode badge (task 6).

    Green badge when the OpenAI client is initialised AND the most recent
    LLM call did not fall back. Amber otherwise. Examiners can see at a
    glance whether the live demo is on the real model or the deterministic
    fallback.
    """
    gen = assistant.generator
    available = bool(gen._openai_available)
    fell_back = gen.last_mode == "fallback"
    is_llm = available and not fell_back

    if is_llm:
        badge_bg = "#7FB069"  # green
        badge_text = f"LLM mode · {gen.model_name}"
    else:
        badge_bg = "#E8B547"  # amber
        badge_text = "Fallback mode · deterministic"

    html = f"""
    <div style="display:flex;align-items:center;justify-content:space-between;
                gap:16px;flex-wrap:wrap;margin:0 0 0.25rem 0;">
      <h1 style="margin:0;font-family:'Fraunces',serif;font-weight:600;
                 letter-spacing:-0.01em;line-height:1.15;">
        RAG-Based Student Study and Research Assistant
      </h1>
      <span style="display:inline-flex;align-items:center;gap:8px;
                   padding:6px 14px;background:{badge_bg};color:#1F2024;
                   border-radius:999px;font-size:13px;font-weight:600;
                   white-space:nowrap;
                   font-family:'IBM Plex Sans',system-ui,sans-serif;">
        <span style="width:8px;height:8px;background:#1F2024;
                     border-radius:50%;opacity:0.85;"></span>
        {badge_text}
      </span>
    </div>
    <p style="color:#B6B0A4;margin:0 0 1rem 0;
              font-family:'IBM Plex Sans',system-ui,sans-serif;font-size:14px;">
      Multi-source academic assistant for summaries, key points,
      grounded answers, and exam-style revision content.
    </p>
    """
    st.markdown(html, unsafe_allow_html=True)


def main() -> None:
    _inject_global_css()
    with st.sidebar:
        st.header("Settings")
        chunk_size = st.slider("Chunk size (words)", min_value=120, max_value=450, value=220, step=20)
        overlap = st.slider("Chunk overlap (words)", min_value=20, max_value=120, value=40, step=10)
        top_k = st.slider("Top-k retrieval", min_value=2, max_value=10, value=5)
        embedding_model = st.text_input("Embedding model", value="all-MiniLM-L6-v2")
        st.markdown("---")
        st.caption(
            "Changing chunk size, overlap, or embedding model rebuilds the "
            "index automatically from the most recently uploaded files. "
            "Use **Clear index** to start fresh."
        )
        st.markdown("---")
        st.markdown("**Core supported formats**: PDF, DOCX, PPTX, CSV/Excel, TXT/Markdown")
        st.markdown("**Limited support planned later**: HTML/web pages and OCR-based scanned images")

    assistant = get_assistant(chunk_size, overlap, embedding_model)
    _render_top_bar(assistant)

    # ---- Task 10: auto re-ingest from cached bytes after settings change ---
    # ``get_assistant`` is keyed on chunk_size/overlap/embedding_model, so
    # changing any of them gets us a fresh empty assistant. If we still
    # hold the original upload bytes from a previous indexing run, replay
    # them silently so the user does not have to re-upload.
    if (not assistant.chunk_records) and st.session_state.get("uploaded_bytes"):
        cached: List[Tuple[str, bytes]] = st.session_state["uploaded_bytes"]
        with st.spinner(
            f"Settings changed — re-indexing {len(cached)} cached file(s)..."
        ):
            stats = assistant.ingest_uploaded_files(
                [_StashedFile(name, data) for name, data in cached]
            )
        log_indexing(stats)
        _clear_generation_results()
        st.info(
            f"Re-indexed {stats['source_units']} source units / "
            f"{stats['chunks']} chunks from the previously uploaded files."
        )

    st.subheader("1. Upload and index academic materials")
    uploaded_files = st.file_uploader(
        "Upload one or more academic materials",
        type=["pdf", "docx", "pptx", "csv", "xlsx", "xls", "txt", "md"],
        accept_multiple_files=True,
    )

    index_col, clear_col = st.columns([3, 1])
    with index_col:
        do_index = st.button(
            "Index uploaded materials",
            type="primary",
            disabled=not uploaded_files,
        )
    with clear_col:
        do_clear = st.button(
            "Clear index",
            help="Drop all indexed content and forget cached uploads.",
        )

    if do_clear:
        st.session_state["uploaded_bytes"] = []
        _clear_generation_results()
        st.cache_resource.clear()
        st.success("Index cleared. Upload fresh files to begin.")
        st.rerun()

    if do_index:
        # Snapshot bytes BEFORE handing the wrappers to the ingester so we
        # can replay them after a settings change without re-uploading.
        snapshot = _snapshot_uploads(uploaded_files)
        st.session_state["uploaded_bytes"] = snapshot
        _clear_generation_results()
        start = time.perf_counter()
        with st.spinner("Extracting, chunking, embedding, and indexing materials..."):
            stats = assistant.ingest_uploaded_files(
                [_StashedFile(name, data) for name, data in snapshot]
            )
        elapsed = time.perf_counter() - start
        log_indexing(stats)
        st.success(f"Indexing complete in {elapsed:.2f} seconds.")
        col1, col2, col3 = st.columns(3)
        col1.metric("Source units", stats["source_units"])
        col2.metric("Chunks", stats["chunks"])
        col3.metric("File types", len(stats["by_type"]))
        if stats["by_type"]:
            st.write("**Units by type:**", stats["by_type"])
        if stats["errors"]:
            st.warning("Some files could not be processed:")
            for err in stats["errors"]:
                st.write(f"- {err}")

    if not assistant.chunk_records:
        st.info("Upload and index files to begin.")
        return

    # --- Two-axis filter row (task 8) ---------------------------------------
    file_col, type_col = st.columns(2)
    with file_col:
        source_file = st.selectbox(
            "Source file",
            options=["All files"] + assistant.available_sources(),
            key="filter_source_file",
        )
    with type_col:
        source_type = st.selectbox(
            "Source type",
            options=["All types", "PDF", "DOCX", "PPTX", "CSV", "XLSX", "TXT", "MD"],
            key="filter_source_type",
        )

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "Study summary",
            "Key points",
            "Ask question",
            "Exam questions + model answers",
            "Project metrics",
        ]
    )

    with tab1:
        st.subheader("Generate a study summary")
        summary_topic = st.text_input(
            "Topic or focus for summary",
            value="Summarise the main ideas in the uploaded materials",
            key="summary_topic",
        )
        if st.button("Generate summary"):
            start = time.perf_counter()
            summary, chunks = assistant.get_summary(
                summary_topic, top_k=top_k,
                source_file=source_file, source_type=source_type,
            )
            elapsed = time.perf_counter() - start
            _record_query(assistant, "summary", summary_topic, start, chunks)
            if not chunks:
                st.session_state["result_summary"] = {"empty": True}
            else:
                st.session_state["result_summary"] = {
                    "empty": False,
                    "query": summary_topic,
                    "text": summary,
                    "chunks": chunks,
                    "elapsed": elapsed,
                    "mode": _resolve_mode(assistant),
                    "model_name": assistant.generator.model_name,
                }
        res = st.session_state.get("result_summary")
        if res and res.get("empty"):
            st.warning(EMPTY_FILTER_MSG)
        elif res:
            st.write(res["text"])
            st.caption(f"Generated in {res['elapsed']:.2f} seconds")
            render_citations(res["chunks"])
            render_evidence(res["chunks"])
            docx_bytes = build_docx(
                tab_title="Study summary",
                query=res["query"],
                sections=sections_for_summary(res["text"]),
                chunks=res["chunks"],
                mode=res["mode"],
                model_name=res["model_name"] if res["mode"] == "llm" else None,
            )
            st.download_button(
                "Export to .docx",
                data=docx_bytes,
                file_name="study_summary.docx",
                mime=DOCX_MIME,
                key="dl_summary",
            )

    with tab2:
        st.subheader("Extract key points")
        kp_topic = st.text_input(
            "Topic or focus for key points",
            value="List the key revision points from the uploaded materials",
            key="kp_topic",
        )
        if st.button("Extract key points"):
            start = time.perf_counter()
            points, chunks = assistant.get_key_points(
                kp_topic, top_k=top_k,
                source_file=source_file, source_type=source_type,
            )
            elapsed = time.perf_counter() - start
            _record_query(assistant, "key_points", kp_topic, start, chunks)
            if not chunks:
                st.session_state["result_key_points"] = {"empty": True}
            else:
                st.session_state["result_key_points"] = {
                    "empty": False,
                    "query": kp_topic,
                    "points": list(points),
                    "chunks": chunks,
                    "elapsed": elapsed,
                    "mode": _resolve_mode(assistant),
                    "model_name": assistant.generator.model_name,
                }
        res = st.session_state.get("result_key_points")
        if res and res.get("empty"):
            st.warning(EMPTY_FILTER_MSG)
        elif res:
            for i, point in enumerate(res["points"], start=1):
                st.write(f"{i}. {point}")
            st.caption(f"Generated in {res['elapsed']:.2f} seconds")
            render_citations(res["chunks"])
            render_evidence(res["chunks"])
            docx_bytes = build_docx(
                tab_title="Key points",
                query=res["query"],
                sections=sections_for_key_points(res["points"]),
                chunks=res["chunks"],
                mode=res["mode"],
                model_name=res["model_name"] if res["mode"] == "llm" else None,
            )
            st.download_button(
                "Export to .docx",
                data=docx_bytes,
                file_name="key_points.docx",
                mime=DOCX_MIME,
                key="dl_key_points",
            )

    with tab3:
        st.subheader("Ask a detailed grounded question")
        question = st.text_area(
            "Enter your study or research question",
            value="What are the main concepts explained in the uploaded materials?",
            key="question_box",
            height=120,
        )
        if st.button("Answer question"):
            start = time.perf_counter()
            answer, chunks = assistant.answer(
                question, top_k=top_k,
                source_file=source_file, source_type=source_type,
            )
            elapsed = time.perf_counter() - start
            _record_query(assistant, "ask", question, start, chunks)
            if not chunks:
                st.session_state["result_ask"] = {"empty": True}
            else:
                st.session_state["result_ask"] = {
                    "empty": False,
                    "query": question,
                    "text": answer,
                    "chunks": chunks,
                    "elapsed": elapsed,
                    "mode": _resolve_mode(assistant),
                    "model_name": assistant.generator.model_name,
                }
        res = st.session_state.get("result_ask")
        if res and res.get("empty"):
            st.warning(EMPTY_FILTER_MSG)
        elif res:
            st.write(res["text"])
            st.caption(f"Generated in {res['elapsed']:.2f} seconds")
            render_citations(res["chunks"])
            render_evidence(res["chunks"])
            docx_bytes = build_docx(
                tab_title="Ask question",
                query=res["query"],
                sections=sections_for_answer(res["text"]),
                chunks=res["chunks"],
                mode=res["mode"],
                model_name=res["model_name"] if res["mode"] == "llm" else None,
            )
            st.download_button(
                "Export to .docx",
                data=docx_bytes,
                file_name="answer.docx",
                mime=DOCX_MIME,
                key="dl_ask",
            )

    with tab4:
        st.subheader("Generate exam-style questions and model answers")
        exam_topic = st.text_input(
            "Topic or focus for exam generation",
            value="Generate revision questions from the uploaded materials",
            key="exam_topic",
        )
        question_count = st.slider("Number of questions", min_value=3, max_value=8, value=5)
        if st.button("Generate exam pack"):
            start = time.perf_counter()
            questions, answers, chunks = assistant.exam_pack(
                exam_topic,
                top_k=top_k,
                source_file=source_file,
                source_type=source_type,
                count=question_count,
            )
            elapsed = time.perf_counter() - start
            _record_query(assistant, "exam_pack", exam_topic, start, chunks)
            if not chunks:
                st.session_state["result_exam_pack"] = {"empty": True}
            else:
                st.session_state["result_exam_pack"] = {
                    "empty": False,
                    "query": exam_topic,
                    "questions": list(questions),
                    "answers": list(answers),
                    "chunks": chunks,
                    "elapsed": elapsed,
                    "mode": _resolve_mode(assistant),
                    "model_name": assistant.generator.model_name,
                }
        res = st.session_state.get("result_exam_pack")
        if res and res.get("empty"):
            st.warning(EMPTY_FILTER_MSG)
        elif res:
            for idx, (q, a) in enumerate(zip(res["questions"], res["answers"]), start=1):
                st.markdown(f"**Question {idx}:** {q}")
                st.markdown(f"**Model answer {idx}:** {a}")
                st.markdown("---")
            st.caption(f"Generated in {res['elapsed']:.2f} seconds")
            render_citations(res["chunks"])
            render_evidence(res["chunks"])
            docx_bytes = build_docx(
                tab_title="Exam pack",
                query=res["query"],
                sections=sections_for_exam_pack(res["questions"], res["answers"]),
                chunks=res["chunks"],
                mode=res["mode"],
                model_name=res["model_name"] if res["mode"] == "llm" else None,
            )
            st.download_button(
                "Export to .docx",
                data=docx_bytes,
                file_name="exam_pack.docx",
                mime=DOCX_MIME,
                key="dl_exam_pack",
            )

    with tab5:
        render_metrics_tab()


def render_metrics_tab() -> None:
    """Chapter-Four evidence dashboard: live metrics from logs/metrics.jsonl."""
    st.subheader("Project metrics")
    st.caption(
        "Live indexing and query telemetry. Persisted across sessions in "
        "`logs/metrics.jsonl`."
    )

    df = load_metrics()
    if df.empty:
        st.info(
            "No metrics recorded yet. Index a few documents and run any "
            "generation tab to populate this dashboard."
        )
        return

    queries = df[df["kind"] == "query"].copy() if "kind" in df.columns else df.iloc[0:0]
    indexing = df[df["kind"] == "indexing"].copy() if "kind" in df.columns else df.iloc[0:0]

    # ---- 4 summary cards ----------------------------------------------------
    total_queries = int(len(queries))
    avg_latency = float(queries["latency_ms"].mean()) if total_queries else 0.0
    if total_queries:
        llm_share = float((queries["mode"] == "llm").mean()) * 100.0
    else:
        llm_share = 0.0
    total_chunks_indexed = int(indexing["chunks"].sum()) if not indexing.empty else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total queries", total_queries)
    c2.metric("Avg latency (ms)", f"{avg_latency:,.0f}")
    c3.metric("LLM mode share", f"{llm_share:.0f}%")
    c4.metric("Total chunks indexed", total_chunks_indexed)

    if queries.empty:
        st.info(
            "Indexing rows recorded, but no query rows yet — try a tab "
            "above to populate the charts."
        )
        return

    # Theme tokens (must match Claude Design palette)
    GOLD = "#D4AF37"
    GREEN = "#7FB069"
    AMBER = "#E8B547"

    # ---- Chart 1: latency over time -----------------------------------------
    st.markdown("##### Latency over time")
    latency_series = (
        queries.set_index("timestamp")[["latency_ms"]]
        .sort_index()
        .rename(columns={"latency_ms": "Latency (ms)"})
    )
    st.line_chart(latency_series, color=GOLD, height=220)

    # ---- Chart 2: queries per day -------------------------------------------
    st.markdown("##### Queries per day")
    per_day = (
        queries.assign(day=queries["timestamp"].dt.tz_convert(None).dt.floor("D"))
        .groupby("day")
        .size()
        .rename("Queries")
        .to_frame()
    )
    st.line_chart(per_day, color=GREEN, height=220)

    # ---- Chart 3: mode distribution by day ----------------------------------
    st.markdown("##### Mode distribution by day")
    mode_by_day = (
        queries.assign(day=queries["timestamp"].dt.tz_convert(None).dt.floor("D"))
        .groupby(["day", "mode"])
        .size()
        .unstack(fill_value=0)
        .sort_index()
    )
    # Map mode columns to a stable palette (gold = llm, amber = fallback).
    mode_colors = []
    for col in mode_by_day.columns:
        if col == "llm":
            mode_colors.append(GOLD)
        elif col == "fallback":
            mode_colors.append(AMBER)
        else:
            mode_colors.append(GREEN)
    st.line_chart(mode_by_day, color=mode_colors, height=220)

    # ---- Last 20 query rows -------------------------------------------------
    st.markdown("##### Recent queries")
    recent = (
        queries.sort_values("timestamp", ascending=False)
        .head(20)[["timestamp", "tab", "mode", "latency_ms", "chunks_retrieved", "query"]]
        .reset_index(drop=True)
    )
    st.dataframe(recent, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
