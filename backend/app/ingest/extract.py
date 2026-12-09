"""Turn uploaded files into ordered sections that keep their location in the source.

A section is the smallest unit a citation can point at: a PDF page, a slide, a
DOCX heading block, a block of spreadsheet rows, or a Markdown heading block.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

from app.core.errors import UnsupportedFile

SUPPORTED = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
    ".csv": "csv",
    ".xlsx": "xlsx",
    ".xls": "xlsx",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
}


@dataclass
class Section:
    text: str
    locator: str  # human-readable: "p. 12", "slide 4", "§ Hybrid schemes", "rows 1-40"
    page: int | None = None  # 1-based page for PDFs, used by the viewer
    heading: str | None = None


def file_type_for(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED:
        raise UnsupportedFile(
            f"'{name}' is not supported. Upload PDF, DOCX, PPTX, CSV, XLSX, TXT or Markdown."
        )
    return SUPPORTED[ext]


def clean(text: str) -> str:
    text = text.replace("\x00", " ").replace("­", "")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # re-join words hyphenated across lines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract(name: str, content: bytes, *, ocr: bool = False) -> list[Section]:
    kind = file_type_for(name)
    extractor = {
        "pdf": lambda: _pdf(content, ocr=ocr),
        "docx": lambda: _docx(content),
        "pptx": lambda: _pptx(content),
        "csv": lambda: _table(content, "csv"),
        "xlsx": lambda: _table(content, "xlsx"),
        "txt": lambda: _plain(content, markdown=False),
        "md": lambda: _plain(content, markdown=True),
    }[kind]
    sections = [s for s in extractor() if s.text.strip()]
    if not sections:
        hint = " It may be a scanned PDF; enable OCR to read it." if kind == "pdf" else ""
        raise UnsupportedFile(f"No readable text was found in '{name}'.{hint}")
    return sections


def _pdf(content: bytes, *, ocr: bool) -> list[Section]:
    import pymupdf

    sections: list[Section] = []
    with pymupdf.open(stream=content, filetype="pdf") as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text", sort=True)
            if not text.strip() and ocr:
                text = _ocr_page(page)
            sections.append(Section(text=clean(text), locator=f"p. {i}", page=i))
    return sections


def _ocr_page(page) -> str:  # type: ignore[no-untyped-def]
    """Optional OCR for scanned pages (install the `ocr` extra and Tesseract)."""
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return ""
    pix = page.get_pixmap(dpi=200)
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    return str(pytesseract.image_to_string(image))


def _docx(content: bytes) -> list[Section]:
    import docx

    document = docx.Document(io.BytesIO(content))
    sections: list[Section] = []
    heading = "Introduction"
    buf: list[str] = []

    def flush() -> None:
        if buf:
            sections.append(Section(text=clean("\n".join(buf)), locator=f"§ {heading}",
                                    heading=heading))
            buf.clear()

    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if style.startswith("heading") or style == "title":
            flush()
            heading = text[:120]
        else:
            buf.append(text)
    flush()
    for t_index, table in enumerate(document.tables, start=1):
        rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
        sections.append(Section(text=clean("\n".join(rows)), locator=f"table {t_index}",
                                heading=f"Table {t_index}"))
    return sections


def _pptx(content: bytes) -> list[Section]:
    from pptx import Presentation

    deck = Presentation(io.BytesIO(content))
    sections: list[Section] = []
    for i, slide in enumerate(deck.slides, start=1):
        parts: list[str] = []
        title = None
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                if title is None and shape == getattr(slide.shapes, "title", None):
                    title = shape.text_frame.text.strip()
                parts.append(shape.text_frame.text.strip())
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Speaker notes: {notes}")
        sections.append(Section(text=clean("\n".join(parts)), locator=f"slide {i}",
                                heading=title))
    return sections


def _table(content: bytes, kind: str, rows_per_section: int = 40) -> list[Section]:
    import pandas as pd

    frames: dict[str, pd.DataFrame]
    if kind == "csv":
        frames = {"data": pd.read_csv(io.BytesIO(content))}
    else:
        frames = pd.read_excel(io.BytesIO(content), sheet_name=None)
    sections: list[Section] = []
    for sheet, df in frames.items():
        df = df.dropna(how="all").fillna("")
        cols = [str(c) for c in df.columns]
        for start in range(0, len(df), rows_per_section):
            block = df.iloc[start : start + rows_per_section]
            lines = [
                "; ".join(f"{c}: {v}" for c, v in zip(cols, row, strict=False) if str(v) != "")
                for row in block.itertuples(index=False)
            ]
            prefix = f"sheet {sheet}, " if kind == "xlsx" else ""
            locator = f"{prefix}rows {start + 1}-{start + len(block)}"
            sections.append(Section(text="\n".join(lines), locator=locator, heading=str(sheet)))
    return sections


def _plain(content: bytes, *, markdown: bool) -> list[Section]:
    text = content.decode("utf-8", errors="replace")
    if not markdown:
        return [Section(text=clean(text), locator="text")]
    sections: list[Section] = []
    heading = "Introduction"
    buf: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^#{1,6}\s+(.*)", line)
        if m:
            if "".join(buf).strip():
                sections.append(Section(text=clean("\n".join(buf)), locator=f"§ {heading}",
                                        heading=heading))
            heading, buf = m.group(1).strip()[:120], []
        else:
            buf.append(line)
    if "".join(buf).strip():
        sections.append(Section(text=clean("\n".join(buf)), locator=f"§ {heading}",
                                heading=heading))
    return sections
