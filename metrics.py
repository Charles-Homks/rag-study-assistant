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
from typing import Any, Dict, Optional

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


# === V2 FastAPI adapter ======================================================
# The brief V2 main.py constructs ``MetricsLogger()`` at module level and
# calls ``.log_index``, ``.log_query``, and ``.snapshot``. The class is a thin
# wrapper around the module-level functions above so persistent JSONL storage
# and the existing schema are preserved.

class MetricsLogger:
    """Object-shape wrapper around the existing JSONL metric functions."""

    def log_index(self, file_count: int, elapsed: float, chunk_count: int) -> None:
        log_indexing({
            "source_units": file_count,   # one row per file at this layer
            "chunks": chunk_count,
            "errors": [],
            "by_type": {},
            "elapsed_seconds": float(elapsed),
        })

    def log_query(self, kind: str, mode: Optional[str], elapsed: float,
                  citation_count: int) -> None:
        log_query(
            tab=kind,
            query="",
            mode=mode or "unknown",
            latency_ms=float(elapsed) * 1000.0,
            chunks_retrieved=int(citation_count),
        )

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-safe summary for the /api/metrics endpoint."""
        df = load_metrics()
        if df.empty:
            return {"total_queries": 0, "total_indexed_chunks": 0,
                    "avg_latency_ms": 0.0, "llm_share_pct": 0.0,
                    "by_kind": {}, "recent": []}

        queries = df[df["kind"] == "query"].copy() if "kind" in df.columns else df.iloc[0:0]
        indexing = df[df["kind"] == "indexing"].copy() if "kind" in df.columns else df.iloc[0:0]

        total_queries = int(len(queries))
        avg_latency = float(queries["latency_ms"].mean()) if total_queries else 0.0
        llm_share = (float((queries["mode"] == "llm").mean()) * 100.0) if total_queries else 0.0
        total_chunks_indexed = int(indexing["chunks"].sum()) if not indexing.empty else 0

        by_kind: Dict[str, int] = {}
        if total_queries and "tab" in queries.columns:
            by_kind = queries["tab"].value_counts().to_dict()

        recent = []
        if total_queries:
            cols = [c for c in ("timestamp", "tab", "mode", "latency_ms",
                                "chunks_retrieved") if c in queries.columns]
            for row in queries.sort_values("timestamp", ascending=False).head(20)[cols].itertuples(index=False):
                rec = dict(zip(cols, row))
                if "timestamp" in rec and rec["timestamp"] is not None:
                    rec["timestamp"] = str(rec["timestamp"])
                recent.append(rec)

        # Time-series shaped for the React MetricsTab line charts.
        latency_trend: list = []
        queries_per_day: list = []
        if total_queries:
            tail = queries.sort_values("timestamp").tail(14).copy()
            for _, row in tail.iterrows():
                ts = row.get("timestamp")
                label = ""
                if ts is not None and hasattr(ts, "strftime"):
                    label = ts.strftime("%m/%d %H:%M")
                latency_trend.append({
                    "label": label,
                    "v": round(float(row.get("latency_ms", 0)) / 1000.0, 3),
                })

            per_day = (
                queries.assign(day=queries["timestamp"].dt.tz_convert(None).dt.floor("D"))
                       .groupby("day").size().tail(14)
            )
            for day, count in per_day.items():
                queries_per_day.append({
                    "label": day.strftime("%m/%d") if hasattr(day, "strftime") else str(day)[:10],
                    "v": int(count),
                })

        # Mode distribution: counts of llm vs fallback.
        mode_distribution = {"llm": 0, "fallback": 0}
        if total_queries and "mode" in queries.columns:
            for mode_val, n in queries["mode"].value_counts().items():
                mode_distribution[str(mode_val)] = int(n)

        return {
            "total_queries": total_queries,
            "total_indexed_chunks": total_chunks_indexed,
            "avg_latency_ms": round(avg_latency, 1),
            "llm_share_pct": round(llm_share, 1),
            "by_kind": by_kind,
            "recent": recent,
            "latency_trend": latency_trend,
            "queries_per_day": queries_per_day,
            "mode_distribution": mode_distribution,
        }
