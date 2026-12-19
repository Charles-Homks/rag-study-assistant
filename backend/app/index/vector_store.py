"""One FAISS index per workspace, persisted to disk.

Vectors are L2-normalised, so inner product equals cosine similarity. Each vector's
id is the SQLite rowid of its chunk, which lets deletions and lookups stay in sync
with the database without a separate id map.
"""

from __future__ import annotations

import threading
from pathlib import Path

import faiss
import numpy as np


class VectorStore:
    def __init__(self, index_dir: Path, dim: int) -> None:
        self.index_dir = index_dir
        self.dim = dim
        self._cache: dict[str, faiss.Index] = {}
        self._lock = threading.RLock()
        index_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, ws_id: str) -> Path:
        return self.index_dir / f"{ws_id}.faiss"

    def _get(self, ws_id: str) -> faiss.Index:
        if ws_id not in self._cache:
            path = self._path(ws_id)
            if path.exists():
                index = faiss.read_index(str(path))
                if index.d != self.dim:  # embedding model changed; caller must re-index
                    index = faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))
            else:
                index = faiss.IndexIDMap2(faiss.IndexFlatIP(self.dim))
            self._cache[ws_id] = index
        return self._cache[ws_id]

    def _save(self, ws_id: str) -> None:
        faiss.write_index(self._get(ws_id), str(self._path(ws_id)))

    def add(self, ws_id: str, ids: list[int], vectors: np.ndarray) -> None:
        if not ids:
            return
        with self._lock:
            self._get(ws_id).add_with_ids(
                np.ascontiguousarray(vectors, dtype="float32"), np.array(ids, dtype="int64")
            )
            self._save(ws_id)

    def remove(self, ws_id: str, ids: list[int]) -> None:
        if not ids:
            return
        with self._lock:
            self._get(ws_id).remove_ids(faiss.IDSelectorBatch(np.array(ids, dtype="int64")))
            self._save(ws_id)

    def drop(self, ws_id: str) -> None:
        with self._lock:
            self._cache.pop(ws_id, None)
            self._path(ws_id).unlink(missing_ok=True)

    def count(self, ws_id: str) -> int:
        with self._lock:
            return int(self._get(ws_id).ntotal)

    def search(
        self, ws_id: str, query: np.ndarray, k: int, allowed: set[int] | None = None
    ) -> list[tuple[int, float]]:
        with self._lock:
            index = self._get(ws_id)
            if index.ntotal == 0:
                return []
            params = None
            if allowed is not None:
                if not allowed:
                    return []
                selector = faiss.IDSelectorBatch(np.array(sorted(allowed), dtype="int64"))
                params = faiss.SearchParameters(sel=selector)  # type: ignore[call-arg]
            scores, ids = index.search(
                query.reshape(1, -1).astype("float32"), min(k, index.ntotal), params=params
            )
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0], strict=True) if i != -1]
