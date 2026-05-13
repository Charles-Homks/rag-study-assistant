from __future__ import annotations

import io
import json
import os
import re
import textwrap
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

# Optional imports. The app degrades gracefully if some packages are missing.
try:
    import fitz  # PyMuPDF
except Exception:  # pragma: no cover
    fitz = None

try:
    from docx import Document
except Exception:  # pragma: no cover
    Document = None

try:
    from pptx import Presentation
except Exception:  # pragma: no cover
    Presentation = None

try:
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover
    SentenceTransformer = None

try:
    import faiss  # type: ignore
except Exception:  # pragma: no cover
    faiss = None


SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".pptx",
    ".txt",
    ".md",
    ".csv",
    ".xlsx",
    ".xls",
}


@dataclass
class SourceRecord:
    source_name: str
    source_type: str
    location: str
    text: str
    section: Optional[str] = None


@dataclass
class ChunkRecord:
    chunk_id: str
    source_name: str
    source_type: str
    location: str
    text: str
    section: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def citation(self) -> str:
        if self.source_type == "pdf":
            return f"{self.source_name}, p. {self.location}"
        if self.source_type == "docx":
            label = self.section or self.location
            return f"{self.source_name}, section: {label}"
        if self.source_type == "pptx":
            return f"{self.source_name}, slide {self.location}"
        if self.source_type in {"csv", "xlsx", "xls"}:
            return f"{self.source_name}, {self.location}"
        if self.source_type in {"txt", "md"}:
            label = self.section or self.location
            return f"{self.source_name}, {label}"
        return f"{self.source_name}, {self.location}"


class ExtractionError(Exception):
    pass


class MultiSourceExtractor:
    """Extracts text + citation-friendly metadata from supported files."""

    def extract_from_bytes(self, file_name: str, content: bytes) -> List[SourceRecord]:
        ext = Path(file_name).suffix.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            raise ExtractionError(f"Unsupported file type: {ext}")

        if ext == ".pdf":
            return self._extract_pdf(file_name, content)
        if ext == ".docx":
            return self._extract_docx(file_name, content)
        if ext == ".pptx":
            return self._extract_pptx(file_name, content)
        if ext in {".txt", ".md"}:
            return self._extract_text(file_name, content, ext[1:])
        if ext in {".csv", ".xlsx", ".xls"}:
            return self._extract_spreadsheet(file_name, content, ext[1:])
        raise ExtractionError(f"No extractor defined for: {ext}")

    def _clean_text(self, text: str) -> str:
        text = text.replace("\xa0", " ")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    def _extract_pdf(self, file_name: str, content: bytes) -> List[SourceRecord]:
        if fitz is None:
            raise ExtractionError("PyMuPDF is not installed. Please install pymupdf.")
        records: List[SourceRecord] = []
        doc = fitz.open(stream=content, filetype="pdf")
        for i, page in enumerate(doc, start=1):
            text = self._clean_text(page.get_text("text"))
            if text:
                records.append(SourceRecord(file_name, "pdf", str(i), text))
        return records

    def _extract_docx(self, file_name: str, content: bytes) -> List[SourceRecord]:
        if Document is None:
            raise ExtractionError("python-docx is not installed. Please install python-docx.")
        records: List[SourceRecord] = []
        doc = Document(io.BytesIO(content))
        current_heading = "Document Start"
        buffer: List[str] = []
        section_count = 0

        def flush() -> None:
            nonlocal buffer, section_count
            text = self._clean_text("\n".join(buffer))
            if text:
                section_count += 1
                records.append(
                    SourceRecord(
                        file_name,
                        "docx",
                        f"Block {section_count}",
                        text,
                        section=current_heading,
                    )
                )
            buffer = []

        for para in doc.paragraphs:
            txt = para.text.strip()
            if not txt:
                continue
            style_name = getattr(para.style, "name", "") or ""
            if style_name.lower().startswith("heading"):
                flush()
                current_heading = txt
            else:
                buffer.append(txt)
        flush()
        return records

    def _extract_pptx(self, file_name: str, content: bytes) -> List[SourceRecord]:
        if Presentation is None:
            raise ExtractionError("python-pptx is not installed. Please install python-pptx.")
        prs = Presentation(io.BytesIO(content))
        records: List[SourceRecord] = []
        for idx, slide in enumerate(prs.slides, start=1):
            parts: List[str] = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    parts.append(shape.text)
            text = self._clean_text("\n".join(parts))
            if text:
                records.append(SourceRecord(file_name, "pptx", str(idx), text))
        return records

    def _extract_text(self, file_name: str, content: bytes, source_type: str) -> List[SourceRecord]:
        raw = content.decode("utf-8", errors="ignore")
        lines = raw.splitlines()
        records: List[SourceRecord] = []
        current_heading = "Section 1"
        buffer: List[str] = []
        block = 0

        def flush() -> None:
            nonlocal block, buffer
            text = self._clean_text("\n".join(buffer))
            if text:
                block += 1
                records.append(SourceRecord(file_name, source_type, f"Chunk {block}", text, section=current_heading))
            buffer = []

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("#"):
                flush()
                current_heading = stripped.lstrip("# ") or current_heading
            else:
                buffer.append(stripped)
        flush()
        if not records:
            text = self._clean_text(raw)
            if text:
                records.append(SourceRecord(file_name, source_type, "Chunk 1", text, section=current_heading))
        return records

    def _extract_spreadsheet(self, file_name: str, content: bytes, source_type: str) -> List[SourceRecord]:
        records: List[SourceRecord] = []
        if source_type == "csv":
            df = pd.read_csv(io.BytesIO(content))
            rows = self._dataframe_to_records(df, file_name, "csv", "Sheet1")
            records.extend(rows)
            return records

        excel = pd.ExcelFile(io.BytesIO(content))
        for sheet_name in excel.sheet_names:
            df = excel.parse(sheet_name)
            rows = self._dataframe_to_records(df, file_name, source_type, sheet_name)
            records.extend(rows)
        return records

    def _dataframe_to_records(
        self, df: pd.DataFrame, file_name: str, source_type: str, sheet_name: str
    ) -> List[SourceRecord]:
        records: List[SourceRecord] = []
        if df.empty:
            return records
        df = df.fillna("")
        for row_idx, (_, row) in enumerate(df.iterrows(), start=1):
            pairs = []
            for col in df.columns:
                value = str(row[col]).strip()
                if value:
                    pairs.append(f"{col}: {value}")
            text = self._clean_text("; ".join(pairs))
            if text:
                location = f"{sheet_name}, row {row_idx}"
                records.append(SourceRecord(file_name, source_type, location, text, section=sheet_name))
        return records


class Chunker:
    def __init__(self, chunk_size: int = 700, overlap: int = 120):
        if overlap >= chunk_size:
            raise ValueError("overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_records(self, records: List[SourceRecord]) -> List[ChunkRecord]:
        chunks: List[ChunkRecord] = []
        for rec_idx, record in enumerate(records, start=1):
            pieces = self._chunk_text(record.text)
            for part_idx, piece in enumerate(pieces, start=1):
                chunk_id = f"{record.source_type}-{rec_idx}-{part_idx}"
                chunks.append(
                    ChunkRecord(
                        chunk_id=chunk_id,
                        source_name=record.source_name,
                        source_type=record.source_type,
                        location=record.location,
                        text=piece,
                        section=record.section,
                        metadata={
                            "source_name": record.source_name,
                            "source_type": record.source_type,
                            "location": record.location,
                            "section": record.section,
                        },
                    )
                )
        return chunks

    def _chunk_text(self, text: str) -> List[str]:
        words = text.split()
        if not words:
            return []
        chunks = []
        start = 0
        while start < len(words):
            end = min(start + self.chunk_size, len(words))
            chunk = " ".join(words[start:end]).strip()
            if chunk:
                chunks.append(chunk)
            if end == len(words):
                break
            start = max(0, end - self.overlap)
        return chunks


class Embedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None

    @property
    def model(self):
        if self._model is None:
            if SentenceTransformer is None:
                raise RuntimeError(
                    "sentence-transformers is not installed. Please install it to create embeddings."
                )
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def encode(self, texts: List[str]) -> np.ndarray:
        vectors = self.model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
        return np.array(vectors, dtype="float32")


class VectorStore:
    def __init__(self) -> None:
        self.chunks: List[ChunkRecord] = []
        self.embeddings: Optional[np.ndarray] = None
        self.index = None

    def build(self, chunks: List[ChunkRecord], embeddings: np.ndarray) -> None:
        self.chunks = chunks
        self.embeddings = embeddings
        if faiss is not None:
            dim = embeddings.shape[1]
            self.index = faiss.IndexFlatIP(dim)
            self.index.add(embeddings)
        else:
            self.index = None

    def search(self, query_vector: np.ndarray, top_k: int = 5) -> List[Tuple[ChunkRecord, float]]:
        if self.embeddings is None or not self.chunks:
            return []
        q = query_vector.reshape(1, -1).astype("float32")
        if self.index is not None:
            scores, idx = self.index.search(q, min(top_k, len(self.chunks)))
            results = []
            for score, i in zip(scores[0], idx[0]):
                if i < 0:
                    continue
                results.append((self.chunks[int(i)], float(score)))
            return results
        sims = (self.embeddings @ q.T).reshape(-1)
        ranked = np.argsort(-sims)[:top_k]
        return [(self.chunks[int(i)], float(sims[int(i)])) for i in ranked]


class StudyGenerator:
    """Simple generator layer.

    If OPENAI_API_KEY is present and the openai package is installed, it uses an LLM.
    Otherwise it falls back to deterministic evidence-based formatting so the prototype stays runnable.
    """

    def __init__(self, model_name: str = "gpt-4o-mini"):
        self.model_name = model_name
        # Public state for UI introspection (task 1):
        # last_mode is "llm" when the most recent _call_llm produced output, or
        # "fallback" when it could not (no key, init failure, exception, or empty output).
        self.last_mode: Optional[str] = None
        self.last_error: Optional[str] = None
        self._logs_dir = Path("logs")
        # NOTE: Phase 4 V2 — the OpenAI client and API key are no longer cached
        # at construction time. Each ``_call_llm`` re-reads ``OPENAI_API_KEY``
        # so that runtime updates via ``/api/settings`` take effect immediately
        # without restarting the server.

    @property
    def _openai_available(self) -> bool:
        """True iff an OPENAI_API_KEY is currently set in the environment.

        Re-read each access so the /api/status badge reflects the live state
        after a /api/settings POST without requiring a server restart.
        """
        return bool(os.getenv("OPENAI_API_KEY", "").strip())

    def _get_openai_client(self):
        """Returns ``(client, model)`` if a usable key is present, else ``(None, None)``.

        Re-reads the key every call. We deliberately do NOT call
        ``client.models.list()`` here — the brief suggests it as optional
        validation, but it adds a network round-trip to every generation,
        and the real chat.completions call below catches auth failures
        equivalently while also logging them.
        """
        key = os.getenv("OPENAI_API_KEY", "").strip()
        if not key:
            return None, None
        try:
            from openai import OpenAI  # type: ignore
            client = OpenAI(api_key=key)
            model = os.getenv("OPENAI_MODEL", self.model_name)
            return client, model
        except Exception as exc:
            self._log_error(f"client_init_failed: {type(exc).__name__}: {exc}")
            return None, None

    def _log_error(self, message: str) -> None:
        """Append a JSONL line describing an LLM failure. Silent on IO errors."""
        try:
            self._logs_dir.mkdir(parents=True, exist_ok=True)
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "model": os.getenv("OPENAI_MODEL", self.model_name),
                "error": message,
            }
            with (self._logs_dir / "llm_errors.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            # Logging must never crash generation.
            pass

    def _call_llm(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        """Single point of LLM interaction.

        Returns generated text on success, ``None`` on any failure (which
        signals the caller to use the deterministic fallback). All failures
        are recorded in ``logs/llm_errors.jsonl`` and on ``self.last_error``.
        """
        client, model = self._get_openai_client()
        if client is None:
            self.last_mode = "fallback"
            return None
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=1500,
            )
            text = response.choices[0].message.content if response.choices else None
            if text and text.strip():
                self.last_mode = "llm"
                self.last_error = None
                return text
            self.last_mode = "fallback"
            self.last_error = "LLM returned empty content"
            self._log_error(self.last_error)
            return None
        except Exception as exc:
            self.last_mode = "fallback"
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._log_error(self.last_error)
            return None

    # --- Prompt templates (Phase 6 V2) ---------------------------------------
    # Structured prompts replacing the terse one-line system / user pairs.
    # The fallback paths below are unchanged; the prompts only affect the
    # LLM-mode output, which is where the quality lift lands.

    SUMMARY_SYSTEM = (
        "You are a careful academic study assistant. You produce summaries "
        "that are faithful to the source material and never invent facts not "
        "present in the provided context. Your output is structured as "
        "several connected paragraphs, written in formal but readable "
        "academic English (UK spelling). You do not include section headers "
        "or markdown formatting."
    )
    SUMMARY_USER_TEMPLATE = (
        "Below are extracts retrieved from the user's uploaded academic "
        "materials. Produce a coherent summary of the material in 3-4 "
        "paragraphs of roughly 80-120 words each. Cover the main themes the "
        "materials address, name key concepts using the terms the materials "
        "themselves use, and identify the relationships between concepts "
        "where the materials make those relationships explicit. If the "
        "materials disagree on a point, surface the disagreement rather than "
        "choosing a side. Do not introduce material from outside the "
        "provided context.\n\n"
        "Retrieved extracts:\n{evidence}\n\n"
        "Begin the summary directly. Do not preface it with phrases like "
        "\"This summary covers\" or \"In summary\". Start with substance."
    )

    KEY_POINTS_SYSTEM = (
        "You are a careful academic study assistant. You extract durable, "
        "exam-relevant learning points from source material. Each point "
        "stands on its own as a single declarative sentence that a student "
        "could memorise and use."
    )
    KEY_POINTS_USER_TEMPLATE = (
        "Extract 6-10 key learning points from the retrieved extracts below. "
        "Each point should be:\n\n"
        "- A single sentence of 15-30 words\n"
        "- A standalone fact, principle, or relationship — not a topic label\n"
        "- Written in the academic register the source materials use\n"
        "- Faithful to what the materials actually say\n\n"
        "Return ONLY the points, one per line, with no numbering, bullets, "
        "or commentary.\n\n"
        "Retrieved extracts:\n{evidence}"
    )

    QUERY_SYSTEM = (
        "You are a careful academic study assistant. You answer questions "
        "strictly from the evidence provided. If the evidence does not "
        "support a confident answer, you say so explicitly rather than "
        "guessing."
    )
    QUERY_USER_TEMPLATE = (
        "Answer the user's question using ONLY the retrieved extracts below.\n\n"
        "User question: {question}\n\n"
        "Retrieved extracts:\n{evidence}\n\n"
        "Write your answer as 2-4 paragraphs of formal but readable academic "
        "English (UK spelling). Do not include section headers. Do not "
        "invent citation markers — citations will be attached "
        "programmatically. If the extracts do not adequately support a full "
        "answer, say plainly that the uploaded materials do not contain "
        "sufficient detail to answer the question fully, and indicate what "
        "they do say about it.\n\n"
        "Begin the answer directly. Start with substance, not preamble."
    )

    EXAM_QUESTIONS_SYSTEM = (
        "You are an exam-question writer for an academic course. You write "
        "questions that test understanding and synthesis, not trivia recall. "
        "Each question is answerable from the retrieved extracts and is "
        "pitched at undergraduate final-year level."
    )
    EXAM_QUESTIONS_USER_TEMPLATE = (
        "From the retrieved extracts below, generate {count} exam-style "
        "questions.\n\n"
        "Requirements:\n"
        "- Test understanding, application, or synthesis — not vocabulary\n"
        "- Vary in style: include at least one 'define and contrast', one "
        "'explain why', and one 'apply to scenario' if {count} >= 3\n"
        "- Each must be answerable from the provided extracts (no outside "
        "knowledge required)\n"
        "- Final-year undergraduate level\n\n"
        "Return ONLY the questions, one per line, with no numbering, "
        "bullets, or commentary.\n\n"
        "Retrieved extracts:\n{evidence}"
    )

    MODEL_ANSWER_SYSTEM = (
        "You are an exam-question writer producing model answers of the "
        "quality a strong final-year student should produce. Use only the "
        "evidence supplied. Use UK spelling."
    )
    MODEL_ANSWER_USER_TEMPLATE = (
        "Write a model answer to the exam question below, using ONLY the "
        "retrieved extracts.\n\n"
        "Question: {question}\n\n"
        "Retrieved extracts:\n{evidence}\n\n"
        "Answer requirements:\n"
        "- 120-200 words\n"
        "- Use the terminology the source materials use\n"
        "- Reference specific facts and figures from the extracts where "
        "relevant\n"
        "- Formal academic English (UK spelling)\n"
        "- No section headers; no preamble; begin with substance."
    )

    def summarise(self, chunks: List[ChunkRecord], max_points: int = 6) -> str:
        evidence = self._join_evidence(chunks)
        llm_text = self._call_llm(
            self.SUMMARY_SYSTEM,
            self.SUMMARY_USER_TEMPLATE.format(evidence=evidence),
        )
        if llm_text:
            return llm_text.strip()
        combined = self._trim_text(" ".join(chunk.text for chunk in chunks), 1200)
        return (
            "Study Summary\n\n"
            + textwrap.fill(combined, width=100)
        )

    def key_points(self, chunks: List[ChunkRecord], max_points: int = 7) -> List[str]:
        evidence = self._join_evidence(chunks)
        llm_text = self._call_llm(
            self.KEY_POINTS_SYSTEM,
            self.KEY_POINTS_USER_TEMPLATE.format(evidence=evidence),
        )
        if llm_text:
            lines = [re.sub(r"^[\-•\d\.\)\s]+", "", line).strip() for line in llm_text.splitlines()]
            return [line for line in lines if line][:max_points]
        sentences = self._simple_sentences(" ".join(chunk.text for chunk in chunks))
        return sentences[:max_points]

    def answer_question(self, query: str, chunks: List[ChunkRecord]) -> str:
        evidence = self._join_evidence(chunks)
        llm_text = self._call_llm(
            self.QUERY_SYSTEM,
            self.QUERY_USER_TEMPLATE.format(question=query, evidence=evidence),
        )
        if llm_text:
            return llm_text.strip()
        bullet_evidence = "\n".join(f"- {self._trim_text(chunk.text, 260)}" for chunk in chunks[:4])
        return (
            f"Grounded answer based on the retrieved material for: {query}\n\n"
            f"Relevant evidence suggests the following:\n{bullet_evidence}\n\n"
            "This response should be verified against the cited source locations shown below."
        )

    def generate_exam_questions(self, chunks: List[ChunkRecord], count: int = 5) -> List[str]:
        evidence = self._join_evidence(chunks)
        llm_text = self._call_llm(
            self.EXAM_QUESTIONS_SYSTEM,
            self.EXAM_QUESTIONS_USER_TEMPLATE.format(count=count, evidence=evidence),
        )
        if llm_text:
            questions = [re.sub(r"^[\-•\d\.\)\s]+", "", line).strip() for line in llm_text.splitlines()]
            return [q for q in questions if q][:count]
        sentences = self._simple_sentences(" ".join(chunk.text for chunk in chunks))
        questions = []
        for i, sentence in enumerate(sentences[:count], start=1):
            questions.append(f"Explain the significance of the following idea: {sentence}")
        return questions

    def generate_model_answer(self, question: str, chunks: List[ChunkRecord]) -> str:
        evidence = self._join_evidence(chunks)
        llm_text = self._call_llm(
            self.MODEL_ANSWER_SYSTEM,
            self.MODEL_ANSWER_USER_TEMPLATE.format(question=question, evidence=evidence),
        )
        if llm_text:
            return llm_text.strip()
        return self._fallback_model_answer(question, chunks)

    # --- Fallback model-answer helpers (task 3) -------------------------------
    # The fallback for generate_model_answer must NOT delegate to
    # answer_question — otherwise the Exam-pack tab and the Q&A tab would
    # produce identical text in fallback mode and examiners could conflate them.
    # Instead we emit a structured four-section template.

    _CODE_HINTS = (
        "def ", "class ", "return ", "import ", "for ", "while ",
        "->", "==", "!=", ">=", "<=", "(", ")", "{", "}", ";", "::",
    )

    def _looks_numeric_or_code(self, text: str) -> bool:
        if re.search(r"\d[\d,\.]*\s*%?", text) and len(re.findall(r"\d", text)) >= 3:
            return True
        lowered = text.lower()
        hits = sum(1 for token in self._CODE_HINTS if token in lowered)
        return hits >= 2

    def _fallback_model_answer(self, question: str, chunks: List[ChunkRecord]) -> str:
        if not chunks:
            return (
                f"**Model answer for:** {question}\n\n"
                "**Definition.** No matching evidence was retrieved for this question.\n"
                "**Explanation.** Broaden the source filter or rephrase the question.\n"
                "**Worked example.** Not available.\n"
                "**Caveat / source.** No citations to report."
            )

        definition = self._trim_text(chunks[0].text, 200)

        explanation_parts = [self._trim_text(c.text, 220) for c in chunks[1:3]]
        if explanation_parts:
            explanation = " ".join(explanation_parts)
        elif len(chunks) == 1:
            explanation = (
                "Only one evidence chunk was available, so the explanation "
                "mirrors the definition above."
            )
        else:
            explanation = "Insufficient supporting material to elaborate."

        example_chunk = next(
            (c for c in chunks if self._looks_numeric_or_code(c.text)),
            None,
        )
        if example_chunk is not None:
            example = self._trim_text(example_chunk.text, 260)
        else:
            example = (
                "No worked numerical or code example was found in the "
                "retrieved evidence."
            )

        citations = [f"- {c.citation()}" for c in chunks]
        caveat = (
            "Answer assembled deterministically from retrieved evidence; "
            "verify against the cited locations below.\n" + "\n".join(citations)
        )

        return (
            f"**Model answer for:** {question}\n\n"
            f"**Definition.** {definition}\n\n"
            f"**Explanation.** {explanation}\n\n"
            f"**Worked example.** {example}\n\n"
            f"**Caveat / source.** {caveat}"
        )

    def _join_evidence(self, chunks: List[ChunkRecord]) -> str:
        parts = []
        for chunk in chunks:
            parts.append(f"[{chunk.citation()}]\n{chunk.text}")
        return "\n\n".join(parts)

    def _trim_text(self, text: str, limit: int) -> str:
        text = re.sub(r"\s+", " ", text).strip()
        return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."

    def _simple_sentences(self, text: str) -> List[str]:
        parts = re.split(r"(?<=[\.!?])\s+", re.sub(r"\s+", " ", text).strip())
        cleaned = [self._trim_text(p, 180) for p in parts if len(p.split()) >= 6]
        seen = set()
        unique = []
        for p in cleaned:
            key = p.lower()
            if key not in seen:
                seen.add(key)
                unique.append(p)
        return unique


class RAGStudyAssistant:
    def __init__(self, chunk_size: int = 220, overlap: int = 40, embedding_model: str = "all-MiniLM-L6-v2"):
        self.extractor = MultiSourceExtractor()
        self.chunker = Chunker(chunk_size=chunk_size, overlap=overlap)
        self.embedder = Embedder(model_name=embedding_model)
        self.vector_store = VectorStore()
        self.generator = StudyGenerator()
        self.source_records: List[SourceRecord] = []
        self.chunk_records: List[ChunkRecord] = []

    def ingest_uploaded_files(self, uploaded_files: Iterable[Any]) -> Dict[str, Any]:
        self.source_records = []
        self.chunk_records = []
        errors = []
        for uploaded in uploaded_files:
            try:
                name = getattr(uploaded, "name", "uploaded_file")
                content = uploaded.read() if hasattr(uploaded, "read") else uploaded.getvalue()
                records = self.extractor.extract_from_bytes(name, content)
                self.source_records.extend(records)
            except Exception as exc:
                errors.append(f"{getattr(uploaded, 'name', 'file')}: {exc}")
        if self.source_records:
            self.chunk_records = self.chunker.chunk_records(self.source_records)
            embeddings = self.embedder.encode([c.text for c in self.chunk_records])
            self.vector_store.build(self.chunk_records, embeddings)
        return {
            "source_units": len(self.source_records),
            "chunks": len(self.chunk_records),
            "errors": errors,
            "by_type": self._counts_by_type(),
        }

    def _counts_by_type(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for rec in self.source_records:
            counts[rec.source_type] = counts.get(rec.source_type, 0) + 1
        return counts

    # Sentinel values for "no filter applied" on the two selector axes.
    ALL_FILES = "All files"
    ALL_TYPES = "All types"

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        source_file: Optional[str] = None,
        source_type: Optional[str] = None,
    ) -> List[ChunkRecord]:
        """Retrieve top-k chunks for ``query``, optionally restricted by
        filename AND/OR file type (task 8).

        Either filter may be ``None`` or set to its respective sentinel
        (``"All files"`` / ``"All types"``) to mean "do not restrict".
        Both filters are applied as an intersection.
        """
        if not self.chunk_records:
            return []
        query_vec = self.embedder.encode([query])[0]
        results = self.vector_store.search(query_vec, top_k=max(top_k * 3, top_k))
        chunks = [chunk for chunk, _score in results]

        if source_file and source_file != self.ALL_FILES:
            chunks = [c for c in chunks if c.source_name == source_file]
        if source_type and source_type != self.ALL_TYPES:
            wanted = source_type.lower()
            chunks = [c for c in chunks if c.source_type == wanted]
        return chunks[:top_k]

    # Empty chunks list IS the empty-state sentinel (task 9). All four
    # wrappers short-circuit on it so the generator never runs on empty
    # input — the UI then renders the empty-state banner instead.

    def get_summary(
        self,
        query_or_topic: str,
        top_k: int = 6,
        source_file: Optional[str] = None,
        source_type: Optional[str] = None,
    ) -> Tuple[str, List[ChunkRecord]]:
        chunks = self.retrieve(
            query_or_topic, top_k=top_k,
            source_file=source_file, source_type=source_type,
        )
        if not chunks:
            return "", chunks
        return self.generator.summarise(chunks), chunks

    def get_key_points(
        self,
        query_or_topic: str,
        top_k: int = 6,
        source_file: Optional[str] = None,
        source_type: Optional[str] = None,
    ) -> Tuple[List[str], List[ChunkRecord]]:
        chunks = self.retrieve(
            query_or_topic, top_k=top_k,
            source_file=source_file, source_type=source_type,
        )
        if not chunks:
            return [], chunks
        return self.generator.key_points(chunks), chunks

    def answer(
        self,
        question: str,
        top_k: int = 5,
        source_file: Optional[str] = None,
        source_type: Optional[str] = None,
    ) -> Tuple[str, List[ChunkRecord]]:
        chunks = self.retrieve(
            question, top_k=top_k,
            source_file=source_file, source_type=source_type,
        )
        if not chunks:
            return "", chunks
        return self.generator.answer_question(question, chunks), chunks

    def exam_pack(
        self,
        topic: str,
        top_k: int = 6,
        source_file: Optional[str] = None,
        source_type: Optional[str] = None,
        count: int = 5,
    ) -> Tuple[List[str], List[str], List[ChunkRecord]]:
        chunks = self.retrieve(
            topic, top_k=top_k,
            source_file=source_file, source_type=source_type,
        )
        if not chunks:
            return [], [], chunks
        questions = self.generator.generate_exam_questions(chunks, count=count)
        answers = [self.generator.generate_model_answer(q, chunks) for q in questions]
        return questions, answers, chunks

    def available_sources(self) -> List[str]:
        names = sorted({c.source_name for c in self.chunk_records})
        return names

    # -- V2 FastAPI surface ----------------------------------------------------
    # Phase 1 of the V2 migration only needs the attributes used by /api/status.
    # Phase 2 adds index_summary / build_index / clear_index. Phase 3 adds the
    # generate_* / query methods. They live on the StudyAssistant adapter below
    # so the underlying RAGStudyAssistant stays untouched in shape.

    def index_summary(self) -> Optional[Dict[str, Any]]:
        """Return a snapshot of the current index, or None if no chunks indexed."""
        if not self.chunk_records:
            return None
        return {
            "file_count": len(self.available_sources()),
            "unit_count": len(self.source_records),
            "chunk_count": len(self.chunk_records),
            "by_type": self._counts_by_type(),
        }

    def build_index(self, file_paths: List[str]) -> Dict[str, Any]:
        """Index a list of disk paths. Thin wrapper around the existing
        ``ingest_uploaded_files`` — pure additive, does not rewrite pipeline.

        Returns the shape the FastAPI /api/index endpoint expects:
            {"chunk_count", "unit_count",
             "file_chunks": {name: int}, "file_units": {name: int}}
        """
        class _PathFile:
            def __init__(self, name: str, data: bytes) -> None:
                self.name = name
                self._data = data
            def read(self) -> bytes:
                return self._data
            def getvalue(self) -> bytes:
                return self._data

        files: List[_PathFile] = []
        for p in file_paths:
            path = Path(p)
            files.append(_PathFile(path.name, path.read_bytes()))
        self.ingest_uploaded_files(files)
        file_units: Dict[str, int] = {}
        file_chunks: Dict[str, int] = {}
        for rec in self.source_records:
            file_units[rec.source_name] = file_units.get(rec.source_name, 0) + 1
        for chunk in self.chunk_records:
            file_chunks[chunk.source_name] = file_chunks.get(chunk.source_name, 0) + 1
        return {
            "chunk_count": len(self.chunk_records),
            "unit_count": len(self.source_records),
            "file_chunks": file_chunks,
            "file_units": file_units,
        }

    def clear_index(self) -> None:
        """Drop all source records, chunks, and the vector store."""
        self.source_records = []
        self.chunk_records = []
        self.vector_store = VectorStore()


# === V2 FastAPI adapter ======================================================
# The brief V2 main.py uses the class name `StudyAssistant` with keyword
# `chunk_overlap` (not `overlap`) and an explicit `top_k`. This adapter maps
# the V2 surface onto the existing RAGStudyAssistant without rewriting it.

class StudyAssistant(RAGStudyAssistant):
    """V2-shape adapter over RAGStudyAssistant.

    The brief's main.py constructs this with chunk_size / chunk_overlap /
    top_k / embedding_model. The Hugging Face-style prefix
    (``sentence-transformers/``) is accepted but stripped before being passed
    to the underlying Embedder, which expects the bare model name.
    """

    def __init__(
        self,
        chunk_size: int = 220,
        chunk_overlap: int = 40,
        top_k: int = 5,
        embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2",
    ) -> None:
        bare_model = embedding_model.split("/")[-1] if "/" in embedding_model else embedding_model
        super().__init__(
            chunk_size=chunk_size,
            overlap=chunk_overlap,
            embedding_model=bare_model,
        )
        # RAGStudyAssistant doesn't keep these as attributes; the V2 API
        # ``/api/status`` needs them, so we mirror them here.
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.top_k = top_k
        # Keep the human-facing model identifier (with prefix) for display.
        self.embedding_model = embedding_model

    def rebuild_pipeline(self) -> None:
        """Re-create the chunker and embedder from the currently held
        ``chunk_size`` / ``chunk_overlap`` / ``embedding_model`` attributes.
        Called from ``/api/settings`` after the user changes any of them."""
        self.chunker = Chunker(chunk_size=self.chunk_size, overlap=self.chunk_overlap)
        bare_model = (
            self.embedding_model.split("/")[-1]
            if "/" in self.embedding_model else self.embedding_model
        )
        self.embedder = Embedder(model_name=bare_model)

    # --- Helpers used by the V2 generation endpoints --------------------------

    @staticmethod
    def _format_loc(chunk: ChunkRecord) -> str:
        """Compact location string that matches the UI's sample data
        (``p. 12``, ``slide 7``, ``§ Hybrid schemes``)."""
        if chunk.source_type == "pdf":
            return f"p. {chunk.location}"
        if chunk.source_type == "pptx":
            return f"slide {chunk.location}"
        if chunk.source_type == "docx":
            return f"§ {chunk.section or chunk.location}"
        if chunk.source_type in {"csv", "xlsx", "xls"}:
            return chunk.location
        if chunk.source_type in {"txt", "md"}:
            return chunk.section or chunk.location
        return chunk.location

    def _retrieve_with_scores(
        self,
        query: str,
        top_k: Optional[int] = None,
        source_file_filter: Optional[str] = None,
        source_type_filter: Optional[str] = None,
    ) -> List[Tuple[ChunkRecord, float]]:
        """Same retrieval pipeline as ``retrieve`` but keeps the scores so the
        UI can show ranking, and accepts the V2 keyword names."""
        if not self.chunk_records:
            return []
        k = top_k or self.top_k
        query_vec = self.embedder.encode([query])[0]
        results = self.vector_store.search(query_vec, top_k=max(k * 3, k))
        if source_file_filter and source_file_filter != self.ALL_FILES:
            results = [(c, s) for c, s in results if c.source_name == source_file_filter]
        if source_type_filter and source_type_filter != self.ALL_TYPES:
            wanted = source_type_filter.lower()
            results = [(c, s) for c, s in results if c.source_type == wanted]
        return results[:k]

    def _to_citation_list(self, pairs: List[Tuple[ChunkRecord, float]]) -> List[Dict[str, Any]]:
        seen = set()
        out: List[Dict[str, Any]] = []
        for chunk, score in pairs:
            key = (chunk.source_name, chunk.location)
            if key in seen:
                continue
            seen.add(key)
            out.append({
                "file": chunk.source_name,
                "type": chunk.source_type,
                "loc": self._format_loc(chunk),
                "score": round(float(score), 3),
            })
        return out

    def _evidence_list(self, pairs: List[Tuple[ChunkRecord, float]],
                       max_excerpt_chars: int = 320) -> List[Dict[str, str]]:
        out = []
        for chunk, _ in pairs:
            text = chunk.text
            if len(text) > max_excerpt_chars:
                text = text[: max_excerpt_chars - 3].rstrip() + "..."
            out.append({
                "cite": f"{chunk.source_name}, {self._format_loc(chunk)}",
                "text": text,
            })
        return out

    def _current_mode(self) -> str:
        """The mode the most recent LLM attempt ended in."""
        return self.generator.last_mode or (
            "llm" if self.generator._openai_available else "fallback"
        )

    # --- V2 generation methods ------------------------------------------------
    # Each calls into the existing StudyGenerator (which already implements LLM
    # + deterministic fallback) and then shapes the result to match the React
    # UI's sample-data contract in static/index.html.

    _CORPUS_OVERVIEW_QUERY = "main concepts arguments and themes covered in the materials"

    def generate_summary(self) -> Dict[str, Any]:
        pairs = self._retrieve_with_scores(
            self._CORPUS_OVERVIEW_QUERY,
            top_k=max(self.top_k * 2, 8),
        )
        chunks = [c for c, _ in pairs]
        if not chunks:
            return {"mode": "fallback", "intro": "", "paragraphs": [], "citations": []}
        text = self.generator.summarise(chunks)
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        intro = paragraphs[0] if paragraphs else ""
        body = paragraphs[1:] if len(paragraphs) > 1 else []
        return {
            "mode": self._current_mode(),
            "intro": intro,
            "paragraphs": body if body else paragraphs,
            "citations": self._to_citation_list(pairs),
        }

    def generate_key_points(self) -> Dict[str, Any]:
        pairs = self._retrieve_with_scores(
            self._CORPUS_OVERVIEW_QUERY,
            top_k=max(self.top_k * 2, 8),
        )
        chunks = [c for c, _ in pairs]
        if not chunks:
            return {"mode": "fallback", "points": [], "citations": []}
        points = self.generator.key_points(chunks, max_points=8)
        return {
            "mode": self._current_mode(),
            "points": points,
            "citations": self._to_citation_list(pairs),
        }

    def query(
        self,
        question: str,
        top_k: Optional[int] = None,
        source_file_filter: Optional[str] = None,
        source_type_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        pairs = self._retrieve_with_scores(
            question,
            top_k=top_k,
            source_file_filter=source_file_filter,
            source_type_filter=source_type_filter,
        )
        chunks = [c for c, _ in pairs]
        if not chunks:
            return {
                "mode": "fallback",
                "question": question,
                "paragraphs": [
                    "No matching evidence was retrieved for this question. "
                    "Try broadening the filters, rephrasing the question, "
                    "or indexing additional materials."
                ],
                "citations": [],
                "evidence": [],
            }
        text = self.generator.answer_question(question, chunks)
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        return {
            "mode": self._current_mode(),
            "question": question,
            "paragraphs": paragraphs,
            "citations": self._to_citation_list(pairs),
            "evidence": self._evidence_list(pairs),
        }

    def generate_exam_pack(self, n_questions: int = 5) -> Dict[str, Any]:
        pairs = self._retrieve_with_scores(
            self._CORPUS_OVERVIEW_QUERY,
            top_k=max(self.top_k * 2, 8),
        )
        chunks = [c for c, _ in pairs]
        if not chunks:
            return {"mode": "fallback", "questions": []}
        questions = self.generator.generate_exam_questions(chunks, count=n_questions)
        # Each model answer needs its own citation slice — for now we attach
        # the same retrieved-evidence citations to every question, which is
        # what the deterministic path supports. Phase 6 may improve this.
        shared_citations = self._to_citation_list(pairs)
        out_questions = []
        for q in questions:
            a = self.generator.generate_model_answer(q, chunks)
            out_questions.append({
                "q": q,
                "a": a,
                "citations": shared_citations,
                "cites": len(shared_citations),
            })
        return {"mode": self._current_mode(), "questions": out_questions}
