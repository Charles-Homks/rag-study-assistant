# ADR 0004: Embedded storage (SQLite and FAISS on disk)

**Status:** accepted · **Date:** December 2026

## Context
Version 1 kept everything in memory, so every restart meant re-uploading and re-indexing.

## Decision
Use SQLite for workspaces, documents, chunks, chats and cached generations, with an FTS5 table for keyword search. Store one FAISS index per workspace on disk, using each chunk's SQLite rowid as its vector id.

## Consequences
- No database server to install; the whole state is one folder that can be backed up or deleted.
- Shared ids keep the vector index and the database consistent on delete.
- This suits one user per installation. A multi-user hosted version would move to Postgres with pgvector (see the roadmap).
