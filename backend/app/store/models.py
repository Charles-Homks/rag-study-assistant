from __future__ import annotations

from pydantic import BaseModel


class Workspace(BaseModel):
    id: str
    name: str
    description: str = ""
    created_at: float
    n_documents: int = 0
    n_chunks: int = 0


class Document(BaseModel):
    id: str
    workspace_id: str
    file_name: str
    file_type: str
    stored_path: str
    size_bytes: int
    n_units: int = 0
    n_chunks: int = 0
    status: str = "ready"
    created_at: float


class Chunk(BaseModel):
    id: str
    workspace_id: str
    document_id: str
    ordinal: int
    text: str
    page: int | None = None
    locator: str
    heading: str | None = None
    rowid: int | None = None
    file_name: str | None = None
    file_type: str | None = None
