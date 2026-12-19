"""Evaluate retrieval (and optionally generation) on the golden question set.

Retrieval: for each question, a chunk counts as relevant if it comes from the expected
article and contains one of the expected phrases. We report Hit@1, Hit@5 and MRR@10 for
four retrieval modes, so the benefit of each component is measured, not assumed.

Generation (--generate, needs a configured model): answers each question and reports
how often the cited passages are relevant, plus an LLM-as-judge faithfulness score.

    uv run --project backend python eval/fetch_corpus.py
    uv run --project backend python eval/run_eval.py [--generate]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from app.core.config import Settings  # noqa: E402
from app.core.container import build_container  # noqa: E402
from app.generation import service as gen  # noqa: E402
from app.ingest.service import ingest_file  # noqa: E402

MODES = ["dense", "keyword", "hybrid", "hybrid_rerank"]
CORPUS = ROOT / "data" / "corpus"


def relevant(chunk_text: str, file_name: str | None, item: dict) -> bool:
    text = chunk_text.lower()
    return file_name == item["doc"] and any(p.lower() in text for p in item["expect"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generate", action="store_true", help="also evaluate answers")
    ap.add_argument("--embedding-backend", default="fastembed", choices=["fastembed", "hashing"])
    args = ap.parse_args()

    files = sorted(CORPUS.glob("*.md"))
    if not files:
        sys.exit("No corpus found. Run eval/fetch_corpus.py first.")
    golden = [
        json.loads(line)
        for line in (ROOT / "data" / "golden.jsonl").read_text().splitlines()
        if line.strip()
    ]

    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(data_dir=Path(tmp), embedding_backend=args.embedding_backend)
        c = build_container(settings)
        ws = c.db.create_workspace("eval").id
        t0 = time.perf_counter()
        for f in files:
            ingest_file(c, ws, f.name, f.read_bytes())
        index_s = time.perf_counter() - t0
        n_chunks = len(c.db.workspace_rowids(ws))

        # Skip questions whose answer phrase is not in the pinned corpus at all.
        all_chunks = [ch for d in c.db.list_documents(ws) for ch in c.db.document_chunks(d.id)]
        answerable = [
            g for g in golden if any(relevant(ch.text, ch.file_name, g) for ch in all_chunks)
        ]
        skipped = [g["q"] for g in golden if g not in answerable]

        results: dict[str, dict[str, float]] = {}
        for mode in MODES:
            if mode == "hybrid_rerank" and c.reranker is None:
                continue
            hits1, hits5, rr, latency = [], [], [], []
            for g in answerable:
                t = time.perf_counter()
                found = c.retriever.search(ws, g["q"], k=10, mode=mode)  # type: ignore[arg-type]
                latency.append((time.perf_counter() - t) * 1000)
                ranks = [
                    i
                    for i, h in enumerate(found, start=1)
                    if relevant(h.chunk.text, h.chunk.file_name, g)
                ]
                first = ranks[0] if ranks else None
                hits1.append(first == 1)
                hits5.append(first is not None and first <= 5)
                rr.append(1 / first if first else 0.0)
            results[mode] = {
                "hit@1": statistics.mean(hits1),
                "hit@5": statistics.mean(hits5),
                "mrr@10": statistics.mean(rr),
                "p50_ms": statistics.median(latency),
            }

        report = {
            "embedding_model": settings.embedding_model
            if args.embedding_backend == "fastembed"
            else "hashing",
            "reranker": settings.reranker_model if c.reranker else None,
            "documents": len(files),
            "chunks": n_chunks,
            "index_seconds": round(index_s, 1),
            "questions": len(answerable),
            "skipped": skipped,
            "retrieval": results,
        }

        if args.generate:
            report["generation"] = evaluate_generation(c, ws, answerable)

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "latest.json").write_text(json.dumps(report, indent=2) + "\n")
    md = to_markdown(report)
    (out / "latest.md").write_text(md)
    print(md)


def evaluate_generation(c, ws: str, items: list[dict]) -> dict[str, float]:  # type: ignore[no-untyped-def]
    supported, faithful, refused = [], [], 0
    for g in items:
        events = list(gen.answer_stream(c, gen.Scope(ws), g["q"]))
        done = events[-1]
        if done["type"] != "done":
            refused += 1
            continue
        supported.append(any(relevant(ci["text"], ci["file_name"], g) for ci in done["citations"]))
        evidence = "\n\n".join(s["text"] for s in done["sources"])
        verdict = c.llm.complete(
            [
                {
                    "role": "system",
                    "content": "You are grading whether an answer is fully supported "
                    "by the evidence. Reply with only YES or NO.",
                },
                {"role": "user", "content": f"Evidence:\n{evidence}\n\nAnswer:\n{done['answer']}"},
            ],
            max_tokens=3,
        )
        faithful.append(verdict.strip().upper().startswith("YES"))
        time.sleep(1)  # stay inside free-tier rate limits
    return {
        "model": f"{c.llm.name}/{c.llm.model}",
        "citation_support": statistics.mean(supported) if supported else 0.0,
        "faithfulness_judge": statistics.mean(faithful) if faithful else 0.0,
        "errors": refused,
    }


def to_markdown(r: dict) -> str:
    names = {
        "dense": "Dense only (v1 approach)",
        "keyword": "Keyword only (BM25)",
        "hybrid": "Hybrid (RRF)",
        "hybrid_rerank": "Hybrid + cross-encoder rerank",
    }
    lines = [
        f"Corpus: {r['documents']} documents, {r['chunks']} chunks. "
        f"Questions: {r['questions']}. Embeddings: `{r['embedding_model']}`. "
        f"Reranker: `{r['reranker']}`.",
        "",
        "| Retrieval mode | Hit@1 | Hit@5 | MRR@10 | Median latency |",
        "|---|---|---|---|---|",
    ]
    for mode, m in r["retrieval"].items():
        lines.append(
            f"| {names[mode]} | {m['hit@1']:.2f} | {m['hit@5']:.2f} | "
            f"{m['mrr@10']:.2f} | {m['p50_ms']:.0f} ms |"
        )
    if "generation" in r:
        gm = r["generation"]
        lines += [
            "",
            f"Generation with `{gm['model']}`: citation support "
            f"{gm['citation_support']:.2f}, judged faithfulness "
            f"{gm['faithfulness_judge']:.2f}, errors {gm['errors']}.",
        ]
    if r["skipped"]:
        lines += [
            "",
            f"Skipped {len(r['skipped'])} question(s) whose answer phrase is not in "
            "the pinned corpus:",
        ]
        lines += [f"- {q}" for q in r["skipped"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
