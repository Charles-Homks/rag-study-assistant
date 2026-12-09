"""SQLite persistence: workspaces, documents, chunks (with an FTS5 keyword index),
chat history and cached generations.

Plain ``sqlite3`` keeps the dependency list short and the SQL easy to read in a viva.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.store.models import Chunk, Document, Workspace

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS workspaces (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id           TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    file_name    TEXT NOT NULL,
    file_type    TEXT NOT NULL,
    stored_path  TEXT NOT NULL,
    size_bytes   INTEGER NOT NULL,
    n_units      INTEGER NOT NULL DEFAULT 0,  -- pages, slides, sheets or sections
    n_chunks     INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'ready',
    created_at   REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    rowid        INTEGER PRIMARY KEY AUTOINCREMENT,  -- doubles as the FAISS id
    id           TEXT NOT NULL UNIQUE,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    document_id  TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    ordinal      INTEGER NOT NULL,
    text         TEXT NOT NULL,
    page         INTEGER,
    locator      TEXT NOT NULL,
    heading      TEXT
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id, ordinal);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text, heading, content='chunks', content_rowid='rowid', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text, heading) VALUES (new.rowid, new.text, new.heading);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text, heading)
    VALUES ('delete', old.rowid, old.text, old.heading);
END;

CREATE TABLE IF NOT EXISTS chats (
    id           TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    created_at   REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id         TEXT PRIMARY KEY,
    chat_id    TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role       TEXT NOT NULL,
    content    TEXT NOT NULL,
    citations  TEXT NOT NULL DEFAULT '[]',
    created_at REAL NOT NULL
);

-- Cached generations: per-section summaries for map-reduce, plus final outputs.
CREATE TABLE IF NOT EXISTS generations (
    key          TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    kind         TEXT NOT NULL,
    payload      TEXT NOT NULL,
    created_at   REAL NOT NULL
);
"""


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params))

    # -- workspaces ---------------------------------------------------------
    def create_workspace(self, name: str, description: str = "") -> Workspace:
        ws = Workspace(id=new_id(), name=name, description=description, created_at=time.time())
        with self.tx() as c:
            c.execute(
                "INSERT INTO workspaces VALUES (?,?,?,?)",
                (ws.id, ws.name, ws.description, ws.created_at),
            )
        return ws

    def list_workspaces(self) -> list[Workspace]:
        rows = self.query(
            """SELECT w.*, COUNT(d.id) AS n_documents, COALESCE(SUM(d.n_chunks),0) AS n_chunks
               FROM workspaces w LEFT JOIN documents d ON d.workspace_id = w.id
               GROUP BY w.id ORDER BY w.created_at DESC"""
        )
        return [Workspace(**dict(r)) for r in rows]

    def get_workspace(self, ws_id: str) -> Workspace | None:
        rows = self.query(
            """SELECT w.*, COUNT(d.id) AS n_documents, COALESCE(SUM(d.n_chunks),0) AS n_chunks
               FROM workspaces w LEFT JOIN documents d ON d.workspace_id = w.id
               WHERE w.id = ? GROUP BY w.id""",
            (ws_id,),
        )
        return Workspace(**dict(rows[0])) if rows else None

    def delete_workspace(self, ws_id: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM workspaces WHERE id = ?", (ws_id,))

    # -- documents ----------------------------------------------------------
    def add_document(self, doc: Document, chunks: list[Chunk]) -> list[int]:
        """Insert a document and its chunks; return the chunk rowids (FAISS ids)."""
        rowids: list[int] = []
        with self.tx() as c:
            c.execute(
                "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    doc.id,
                    doc.workspace_id,
                    doc.file_name,
                    doc.file_type,
                    doc.stored_path,
                    doc.size_bytes,
                    doc.n_units,
                    doc.n_chunks,
                    doc.status,
                    doc.created_at,
                ),
            )
            for ch in chunks:
                cur = c.execute(
                    """INSERT INTO chunks (id, workspace_id, document_id, ordinal, text, page,
                       locator, heading) VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        ch.id,
                        ch.workspace_id,
                        ch.document_id,
                        ch.ordinal,
                        ch.text,
                        ch.page,
                        ch.locator,
                        ch.heading,
                    ),
                )
                rowids.append(int(cur.lastrowid or 0))
            c.execute("DELETE FROM generations WHERE workspace_id = ?", (doc.workspace_id,))
        return rowids

    def list_documents(self, ws_id: str) -> list[Document]:
        rows = self.query(
            "SELECT * FROM documents WHERE workspace_id = ? ORDER BY created_at", (ws_id,)
        )
        return [Document(**dict(r)) for r in rows]

    def get_document(self, doc_id: str) -> Document | None:
        rows = self.query("SELECT * FROM documents WHERE id = ?", (doc_id,))
        return Document(**dict(rows[0])) if rows else None

    def find_document_by_name(self, ws_id: str, file_name: str) -> Document | None:
        rows = self.query(
            "SELECT * FROM documents WHERE workspace_id = ? AND file_name = ?", (ws_id, file_name)
        )
        return Document(**dict(rows[0])) if rows else None

    def delete_document(self, doc_id: str) -> list[int]:
        """Delete a document; return the rowids of its chunks so FAISS can drop them."""
        doc = self.get_document(doc_id)
        if doc is None:
            return []
        rowids = [
            r["rowid"]
            for r in self.query("SELECT rowid FROM chunks WHERE document_id = ?", (doc_id,))
        ]
        with self.tx() as c:
            c.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
            c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            c.execute("DELETE FROM generations WHERE workspace_id = ?", (doc.workspace_id,))
        return rowids

    # -- chunks -------------------------------------------------------------
    _CHUNK_COLS = """c.rowid, c.id, c.workspace_id, c.document_id, c.ordinal, c.text, c.page,
                     c.locator, c.heading, d.file_name, d.file_type"""

    def chunks_by_rowids(self, rowids: Sequence[int]) -> dict[int, Chunk]:
        if not rowids:
            return {}
        marks = ",".join("?" * len(rowids))
        rows = self.query(
            f"SELECT {self._CHUNK_COLS} FROM chunks c JOIN documents d ON d.id = c.document_id "
            f"WHERE c.rowid IN ({marks})",
            list(rowids),
        )
        return {r["rowid"]: Chunk(**dict(r)) for r in rows}

    def document_chunks(self, doc_id: str) -> list[Chunk]:
        rows = self.query(
            f"SELECT {self._CHUNK_COLS} FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE c.document_id = ? ORDER BY c.ordinal",
            (doc_id,),
        )
        return [Chunk(**dict(r)) for r in rows]

    def workspace_rowids(self, ws_id: str) -> list[int]:
        return [
            r["rowid"]
            for r in self.query("SELECT rowid FROM chunks WHERE workspace_id = ?", (ws_id,))
        ]

    def keyword_search(
        self, ws_id: str, fts_query: str, limit: int, document_ids: Sequence[str] | None = None
    ) -> list[tuple[int, float]]:
        """BM25 over FTS5. Returns (rowid, score) with higher scores better."""
        if not fts_query:
            return []
        sql = (
            "SELECT c.rowid AS rowid, bm25(chunks_fts) AS score FROM chunks_fts "
            "JOIN chunks c ON c.rowid = chunks_fts.rowid "
            "WHERE chunks_fts MATCH ? AND c.workspace_id = ?"
        )
        params: list[Any] = [fts_query, ws_id]
        if document_ids:
            sql += f" AND c.document_id IN ({','.join('?' * len(document_ids))})"
            params.extend(document_ids)
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        try:
            rows = self.query(sql, params)
        except sqlite3.OperationalError:
            return []
        # SQLite's bm25() is lower-is-better; negate so higher is better everywhere.
        return [(r["rowid"], -float(r["score"])) for r in rows]

    # -- chats --------------------------------------------------------------
    def create_chat(self, ws_id: str, title: str) -> str:
        chat_id = new_id()
        with self.tx() as c:
            c.execute("INSERT INTO chats VALUES (?,?,?,?)", (chat_id, ws_id, title, time.time()))
        return chat_id

    def list_chats(self, ws_id: str) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.query(
                "SELECT * FROM chats WHERE workspace_id = ? ORDER BY created_at DESC", (ws_id,)
            )
        ]

    def chat_workspace(self, chat_id: str) -> str | None:
        rows = self.query("SELECT workspace_id FROM chats WHERE id = ?", (chat_id,))
        return rows[0]["workspace_id"] if rows else None

    def add_message(
        self, chat_id: str, role: str, content: str, citations: list[dict[str, Any]] | None = None
    ) -> str:
        msg_id = new_id()
        with self.tx() as c:
            c.execute(
                "INSERT INTO messages VALUES (?,?,?,?,?,?)",
                (msg_id, chat_id, role, content, json.dumps(citations or []), time.time()),
            )
        return msg_id

    def chat_messages(self, chat_id: str) -> list[dict[str, Any]]:
        rows = self.query(
            "SELECT * FROM messages WHERE chat_id = ? ORDER BY created_at", (chat_id,)
        )
        return [{**dict(r), "citations": json.loads(r["citations"])} for r in rows]

    def delete_chat(self, chat_id: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM chats WHERE id = ?", (chat_id,))

    # -- generation cache ---------------------------------------------------
    def get_generation(self, key: str) -> Any | None:
        rows = self.query("SELECT payload FROM generations WHERE key = ?", (key,))
        return json.loads(rows[0]["payload"]) if rows else None

    def put_generation(self, key: str, ws_id: str, kind: str, payload: Any) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO generations VALUES (?,?,?,?,?)",
                (key, ws_id, kind, json.dumps(payload), time.time()),
            )
