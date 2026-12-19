"""Study outputs: cited Q&A, whole-document summaries, key points and exam packs.

Summaries, key points and exam questions use map-reduce over *every* chunk of the
selected documents, not a handful of retrieved chunks. The map step (revision notes per
batch of chunks) is cached in SQLite, so each document is read once per model and every
later summary, key-point list or exam pack reuses the notes.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from app.core.container import Container
from app.core.errors import AppError, NotFound
from app.generation import prompts as P
from app.generation.citations import (
    SidResolver,
    citation_dict,
    format_numbered_evidence,
    format_sid_evidence,
    used_numbers,
)
from app.llm.providers import Message, parse_json
from app.retrieval.hybrid import Hit
from app.store.models import Chunk

MAP_BATCH_WORDS = 3000
HISTORY_TURNS = 6


@dataclass
class Scope:
    ws_id: str
    document_ids: list[str] | None = None


# --------------------------------------------------------------------- Q&A
def rewrite_query(c: Container, question: str, history: list[dict[str, Any]]) -> str:
    """Turn a follow-up ("and how does it differ from AES?") into a standalone query."""
    if not history:
        return question
    convo = "\n".join(f"{m['role']}: {m['content'][:500]}" for m in history[-HISTORY_TURNS:])
    try:
        out = (
            c.llm.complete(
                [
                    {"role": "system", "content": P.REWRITE_SYSTEM},
                    {"role": "user", "content": f"Conversation:\n{convo}\n\nLatest: {question}"},
                ],
                max_tokens=80,
            )
            .strip()
            .strip('"')
        )
        return out or question
    except AppError:
        return question


def answer_stream(
    c: Container,
    scope: Scope,
    question: str,
    history: list[dict[str, Any]] | None = None,
    k: int | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield events: {'type': 'retrieval'|'token'|'done'|'error', ...}."""
    history = history or []
    query = rewrite_query(c, question, history)
    hits = c.retriever.search(
        scope.ws_id, query, k or c.settings.context_chunks, scope.document_ids
    )
    sources = [citation_dict(i, h.chunk, h.score) for i, h in enumerate(hits, start=1)]
    yield {"type": "retrieval", "query": query, "sources": sources}
    if not hits:
        yield {
            "type": "done",
            "answer": "I couldn't find anything relevant in this "
            "workspace's materials. Try rephrasing, widening the filter, or uploading "
            "the right notes.",
            "citations": [],
            "sources": [],
        }
        return

    messages: list[Message] = [{"role": "system", "content": P.ANSWER_SYSTEM}]
    for m in history[-HISTORY_TURNS:]:
        messages.append({"role": m["role"], "content": m["content"]})
    messages.append(
        {
            "role": "user",
            "content": P.ANSWER_USER.format(
                evidence=format_numbered_evidence([h.chunk for h in hits]), question=question
            ),
        }
    )

    parts: list[str] = []
    try:
        for tok in c.llm.stream(messages, max_tokens=1200):
            parts.append(tok)
            yield {"type": "token", "text": tok}
    except AppError as exc:
        yield {"type": "error", "message": exc.message, "sources": sources}
        return
    answer, used = used_numbers("".join(parts), len(hits))
    citations = [s for s in sources if s["n"] in used]
    yield {"type": "done", "answer": answer, "citations": citations, "sources": sources}


def search_only(c: Container, scope: Scope, query: str, k: int = 8) -> list[dict[str, Any]]:
    hits: list[Hit] = c.retriever.search(scope.ws_id, query, k, scope.document_ids)
    return [citation_dict(i, h.chunk, h.score) for i, h in enumerate(hits, start=1)]


# ---------------------------------------------------------------- map step
def _batches(chunks: list[Chunk], max_words: int = MAP_BATCH_WORDS) -> list[list[Chunk]]:
    out: list[list[Chunk]] = []
    cur: list[Chunk] = []
    words = 0
    for ch in chunks:
        n = len(ch.text.split())
        if cur and words + n > max_words:
            out.append(cur)
            cur, words = [], 0
        cur.append(ch)
        words += n
    if cur:
        out.append(cur)
    return out


def _cache_key(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()


def document_notes(c: Container, doc_id: str) -> tuple[list[str], dict[int, Chunk]]:
    """Revision notes for a whole document, one entry per batch, cached per model."""
    doc = c.db.get_document(doc_id)
    if doc is None:
        raise NotFound("Document not found.")
    chunks = c.db.document_chunks(doc_id)
    by_rowid = {int(ch.rowid or 0): ch for ch in chunks}
    notes: list[str] = []
    for i, batch in enumerate(_batches(chunks)):
        key = _cache_key(
            "notes", doc_id, str(i), c.llm.name, c.llm.model, ",".join(ch.id for ch in batch)
        )
        cached = c.db.get_generation(key)
        if cached is None:
            cached = c.llm.complete(
                [
                    {"role": "system", "content": P.MAP_SYSTEM},
                    {
                        "role": "user",
                        "content": f"Source: {doc.file_name}\n\n" + format_sid_evidence(batch),
                    },
                ],
                max_tokens=900,
            )
            c.db.put_generation(key, doc.workspace_id, "notes", cached)
        notes.append(f"From {doc.file_name}:\n{cached}")
    return notes, by_rowid


def scope_notes(c: Container, scope: Scope) -> tuple[list[str], dict[int, Chunk]]:
    docs = c.db.list_documents(scope.ws_id)
    if scope.document_ids:
        docs = [d for d in docs if d.id in scope.document_ids]
    if not docs:
        raise AppError("Upload at least one document first.")
    notes: list[str] = []
    chunks: dict[int, Chunk] = {}
    for d in docs:
        n, ch = document_notes(c, d.id)
        notes.extend(n)
        chunks.update(ch)
    return notes, chunks


def _condense(c: Container, notes: list[str], max_words: int = 6000) -> str:
    """If the notes are too long for one reduce call, condense them in groups first."""
    text = "\n\n".join(notes)
    while len(text.split()) > max_words and len(notes) > 1:
        groups: list[list[str]] = [[]]
        words = 0
        for n in notes:
            w = len(n.split())
            if groups[-1] and words + w > max_words:
                groups.append([])
                words = 0
            groups[-1].append(n)
            words += w
        notes = [
            c.llm.complete(
                [
                    {
                        "role": "system",
                        "content": P.MAP_SYSTEM.replace(
                            "part of a student's course material", "a set of revision notes"
                        ),
                    },
                    {"role": "user", "content": "\n\n".join(g)},
                ],
                max_tokens=1200,
            )
            for g in groups
        ]
        text = "\n\n".join(notes)
    return text


def _cached(c: Container, scope: Scope, kind: str, extra: str = "") -> tuple[str, Any | None]:
    docs = sorted(
        d.id
        for d in c.db.list_documents(scope.ws_id)
        if not scope.document_ids or d.id in scope.document_ids
    )
    key = _cache_key(kind, scope.ws_id, ",".join(docs), c.llm.name, c.llm.model, extra)
    return key, c.db.get_generation(key)


# --------------------------------------------------------------- summaries
def summary(c: Container, scope: Scope, refresh: bool = False) -> dict[str, Any]:
    key, cached = _cached(c, scope, "summary")
    if cached and not refresh:
        return dict(cached)
    notes, chunks = scope_notes(c, scope)
    n_sections = max(3, min(8, len(notes) + 2))
    raw = c.llm.complete(
        [
            {"role": "system", "content": P.SUMMARY_REDUCE_SYSTEM.format(n_sections=n_sections)},
            {"role": "user", "content": _condense(c, notes)},
        ],
        max_tokens=2000,
        json_mode=True,
    )
    data = parse_json(raw)
    r = SidResolver(chunks)
    result = {
        "overview": r.resolve(str(data.get("overview", ""))),
        "sections": [
            {"heading": str(s.get("heading", "")), "text": r.resolve(str(s.get("text", "")))}
            for s in data.get("sections", [])
            if isinstance(s, dict)
        ],
        "model": f"{c.llm.name}/{c.llm.model}",
    }
    result["citations"] = r.citations()
    c.db.put_generation(key, scope.ws_id, "summary", result)
    return result


def key_points(c: Container, scope: Scope, n: int = 10, refresh: bool = False) -> dict[str, Any]:
    key, cached = _cached(c, scope, "key_points", str(n))
    if cached and not refresh:
        return dict(cached)
    notes, chunks = scope_notes(c, scope)
    raw = c.llm.complete(
        [
            {"role": "system", "content": P.KEYPOINTS_REDUCE_SYSTEM.format(n=n)},
            {"role": "user", "content": _condense(c, notes)},
        ],
        max_tokens=1800,
        json_mode=True,
    )
    data = parse_json(raw)
    r = SidResolver(chunks)
    points = [
        {"point": r.resolve(str(p.get("point", ""))), "category": p.get("category", "concept")}
        for p in data.get("points", [])
        if isinstance(p, dict) and p.get("point")
    ]
    result = {"points": points, "citations": r.citations(), "model": f"{c.llm.name}/{c.llm.model}"}
    c.db.put_generation(key, scope.ws_id, "key_points", result)
    return result


# --------------------------------------------------------------- exam pack
def exam_pack(c: Container, scope: Scope, n: int = 5, refresh: bool = False) -> dict[str, Any]:
    key, cached = _cached(c, scope, "exam_pack", str(n))
    if cached and not refresh:
        return dict(cached)
    notes, _ = scope_notes(c, scope)
    raw = c.llm.complete(
        [
            {"role": "system", "content": P.EXAM_QUESTIONS_SYSTEM.format(n=n)},
            {"role": "user", "content": _condense(c, notes)},
        ],
        max_tokens=1200,
        json_mode=True,
    )
    questions = [q for q in parse_json(raw).get("questions", []) if isinstance(q, dict)][:n]

    out = []
    for q in questions:
        text = str(q.get("question", "")).strip()
        if not text:
            continue
        # Each model answer gets its own retrieval, so its citations are specific to it.
        hits = c.retriever.search(scope.ws_id, text, c.settings.context_chunks, scope.document_ids)
        chunks = [h.chunk for h in hits]
        ans = parse_json(
            c.llm.complete(
                [
                    {"role": "system", "content": P.MODEL_ANSWER_SYSTEM},
                    {
                        "role": "user",
                        "content": P.ANSWER_USER.format(
                            evidence=format_numbered_evidence(chunks), question=text
                        ),
                    },
                ],
                max_tokens=900,
                json_mode=True,
            )
        )
        answer, used = used_numbers(str(ans.get("answer", "")), len(chunks))
        out.append(
            {
                "question": text,
                "difficulty": q.get("difficulty", "medium"),
                "type": q.get("type", "explain"),
                "marks": q.get("marks", 5),
                "answer": answer,
                "marking_points": [str(m) for m in ans.get("marking_points", [])][:6],
                "citations": [
                    citation_dict(i, ch) for i, ch in enumerate(chunks, start=1) if i in used
                ],
            }
        )
    result = {"questions": out, "model": f"{c.llm.name}/{c.llm.model}"}
    c.db.put_generation(key, scope.ws_id, "exam_pack", result)
    return result
