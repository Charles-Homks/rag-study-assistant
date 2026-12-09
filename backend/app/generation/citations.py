"""Citation handling.

Two id schemes are used:
- Q&A evidence is numbered 1..k, so the model writes [1], [2].
- Summaries and key points come from many map-step notes, so evidence carries the
  chunk's database id, written [S123]. After generation these are validated against
  the chunks actually supplied and renumbered 1..n for display.

Any id the model invents is removed, so a citation on screen always points at text
the model was really shown.
"""

from __future__ import annotations

import re
from typing import Any

from app.store.models import Chunk

_NUM = re.compile(r"\[(\d{1,3})\]")
_SID = re.compile(r"\[S(\d+)\]")


def citation_dict(n: int, chunk: Chunk, score: float | None = None) -> dict[str, Any]:
    return {
        "n": n,
        "chunk_id": chunk.id,
        "document_id": chunk.document_id,
        "file_name": chunk.file_name,
        "file_type": chunk.file_type,
        "locator": chunk.locator,
        "page": chunk.page,
        "heading": chunk.heading,
        "text": chunk.text,
        "score": score,
    }


def format_numbered_evidence(chunks: list[Chunk]) -> str:
    return "\n\n".join(
        f"[{i}] ({c.file_name}, {c.locator})\n{c.text}" for i, c in enumerate(chunks, start=1)
    )


def format_sid_evidence(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"[S{c.rowid}] ({c.locator})\n{c.text}" for c in chunks)


def used_numbers(text: str, k: int) -> tuple[str, list[int]]:
    """Strip invalid [n] markers and return the valid ones in order of first use."""
    used: list[int] = []

    def keep(m: re.Match[str]) -> str:
        n = int(m.group(1))
        if 1 <= n <= k:
            if n not in used:
                used.append(n)
            return m.group(0)
        return ""

    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", _NUM.sub(keep, text))
    return cleaned, used


class SidResolver:
    """Renumbers [S<rowid>] markers across several pieces of text to [1], [2], ..."""

    def __init__(self, chunks: dict[int, Chunk]) -> None:
        self.chunks = chunks
        self.order: list[int] = []

    def resolve(self, text: str) -> str:
        def sub(m: re.Match[str]) -> str:
            rid = int(m.group(1))
            if rid not in self.chunks:
                return ""
            if rid not in self.order:
                self.order.append(rid)
            return f"[{self.order.index(rid) + 1}]"

        out = _SID.sub(sub, text)
        return re.sub(r"\s+([.,;:])", r"\1", out).strip()

    def citations(self) -> list[dict[str, Any]]:
        return [citation_dict(i, self.chunks[rid]) for i, rid in enumerate(self.order, start=1)]
