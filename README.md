<div align="center">

# RAG Study Assistant

**Grounded, cited study help over your own course materials.**

Upload lecture notes, slides and readings. Ask questions, get whole-document summaries, key points and exam packs, and click any citation to see the exact passage it came from.

[![CI](https://github.com/Charles-Homks/rag-study-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/Charles-Homks/rag-study-assistant/actions/workflows/ci.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)
![TypeScript](https://img.shields.io/badge/TypeScript-React%2019-3178c6)

An [SLAI (Silver Lining in AI)](#credits) project by Charles Homsuk

</div>

---

## Why this exists

General chatbots answer from what they already know, which is not the same as what a particular lecturer taught. Students need answers drawn from *their* materials, and they need to be able to check every claim before an exam. This assistant only answers from the documents in a workspace, cites the page, slide or section behind each sentence, and says so when the answer is not there.

It is a study tool, not a general chatbot, a grading authority or a learning management system.

## Features

| | |
|---|---|
| **Workspaces** | One per course. Everything persists across restarts. |
| **Many formats** | PDF, Word, PowerPoint (including speaker notes), CSV, Excel, text and Markdown. Optional OCR for scanned PDFs. |
| **Cited answers** | Streamed answers with numbered citations. Invented citation numbers are removed before display. |
| **Click-through sources** | Each citation opens the exact passage, and PDFs open at the cited page. |
| **Follow-up questions** | "Why is it slower?" is rewritten into a standalone search using the conversation. |
| **Whole-document summaries** | Map-reduce reads every section, not a sample of chunks. |
| **Key points** | The ten most examinable points, tagged as definition, process, formula and so on. |
| **Exam packs** | Questions by difficulty and type, model answers with their own sources, and marking points. |
| **Exports** | Markdown, Word, and Anki flashcards (CSV). |
| **Any model** | Gemini (free tier), Groq, OpenRouter, Ollama (offline), OpenAI or Anthropic. |

### What changed from version 1

| Area | v1 (May 2026) | v2.0 |
|---|---|---|
| Study outputs | Built from about 10 chunks found by one generic query | Map-reduce over every chunk, cached per document |
| Retrieval | Dense only | Dense + BM25, fused with RRF, cross-encoder rerank |
| Citations | One list per answer | Per-claim, validated, click through to the passage |
| Model | OpenAI only, silent template fallback | Six providers, free default, clear error messages |
| State | In memory, lost on restart | SQLite + FAISS on disk, named workspaces |
| Front end | One 84 KB HTML file compiled in the browser | Vite, React 19, TypeScript, Tailwind |
| Quality evidence | Usage logs | Automated tests, CI and a published retrieval evaluation |

The v1 code is kept at the `v1.0` tag.

## How it works

```mermaid
flowchart LR
    subgraph Ingest
        U[Upload] --> X[Extract sections<br/>pages · slides · headings]
        X --> C[Structure-aware chunks<br/>~320 words, never cross a section]
        C --> E[Embed<br/>bge-small, ONNX]
        C --> K[(SQLite FTS5<br/>BM25)]
        E --> F[(FAISS<br/>per workspace)]
    end
    subgraph Answer
        Q[Question] --> R[Rewrite follow-up]
        R --> D[Dense top 30] & B[BM25 top 30]
        D & B --> RRF[Reciprocal Rank Fusion]
        RRF --> RR[Cross-encoder rerank → top 6]
        RR --> L[LLM with numbered evidence]
        L --> V[Validate citations] --> S[Stream to UI]
    end
    F -.-> D
    K -.-> B
```

Summaries, key points and exam questions use a map-reduce path instead: every chunk is read in batches into revision notes tagged with chunk ids, and the notes are reduced into the final output with the ids kept, then renumbered for display. Each exam answer runs its own retrieval so its citations are specific to it.

Design decisions are recorded in [`docs/adr`](docs/adr):
[hybrid retrieval](docs/adr/0001-hybrid-retrieval.md) ·
[map-reduce study outputs](docs/adr/0002-map-reduce-study-outputs.md) ·
[provider-agnostic models](docs/adr/0003-provider-agnostic-llm.md) ·
[embedded storage](docs/adr/0004-embedded-storage.md).

## Evaluation

Retrieval is measured on 36 questions over five Wikipedia articles on cryptography (CC BY-SA, pinned revisions). A result counts as relevant when it comes from the right article and contains the answer phrase.

<!-- EVAL:START -->
| Retrieval mode | Hit@1 | Hit@5 | MRR@10 |
|---|---|---|---|
| Dense only (the v1 approach) | 0.86 | 0.97 | 0.92 |
| Keyword only (BM25) | 0.86 | 1.00 | 0.91 |
| **Hybrid (RRF)** | **0.89** | **1.00** | **0.94** |
| Hybrid + cross-encoder rerank (default) | 0.89 | 1.00 | 0.94 |

36 questions, 148 chunks, `BAAI/bge-small-en-v1.5` embeddings, `Xenova/ms-marco-MiniLM-L-6-v2` reranker over the top 12 fused results. Measured by the CI workflow in December 2026.

**Reading the results honestly.** Hybrid search finds the right passage in the top five for every question, where dense search alone misses one, and ranks it first more often. On this small set the reranker adds no further gain, and it costs roughly half a second per query on a CPU, so it can be switched off with `RERANKER_MODEL=`. One question is worth about 0.03 on each metric, and the relevance test (right article plus answer phrase) is lenient, so treat these as a sanity check rather than a benchmark.
<!-- EVAL:END -->

Run it yourself with `make eval`. Add `--generate` to `eval/run_eval.py` to also score answers (citation support and an LLM-judged faithfulness check) with your configured model.

## Quick start

### Option A: Docker (one command)

```bash
cp .env.example .env        # add a free Gemini key: https://aistudio.google.com/apikey
docker compose up --build
```

Open http://localhost:8000. The search models (about 150 MB) download automatically the first time.

### Option B: run locally

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/) and Node 20+.

```bash
make install
cp .env.example .env        # add your key
make build                  # build the UI once
make backend                # http://localhost:8000
```

For front-end development, run `make backend` and `make frontend` in two terminals and open http://localhost:5173.

### Choosing a model

| Provider | Cost | Set in `.env` |
|---|---|---|
| Google Gemini | Free tier | `LLM_PROVIDER=gemini`, `LLM_API_KEY=...` |
| Groq | Free tier | `LLM_PROVIDER=groq`, `LLM_API_KEY=...` |
| OpenRouter | Free models available | `LLM_PROVIDER=openrouter`, `LLM_API_KEY=...` |
| Ollama | Free, offline | `LLM_PROVIDER=ollama` (run `ollama pull llama3.2` first) |
| OpenAI / Anthropic | Paid | `LLM_PROVIDER=openai` or `anthropic`, `LLM_API_KEY=...` |

You can also switch provider from the model badge in the top bar. Keys entered there stay in server memory only. Without a model, search still works and the app says so clearly.

## Project structure

```
backend/
  app/
    ingest/       extraction per file type, structure-aware chunking
    index/        embeddings, reranker, FAISS store
    retrieval/    hybrid search, RRF, reranking
    generation/   prompts, citation validation, Q&A, map-reduce outputs
    llm/          provider adapters
    store/        SQLite schema and queries
    export/       Markdown, Word, Anki
    main.py       FastAPI routes
  tests/          pytest suite (offline: fake model, hashing embedder)
frontend/         Vite + React + TypeScript + Tailwind
eval/             corpus fetcher, golden questions, evaluation runner
docs/adr/         architecture decision records
```

API documentation is served at http://localhost:8000/docs.

## Development

```bash
make test     # pytest + vitest
make lint     # ruff, mypy, tsc, oxlint
```

The backend tests run fully offline: a deterministic hashing embedder replaces the ONNX models and a fake model checks citation handling, JSON parsing, caching and error paths.

## Limitations

- Designed for one user per installation; there is no authentication.
- Answer quality depends on the model chosen. Small local models follow the citation rules less reliably.
- OCR is basic and needs Tesseract installed.
- Tables and equations in PDFs are extracted as plain text, so layout-heavy material can lose structure.

## Roadmap

- Timed practice tests from exam packs, with self-marking against marking points
- Weak-area suggestions based on which questions a student struggles with
- Multi-user hosted version (Postgres with pgvector, authentication)
- Better table and equation extraction
- More languages

## Credits

Built by **Charles Homsuk** under **SLAI (Silver Lining in AI)**. Version 1 was a final-year project in Computer Science at the Federal University of Technology, Minna (2026).

Released under the [MIT licence](LICENSE).
