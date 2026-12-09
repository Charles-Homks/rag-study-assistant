from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"


class FakeLLM:
    """Deterministic stand-in for a model: echoes evidence ids so citation handling,
    JSON parsing and map-reduce can be tested without network access."""

    name = "fake"
    model = "fake-1"

    def __init__(self) -> None:
        self.calls: list[list[dict[str, str]]] = []

    def complete(self, messages, *, max_tokens=1200, json_mode=False) -> str:  # type: ignore[no-untyped-def]
        self.calls.append(messages)
        system, user = messages[0]["content"], messages[-1]["content"]
        sids = re.findall(r"\[S\d+\]", user)
        if "standalone search query" in system:
            return "standalone query about " + user.split("Latest:")[-1].strip()
        if "revision notes" in system and "Return JSON" not in system:
            return "\n".join(f"- note {i} {sid}" for i, sid in enumerate(sids[:5]))
        if '"overview"' in system:
            return json.dumps(
                {
                    "overview": f"Overview {sids[0]} [S999999]",
                    "sections": [{"heading": "Topic", "text": f"Body {sids[-1]}"}],
                }
            )
        if '"points"' in system:
            return json.dumps(
                {"points": [{"point": f"Point {s}", "category": "concept"} for s in sids[:3]]}
            )
        if '"questions"' in system:
            return json.dumps(
                {
                    "questions": [
                        {
                            "question": "Explain public-key encryption.",
                            "difficulty": "medium",
                            "type": "explain",
                            "marks": 5,
                        }
                    ]
                }
            )
        if '"marking_points"' in system:
            return '```json\n{"answer": "It uses two keys [1][7].", "marking_points": ["two keys"]}\n```'
        return "ok"

    def stream(self, messages, *, max_tokens=1200) -> Iterator[str]:  # type: ignore[no-untyped-def]
        self.calls.append(messages)
        yield from ["Asymmetric encryption ", "uses a key pair [1]. ", "Invented [42]."]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        embedding_backend="hashing",
        reranker_model=None,
        llm_provider="none",
        chunk_words=60,
        chunk_overlap_words=10,
        _env_file=None,
    )  # type: ignore[call-arg]


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(settings: Settings, fake_llm: FakeLLM) -> TestClient:
    return TestClient(create_app(settings, llm=fake_llm))


@pytest.fixture
def workspace(client: TestClient) -> str:
    return client.post("/api/workspaces", json={"name": "Cryptography"}).json()["id"]


@pytest.fixture
def crypto_md() -> bytes:
    return (FIXTURES / "crypto.md").read_bytes()
