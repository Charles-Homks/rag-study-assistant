# RAG-Based Student Study and Research Assistant

Final-year project (FUT Minna, CSC, 2026). A retrieval-augmented generation system over a student's own uploaded academic materials, producing grounded summaries, key points, Q&A, and exam packs — all with source-aware citations.

**Current build:** V2 — FastAPI backend + React HTML frontend, single-process, run with one command.

---

## Quick start (one command)

After running the one-time setup once, just launch:

```bash
./start_app.command          # Mac / Linux
start_app.bat                # Windows (double-click)
```

The app comes up at **http://localhost:8000**.

### First time only — install dependencies

```bash
./setup.command              # Mac / Linux
setup.bat                    # Windows (double-click)
```

Creates `.venv/`, installs from `requirements.txt`, downloads the embedding model, and creates `.env` from `.env.example`.

---

## OpenAI key configuration

The app runs in two modes:

| Mode | When | How it picks |
|------|------|---------------|
| **LLM** (gpt-4o-mini by default) | An OpenAI API key is set | green badge in the top bar |
| **Fallback** (deterministic, no network) | No key set, or key is invalid | amber badge in the top bar |

### Three ways to set the key

1. **`.env` file** (recommended for the defence laptop)
   ```
   OPENAI_API_KEY=sk-...
   OPENAI_MODEL=gpt-4o-mini
   ```
2. **Environment variable** before launch
   ```bash
   export OPENAI_API_KEY=sk-...     # mac/linux
   set OPENAI_API_KEY=sk-...        # windows cmd
   ```
3. **Settings dialog in the UI** — click `SWITCH` in the top right and paste the key. Held in process memory only; not written to disk. The mode badge flips immediately, no restart needed.

The key is never logged. Authentication failures are recorded (without the key value) in `logs/llm_errors.jsonl`.

---

## API surface

The browser UI is one page (`static/index.html`) plus the API below. All endpoints are JSON unless noted.

| Method | Path | Purpose |
|--------|------|---------|
| GET    | `/`                       | Serves the React HTML |
| GET    | `/api/status`             | Mode, model, settings, index summary |
| POST   | `/api/upload`             | Multipart upload of one or more files |
| POST   | `/api/index`              | Build the index over the uploaded files |
| POST   | `/api/clear`              | Drop the index and all uploaded files |
| POST   | `/api/summary`            | Corpus-wide study summary |
| POST   | `/api/key-points`         | Key revision points |
| POST   | `/api/query`              | Q&A — body `{question, top_k?, source_file_filter?, source_type_filter?}` |
| POST   | `/api/exam-pack`          | Exam questions + model answers — form `n_questions` |
| POST   | `/api/settings`           | Update runtime settings (keys, chunk size, etc.) |
| GET    | `/api/metrics`            | Aggregated session telemetry |
| POST   | `/api/export/{summary,key-points,query,exam-pack}` | Download .docx of the named generation |

Interactive docs at **http://localhost:8000/docs** while the server is running.

---

## Project structure

```
main.py                   FastAPI entry point — routes only
study_assistant.py        RAG core: extract, chunk, embed, retrieve, generate
metrics.py                JSONL telemetry + snapshot for the Project metrics tab
exporters.py              .docx export of any generation
static/index.html         Single-page React UI (Babel standalone at runtime)
static/vendor/            Vendored React + Babel for offline operation
requirements.txt          Pinned production dependencies
.env.example              Template — copy to .env and add your key
setup.{bat,command}       Cross-platform first-time install scripts
start_app.{bat,command}   Cross-platform launchers
```

---

## What the system does

- **Ingests** PDF, DOCX, PPTX, CSV/XLSX, TXT/MD
- **Indexes** with `sentence-transformers/all-MiniLM-L6-v2` + FAISS `IndexFlatIP`
- **Retrieves** by cosine similarity, top-k, with file-name and file-type filters
- **Generates** grounded summaries, key points, Q&A, and exam packs in two modes
- **Cites** every answer with file-type aware locators (`p. 12`, `slide 7`, `§ Hybrid schemes`)
- **Exports** any generation to .docx
- **Logs** indexing + query telemetry for Chapter Four evidence

---

## Defence-day demo plan

1. Cold-boot the laptop; double-click `start_app.bat` (or `.command`).
2. Browser opens; mode badge confirms LLM/Fallback state.
3. Drag 2–3 academic PDFs onto the upload zone. Stat cards populate.
4. Walk through each tab: Summary → Key points → Ask → Exam pack.
5. Open `SWITCH` (top right) → paste API key live; badge flips to green.
6. Re-run a question to show the quality lift.
7. Export an answer to .docx, open in Word to show citations preserved.
8. Open Project metrics tab — show live telemetry from steps 4–7.

If anything fails on the day, the previous Streamlit-based build is preserved at the git tag `streamlit-v1-stable`. Check it out and run the old launcher as a fallback.

---

## Out of scope for V2

- Authentication, multi-user
- Persistent storage across server restarts (in-memory)
- HTTPS / production hardening
- OCR for scanned image PDFs
- HTML / web page ingestion
- Streaming responses
- Mobile-responsive design (desktop only)

These belong to a later Track B build.
