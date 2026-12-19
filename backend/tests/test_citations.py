from app.generation.citations import SidResolver, used_numbers
from app.llm.providers import parse_json
from app.store.models import Chunk


def _chunk(rowid: int) -> Chunk:
    return Chunk(
        id=f"c{rowid}",
        workspace_id="w",
        document_id="d",
        ordinal=rowid,
        text="t",
        locator=f"p. {rowid}",
        rowid=rowid,
        file_name="f.pdf",
    )


def test_used_numbers_drops_out_of_range() -> None:
    text, used = used_numbers("A [2]. B [1][9]. C [2].", 3)
    assert used == [2, 1] and "[9]" not in text


def test_sid_resolver_renumbers_in_order_of_use() -> None:
    r = SidResolver({5: _chunk(5), 9: _chunk(9)})
    assert r.resolve("x [S9] y [S5] z [S9] w [S1]") == "x [1] y [2] z [1] w"
    assert [c["locator"] for c in r.citations()] == ["p. 9", "p. 5"]


def test_parse_json_tolerates_fences_and_preamble() -> None:
    assert parse_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Here you go: {"a": 2} hope that helps') == {"a": 2}
