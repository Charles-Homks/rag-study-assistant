from fastapi.testclient import TestClient

from app.retrieval.hybrid import fts_query, rrf


def test_rrf_rewards_agreement() -> None:
    scores = rrf([[1, 2, 3], [3, 1, 4]])
    assert max(scores, key=scores.__getitem__) in {1, 3}
    assert scores[1] > scores[2] and scores[3] > scores[4]


def test_fts_query_keeps_course_codes_and_drops_stopwords() -> None:
    q = fts_query("What is covered in CPT 515?")
    assert '"CPT 515"' in q
    assert '"what"' not in q and '"is"' not in q


def _upload(client: TestClient, ws: str, data: bytes) -> dict:
    r = client.post(f"/api/workspaces/{ws}/documents", files=[("files", ("crypto.md", data))])
    assert r.status_code == 200, r.text
    return r.json()


def test_hybrid_search_finds_exact_course_code(
    client: TestClient, workspace: str, crypto_md: bytes
) -> None:
    _upload(client, workspace, crypto_md)
    hits = client.post(
        f"/api/workspaces/{workspace}/search", json={"query": "CPT 515", "k": 3}
    ).json()
    assert hits[0]["locator"] == "§ Hybrid schemes"


def test_search_filters_by_document(client: TestClient, workspace: str, crypto_md: bytes) -> None:
    _upload(client, workspace, crypto_md)
    other = client.post(
        f"/api/workspaces/{workspace}/documents",
        files=[("files", ("other.txt", b"Photosynthesis converts light energy."))],
    ).json()["added"][0]
    hits = client.post(
        f"/api/workspaces/{workspace}/search",
        json={"query": "encryption keys", "document_ids": [other["id"]]},
    ).json()
    assert hits and all(h["document_id"] == other["id"] for h in hits)
