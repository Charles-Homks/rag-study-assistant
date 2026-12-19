import json

from fastapi.testclient import TestClient


def _upload(client: TestClient, ws: str, data: bytes) -> dict:
    return client.post(
        f"/api/workspaces/{ws}/documents", files=[("files", ("crypto.md", data))]
    ).json()


def test_workspace_lifecycle(client: TestClient) -> None:
    ws = client.post("/api/workspaces", json={"name": "Networks"}).json()
    assert client.get("/api/workspaces").json()[0]["name"] == "Networks"
    assert client.delete(f"/api/workspaces/{ws['id']}").status_code == 204
    assert client.get(f"/api/workspaces/{ws['id']}").status_code == 404


def test_upload_reports_bad_files_without_failing_batch(
    client: TestClient, workspace: str, crypto_md: bytes
) -> None:
    r = client.post(
        f"/api/workspaces/{workspace}/documents",
        files=[("files", ("crypto.md", crypto_md)), ("files", ("x.exe", b"MZ"))],
    ).json()
    assert len(r["added"]) == 1 and r["errors"][0]["file_name"] == "x.exe"
    assert r["added"][0]["n_chunks"] >= 3


def test_reupload_replaces_document(client: TestClient, workspace: str, crypto_md: bytes) -> None:
    _upload(client, workspace, crypto_md)
    _upload(client, workspace, crypto_md)
    docs = client.get(f"/api/workspaces/{workspace}/documents").json()
    assert len(docs) == 1


def test_chat_streams_and_strips_invented_citations(
    client: TestClient, workspace: str, crypto_md: bytes
) -> None:
    _upload(client, workspace, crypto_md)
    chat = client.post(f"/api/workspaces/{workspace}/chats", json={}).json()
    with client.stream(
        "POST", f"/api/chats/{chat['id']}/ask", json={"question": "What is asymmetric encryption?"}
    ) as r:
        body = "".join(r.iter_text())
    events = [json.loads(line[5:]) for line in body.splitlines() if line.startswith("data:")]
    kinds = [e["type"] for e in events]
    assert kinds[0] == "retrieval" and kinds[-1] == "done" and "token" in kinds
    done = events[-1]
    assert "[42]" not in done["answer"]  # citation to evidence that was never supplied
    assert [c["n"] for c in done["citations"]] == [1]
    msgs = client.get(f"/api/chats/{chat['id']}/messages").json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]


def test_follow_up_questions_are_rewritten(
    client: TestClient, workspace: str, crypto_md: bytes, fake_llm
) -> None:  # type: ignore[no-untyped-def]
    _upload(client, workspace, crypto_md)
    chat = client.post(f"/api/workspaces/{workspace}/chats", json={}).json()
    for q in ["What is RSA?", "Why is it slow?"]:
        with client.stream("POST", f"/api/chats/{chat['id']}/ask", json={"question": q}) as r:
            body = "".join(r.iter_text())
    first = json.loads(next(line[5:] for line in body.splitlines() if line.startswith("data:")))
    assert first["query"].startswith("standalone query")


def test_summary_covers_whole_document_and_validates_ids(
    client: TestClient, workspace: str, crypto_md: bytes
) -> None:
    _upload(client, workspace, crypto_md)
    s = client.post(f"/api/workspaces/{workspace}/summary", json={}).json()
    assert "[S" not in s["overview"] and "999999" not in s["overview"]
    assert s["overview"].endswith("[1]")
    assert s["citations"] and s["citations"][0]["n"] == 1
    # second call is served from cache: no new model calls
    assert client.post(f"/api/workspaces/{workspace}/summary", json={}).json() == s


def test_key_points_and_exam_pack(client: TestClient, workspace: str, crypto_md: bytes) -> None:
    _upload(client, workspace, crypto_md)
    kp = client.post(f"/api/workspaces/{workspace}/key-points", json={"n": 5}).json()
    assert kp["points"] and all("[" in p["point"] for p in kp["points"])
    ex = client.post(f"/api/workspaces/{workspace}/exam-pack", json={"n": 1}).json()
    q = ex["questions"][0]
    assert q["marking_points"] == ["two keys"]
    assert [c["n"] for c in q["citations"]] == [1]  # [7] was out of range and removed
    assert "[7]" not in q["answer"]


def test_exports(client: TestClient, workspace: str, crypto_md: bytes) -> None:
    _upload(client, workspace, crypto_md)
    md = client.post(
        f"/api/workspaces/{workspace}/export", json={"kind": "summary", "format": "md"}
    )
    assert md.status_code == 200 and "## Sources" in md.text
    docx = client.post(
        f"/api/workspaces/{workspace}/export", json={"kind": "exam_pack", "format": "docx", "n": 1}
    )
    assert docx.content[:2] == b"PK"
    anki = client.post(
        f"/api/workspaces/{workspace}/export", json={"kind": "exam_pack", "format": "anki", "n": 1}
    )
    assert anki.text.startswith("Explain public-key encryption.")


def test_no_model_configured_gives_clear_503(settings) -> None:  # type: ignore[no-untyped-def]
    from app.main import create_app

    client = TestClient(create_app(settings))
    ws = client.post("/api/workspaces", json={"name": "x"}).json()["id"]
    client.post(
        f"/api/workspaces/{ws}/documents", files=[("files", ("a.txt", b"Some words here."))]
    )
    r = client.post(f"/api/workspaces/{ws}/summary", json={})
    assert r.status_code == 503 and "No language model" in r.json()["detail"]
    assert client.get("/api/status").json()["llm"]["configured"] is False
