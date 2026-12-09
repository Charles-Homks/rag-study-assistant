"""Structure-aware chunking.

Chunks never cross a section boundary (page, slide, heading), so every chunk has a
single precise citation. Inside a section, text is split on sentence boundaries into
windows of roughly ``max_words`` words with ``overlap_words`` of overlap.
Very short neighbouring sections (for example a near-empty slide) are kept as their
own chunk rather than merged, because merging would blur the citation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.ingest.extract import Section

_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])|\n{2,}")


@dataclass
class RawChunk:
    text: str
    locator: str
    page: int | None
    heading: str | None


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE.split(text) if p and p.strip()]
    out: list[str] = []
    for p in parts:
        # Guard against pathological "sentences" (tables, code) that are very long.
        words = p.split()
        if len(words) > 120:
            out.extend(" ".join(words[i : i + 120]) for i in range(0, len(words), 120))
        else:
            out.append(p)
    return out


def chunk_sections(
    sections: list[Section], max_words: int = 320, overlap_words: int = 60
) -> list[RawChunk]:
    if overlap_words >= max_words:
        raise ValueError("overlap_words must be smaller than max_words")
    chunks: list[RawChunk] = []
    for sec in sections:
        sentences = split_sentences(sec.text)
        window: list[str] = []
        count = 0
        for sent in sentences:
            n = len(sent.split())
            if window and count + n > max_words:
                chunks.append(_make(window, sec))
                # carry trailing sentences forward as overlap
                carry: list[str] = []
                carried = 0
                for s in reversed(window):
                    w = len(s.split())
                    if carried + w > overlap_words:
                        break
                    carry.insert(0, s)
                    carried += w
                window, count = carry, carried
            window.append(sent)
            count += n
        if window:
            chunks.append(_make(window, sec))
    return [c for c in chunks if len(c.text.split()) >= 3]


def _make(window: list[str], sec: Section) -> RawChunk:
    return RawChunk(text=" ".join(window).strip(), locator=sec.locator, page=sec.page,
                    heading=sec.heading)
