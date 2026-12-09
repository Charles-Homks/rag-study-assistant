"""Ingestion: store the file, extract sections, chunk, embed, index."""

from __future__ import annotations

import time
from pathlib import Path

from app.core.container import Container
from app.core.errors import AppError
from app.ingest.chunker import chunk_sections
from app.ingest.extract import extract, file_type_for
from app.store.db import new_id
from app.store.models import Chunk, Document


def safe_name(name: str) -> str:
    base = Path(name).name.strip() or "upload"
    return "".join(ch if ch.isalnum() or ch in "._- ()" else "_" for ch in base)[:150]


def ingest_file(
    c: Container, ws_id: str, file_name: str, content: bytes, *, ocr: bool = False
) -> Document:
    s = c.settings
    if len(content) > s.max_upload_mb * 1024 * 1024:
        raise AppError(f"'{file_name}' is larger than {s.max_upload_mb} MB.")
    file_name = safe_name(file_name)
    file_type = file_type_for(file_name)

    # Re-uploading a file with the same name replaces the old version.
    existing = c.db.find_document_by_name(ws_id, file_name)
    if existing:
        delete_document(c, existing.id)

    sections = extract(file_name, content, ocr=ocr)
    raw = chunk_sections(sections, s.chunk_words, s.chunk_overlap_words)
    if not raw:
        raise AppError(f"'{file_name}' did not contain enough text to index.")

    doc_id = new_id()
    target = s.uploads_dir / ws_id / f"{doc_id}_{file_name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)

    doc = Document(
        id=doc_id,
        workspace_id=ws_id,
        file_name=file_name,
        file_type=file_type,
        stored_path=str(target),
        size_bytes=len(content),
        n_units=len(sections),
        n_chunks=len(raw),
        created_at=time.time(),
    )
    chunks = [
        Chunk(
            id=new_id(),
            workspace_id=ws_id,
            document_id=doc_id,
            ordinal=i,
            text=r.text,
            page=r.page,
            locator=r.locator,
            heading=r.heading,
        )
        for i, r in enumerate(raw)
    ]
    # Embed the heading with the text so a chunk keeps its topic context.
    vectors = c.embedder.embed_documents(
        [f"{ch.heading}\n{ch.text}" if ch.heading else ch.text for ch in chunks]
    )
    rowids = c.db.add_document(doc, chunks)
    try:
        c.vectors.add(ws_id, rowids, vectors)
    except Exception:
        c.db.delete_document(doc_id)
        target.unlink(missing_ok=True)
        raise
    return doc


def delete_document(c: Container, doc_id: str) -> None:
    doc = c.db.get_document(doc_id)
    if doc is None:
        return
    rowids = c.db.delete_document(doc_id)
    c.vectors.remove(doc.workspace_id, rowids)
    Path(doc.stored_path).unlink(missing_ok=True)


def reindex_workspace(c: Container, ws_id: str) -> int:
    """Rebuild a workspace's vectors (for example after changing the embedding model)."""
    c.vectors.drop(ws_id)
    total = 0
    for doc in c.db.list_documents(ws_id):
        chunks = c.db.document_chunks(doc.id)
        vecs = c.embedder.embed_documents(
            [f"{ch.heading}\n{ch.text}" if ch.heading else ch.text for ch in chunks]
        )
        c.vectors.add(ws_id, [int(ch.rowid or 0) for ch in chunks], vecs)
        total += len(chunks)
    return total
