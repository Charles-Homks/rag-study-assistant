"""Export generations to Markdown, Word and Anki-ready CSV, with sources preserved."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

_CITE = re.compile(r"\[(\d+)\]")


def _sources_md(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return ""
    lines = [f"{c['n']}. {c['file_name']}, {c['locator']}" for c in citations]
    return "\n\n## Sources\n\n" + "\n".join(lines) + "\n"


def to_markdown(kind: str, data: dict[str, Any], title: str) -> str:
    out = [f"# {title}\n"]
    if kind == "summary":
        out.append(data.get("overview", "") + "\n")
        for s in data.get("sections", []):
            out.append(f"## {s['heading']}\n\n{s['text']}\n")
        out.append(_sources_md(data.get("citations", [])))
    elif kind == "key_points":
        out.extend(f"- {p['point']}" for p in data.get("points", []))
        out.append(_sources_md(data.get("citations", [])))
    elif kind == "exam_pack":
        for i, q in enumerate(data.get("questions", []), start=1):
            out.append(f"## Question {i} ({q['difficulty']}, {q['marks']} marks)\n")
            out.append(f"{q['question']}\n\n**Model answer.** {q['answer']}\n")
            if q.get("marking_points"):
                out.append(
                    "**Marking points**\n\n"
                    + "\n".join(f"- {m}" for m in q["marking_points"])
                    + "\n"
                )
            if q.get("citations"):
                out.append(
                    "Sources: "
                    + "; ".join(
                        f"[{c['n']}] {c['file_name']}, {c['locator']}" for c in q["citations"]
                    )
                    + "\n"
                )
    elif kind == "answer":
        out.append(f"**Question.** {data.get('question', '')}\n\n{data.get('answer', '')}")
        out.append(_sources_md(data.get("citations", [])))
    return "\n".join(out).strip() + "\n"


def to_docx(markdown: str) -> bytes:
    """Render the simple Markdown produced above into a Word document."""
    import docx
    from docx.shared import Pt

    document = docx.Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    for line in markdown.splitlines():
        if line.startswith("# "):
            document.add_heading(line[2:], level=0)
        elif line.startswith("## "):
            document.add_heading(line[3:], level=1)
        elif line.startswith("- "):
            _add_runs(document.add_paragraph(style="List Bullet"), line[2:])
        elif re.match(r"^\d+\. ", line):
            _add_runs(document.add_paragraph(style="List Number"), line.split(". ", 1)[1])
        elif line.strip():
            _add_runs(document.add_paragraph(), line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def _add_runs(paragraph, text: str) -> None:  # type: ignore[no-untyped-def]
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if part:
            paragraph.add_run(part).bold = i % 2 == 1


def exam_to_anki_csv(data: dict[str, Any]) -> str:
    """Front/back CSV that Anki imports directly (File > Import)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    for q in data.get("questions", []):
        back = _CITE.sub("", q["answer"]).strip()
        if q.get("marking_points"):
            back += "<br><br>" + "<br>".join(f"• {m}" for m in q["marking_points"])
        writer.writerow([q["question"], back, q.get("difficulty", "")])
    return buf.getvalue()
