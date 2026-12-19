# ADR 0001: Hybrid retrieval with reranking

**Status:** accepted · **Date:** December 2026

## Context
Version 1 used dense retrieval only (MiniLM embeddings in FAISS). Students ask about exact tokens such as course codes ("CPT 515"), standards ("AES-256") and formula names, which embeddings blur together.

## Decision
Run dense search (FAISS) and keyword search (SQLite FTS5, BM25) in parallel over 30 candidates each, fuse the rankings with Reciprocal Rank Fusion (k = 60), then rerank the fused list with a small cross-encoder and keep the top 6.

## Consequences
- Exact-term questions are answered reliably; paraphrased questions still work through the dense side.
- RRF needs no score calibration between BM25 and cosine similarity.
- The reranker adds roughly tens of milliseconds per query on a laptop CPU. It can be disabled with `RERANKER_MODEL=`.
- The benefit is measured, not assumed: `eval/run_eval.py` compares all four modes.
