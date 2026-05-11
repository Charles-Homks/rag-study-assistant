from __future__ import annotations

import time
from typing import List

import streamlit as st

from study_assistant import RAGStudyAssistant, ChunkRecord
from metrics import log_indexing, log_query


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


def main() -> None:
    st.title("RAG-Based Student Study and Research Assistant")
    st.caption(
        "Multi-source academic assistant for summaries, key points, grounded answers, and exam-style revision content."
    )

    with st.sidebar:
        st.header("Settings")
        chunk_size = st.slider("Chunk size (words)", min_value=120, max_value=450, value=220, step=20)
        overlap = st.slider("Chunk overlap (words)", min_value=20, max_value=120, value=40, step=10)
        top_k = st.slider("Top-k retrieval", min_value=2, max_value=10, value=5)
        embedding_model = st.text_input("Embedding model", value="all-MiniLM-L6-v2")
        st.markdown("---")
        st.warning(
            "⚠️ Changing chunk size, overlap, or embedding model resets the index. "
            "Re-upload and re-index your files after adjusting these settings."
        )
        st.markdown("---")
        st.markdown("**Core supported formats**: PDF, DOCX, PPTX, CSV/Excel, TXT/Markdown")
        st.markdown("**Limited support planned later**: HTML/web pages and OCR-based scanned images")

    assistant = get_assistant(chunk_size, overlap, embedding_model)

    st.subheader("1. Upload and index academic materials")
    uploaded_files = st.file_uploader(
        "Upload one or more academic materials",
        type=["pdf", "docx", "pptx", "csv", "xlsx", "xls", "txt", "md"],
        accept_multiple_files=True,
    )

    if st.button("Index uploaded materials", type="primary", disabled=not uploaded_files):
        start = time.perf_counter()
        with st.spinner("Extracting, chunking, embedding, and indexing materials..."):
            stats = assistant.ingest_uploaded_files(uploaded_files or [])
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

    source_options = ["All"] + assistant.available_sources() + sorted({c.source_type.upper() for c in assistant.chunk_records})
    source_filter = st.selectbox("Optional source filter", options=source_options)

    tab1, tab2, tab3, tab4 = st.tabs(
        ["Study summary", "Key points", "Ask question", "Exam questions + model answers"]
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
            summary, chunks = assistant.get_summary(summary_topic, top_k=top_k, source_filter=source_filter)
            _record_query(assistant, "summary", summary_topic, start, chunks)
            st.write(summary)
            st.caption(f"Generated in {time.perf_counter() - start:.2f} seconds")
            render_citations(chunks)
            render_evidence(chunks)

    with tab2:
        st.subheader("Extract key points")
        kp_topic = st.text_input(
            "Topic or focus for key points",
            value="List the key revision points from the uploaded materials",
            key="kp_topic",
        )
        if st.button("Extract key points"):
            start = time.perf_counter()
            points, chunks = assistant.get_key_points(kp_topic, top_k=top_k, source_filter=source_filter)
            _record_query(assistant, "key_points", kp_topic, start, chunks)
            for i, point in enumerate(points, start=1):
                st.write(f"{i}. {point}")
            st.caption(f"Generated in {time.perf_counter() - start:.2f} seconds")
            render_citations(chunks)
            render_evidence(chunks)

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
            answer, chunks = assistant.answer(question, top_k=top_k, source_filter=source_filter)
            _record_query(assistant, "ask", question, start, chunks)
            st.write(answer)
            st.caption(f"Generated in {time.perf_counter() - start:.2f} seconds")
            render_citations(chunks)
            render_evidence(chunks)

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
                source_filter=source_filter,
                count=question_count,
            )
            _record_query(assistant, "exam_pack", exam_topic, start, chunks)
            for idx, (q, a) in enumerate(zip(questions, answers), start=1):
                st.markdown(f"**Question {idx}:** {q}")
                st.markdown(f"**Model answer {idx}:** {a}")
                st.markdown("---")
            st.caption(f"Generated in {time.perf_counter() - start:.2f} seconds")
            render_citations(chunks)
            render_evidence(chunks)


if __name__ == "__main__":
    main()
