# RAG-Based Student Study and Research Assistant MVP

This is a lightweight MVP prototype for your final year project:

**RAG-Based Student Study and Research Assistant for Multi-Source Academic Materials with Citations**

## What this MVP already does

- Uploads academic materials in these formats:
  - PDF
  - DOCX
  - PPTX
  - CSV / Excel
  - TXT / Markdown
- Extracts text and metadata
- Chunks and indexes the extracted content
- Retrieves relevant evidence for a query
- Generates:
  - study summaries
  - key points
  - grounded answers
  - exam-style questions
  - model answers
- Displays source-aware citations and evidence snippets

## What remains limited for now

- HTML / web page ingestion
- OCR for scanned image documents
- full automated grading
- timed CBT mode
- adaptive weak-area recommendation

## Setup

1. Create a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the Streamlit app:

```bash
streamlit run app.py
```

## Optional LLM support

The app can run in two modes:

### Mode 1: Local fallback mode
If you do **not** set an API key, the app still works using deterministic evidence-based fallback outputs. This is enough for early prototype testing, screenshots, and UI flow checks.

### Mode 2: OpenAI-backed generation
If you want stronger summaries, answers, and question generation, set:

```bash
export OPENAI_API_KEY="your_key_here"
```

On Windows PowerShell:

```powershell
$env:OPENAI_API_KEY="your_key_here"
```

Then restart the app.

## Suggested module growth path

1. Strengthen PDF + DOCX + PPTX support first.
2. Add CSV/Excel polishing next.
3. Add HTML and OCR only after the core is stable.
4. Add logging for dataset counts, chunk counts, and timings for Chapter Four.
5. Capture screenshots after the core flows are stable.

## Suggested Chapter Four evidence to collect from this MVP

- Number of files uploaded by type
- Number of source units extracted
- Number of chunks created
- Top-k retrieval setting used
- Screenshots of:
  - upload/indexing screen
  - summary output
  - key-point output
  - grounded answer with citations
  - exam-question generation
  - model answers
- Response timings from the interface

## Next improvement suggestions

- Save indexed sessions to disk
- Add OCR module for scanned PDFs/images
- Add source filtering by course/module
- Add citation highlighting in the UI
- Add export to DOCX/PDF for generated study packs
