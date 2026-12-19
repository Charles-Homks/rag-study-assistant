from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.core.config import ProviderName


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)


class ScopeIn(BaseModel):
    document_ids: list[str] | None = None
    refresh: bool = False


class KeyPointsIn(ScopeIn):
    n: int = Field(default=10, ge=3, le=25)


class ExamIn(ScopeIn):
    n: int = Field(default=5, ge=1, le=15)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] | None = None


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    document_ids: list[str] | None = None
    k: int = Field(default=8, ge=1, le=30)


class ChatIn(BaseModel):
    title: str = Field(default="New chat", max_length=120)


class LLMSettingsIn(BaseModel):
    provider: ProviderName
    model: str | None = None
    api_key: str | None = None
    base_url: str | None = None


class ExportIn(ScopeIn):
    kind: Literal["summary", "key_points", "exam_pack"]
    format: Literal["md", "docx", "anki"] = "md"
    n: int | None = None
