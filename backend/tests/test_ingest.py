import io

import pytest

from app.core.errors import UnsupportedFile
from app.ingest.chunker import chunk_sections, split_sentences
from app.ingest.extract import Section, extract


def test_markdown_sections_keep_headings(crypto_md: bytes) -> None:
    sections = extract("crypto.md", crypto_md)
    assert [s.heading for s in sections] == [
        "Symmetric encryption",
        "Asymmetric encryption",
        "Hybrid schemes",
    ]
    assert sections[0].locator == "§ Symmetric encryption"


def test_pdf_pages_are_located() -> None:
    import pymupdf

    doc = pymupdf.open()
    for text in ["First page about AES.", "Second page about RSA."]:
        doc.new_page().insert_text((72, 72), text)
    sections = extract("notes.pdf", doc.tobytes())
    assert [(s.page, s.locator) for s in sections] == [(1, "p. 1"), (2, "p. 2")]
    assert "RSA" in sections[1].text


def test_docx_headings_become_sections() -> None:
    import docx

    d = docx.Document()
    d.add_heading("Hashing", level=1)
    d.add_paragraph("SHA-256 produces a 256-bit digest.")
    buf = io.BytesIO()
    d.save(buf)
    sections = extract("week3.docx", buf.getvalue())
    assert sections[0].heading == "Hashing"
    assert "SHA-256" in sections[0].text


def test_csv_rows_are_labelled() -> None:
    sections = extract("marks.csv", b"name,score\nAda,71\nAlan,64\n")
    assert sections[0].locator == "rows 1-2"
    assert "name: Ada; score: 71" in sections[0].text


def test_unsupported_and_empty_files_are_rejected() -> None:
    with pytest.raises(UnsupportedFile):
        extract("virus.exe", b"MZ")
    with pytest.raises(UnsupportedFile):
        extract("blank.txt", b"   ")


def test_chunks_never_cross_sections_and_overlap() -> None:
    sentence = "This is sentence number {} about cryptography and keys."
    long_text = " ".join(sentence.format(i) for i in range(40))
    sections = [
        Section(long_text, "p. 1", page=1),
        Section("Short page two text here.", "p. 2", page=2),
    ]
    chunks = chunk_sections(sections, max_words=50, overlap_words=10)
    assert {c.locator for c in chunks} == {"p. 1", "p. 2"}
    assert all(len(c.text.split()) <= 60 for c in chunks)
    first, second = chunks[0].text, chunks[1].text
    assert first.split(". ")[-1] in second  # overlap carried forward


def test_sentence_splitter_handles_paragraph_breaks() -> None:
    assert split_sentences("One. Two!\n\nThree") == ["One.", "Two!", "Three"]
