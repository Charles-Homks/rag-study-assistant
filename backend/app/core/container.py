"""Wires the components together once per process."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.index.embedder import (
    CrossEncoderReranker,
    Embedder,
    FastEmbedder,
    HashingEmbedder,
    Reranker,
)
from app.index.vector_store import VectorStore
from app.llm.providers import LLM, build_llm
from app.retrieval.hybrid import Retriever
from app.store.db import Database


@dataclass
class Container:
    settings: Settings
    db: Database
    embedder: Embedder
    reranker: Reranker | None
    vectors: VectorStore
    retriever: Retriever
    llm: LLM

    def set_llm(self, llm: LLM) -> None:
        self.llm = llm


def build_container(settings: Settings, llm: LLM | None = None) -> Container:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.db_path)
    embedder: Embedder
    reranker: Reranker | None = None
    if settings.embedding_backend == "hashing":
        embedder = HashingEmbedder()
    else:
        embedder = FastEmbedder(settings.embedding_model)
        if settings.reranker_model:
            reranker = CrossEncoderReranker(settings.reranker_model)
    # Namespacing the index directory by model means switching models never mixes vectors.
    model_slug = (
        settings.embedding_model if settings.embedding_backend == "fastembed" else "hashing"
    ).replace("/", "__")
    vectors = VectorStore(settings.index_dir / model_slug, embedder.dim)
    retriever = Retriever(
        db, vectors, embedder, reranker, settings.retrieve_candidates, settings.rerank_candidates
    )
    return Container(
        settings, db, embedder, reranker, vectors, retriever, llm or build_llm(settings)
    )
