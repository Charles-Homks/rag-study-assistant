"""Lightweight metrics logging for the RAG Study Assistant.

All records are appended as JSON Lines to ``logs/metrics.jsonl`` so the
Project-metrics tab can render real, persistent evidence for the defence.

Two record kinds share the file (distinguished by the ``kind`` field):

* ``indexing`` — one row per successful ingestion run.
* ``query``    — one row per user-initiated generation in any tab.

The module is deliberately framework-agnostic: it never imports streamlit
and never raises. Failures during logging are swallowed so the UI cannot
crash because of disk or permission problems.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import pandas as pd

LOGS_DIR = Path("logs")
METRICS_PATH = LOGS_DIR / "metrics.jsonl"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _append(record: Dict[str, Any]) -> None:
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with METRICS_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        # Metrics must never crash the app.
        pass


def log_indexing(stats: Dict[str, Any]) -> None:
    """Append one ``indexing`` row.

    Expects the same dict shape that ``RAGStudyAssistant.ingest_uploaded_files``
    returns: ``source_units``, ``chunks``, ``errors``, ``by_type``.
    """
    record = {
        "kind": "indexing",
        "timestamp": _now_iso(),
        "source_units": int(stats.get("source_units", 0)),
        "chunks": int(stats.get("chunks", 0)),
        "errors": len(stats.get("errors", []) or []),
        "by_type": stats.get("by_type", {}) or {},
    }
    _append(record)


def log_query(
    tab: str,
    query: str,
    mode: str,
    latency_ms: float,
    chunks_retrieved: int,
) -> None:
    """Append one ``query`` row, one per generation call across any tab."""
    record = {
        "kind": "query",
        "timestamp": _now_iso(),
        "tab": tab,
        "query": query,
        "mode": mode or "unknown",
        "latency_ms": float(latency_ms),
        "chunks_retrieved": int(chunks_retrieved),
    }
    _append(record)


def load_metrics() -> pd.DataFrame:
    """Read ``logs/metrics.jsonl`` into a DataFrame.

    Returns an empty DataFrame when the file is missing or unreadable. The
    ``timestamp`` column is parsed to a tz-aware datetime when present so the
    metrics tab can group by day cleanly.
    """
    if not METRICS_PATH.exists():
        return pd.DataFrame()

    rows = []
    try:
        with METRICS_PATH.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        return pd.DataFrame()

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    return df
