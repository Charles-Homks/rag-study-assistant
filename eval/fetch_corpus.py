"""Download the evaluation corpus: five Wikipedia articles on cryptography.

Wikipedia text is licensed CC BY-SA 4.0, so it can be redistributed with attribution,
unlike most lecture notes. Each article is pinned to a revision id in
``data/corpus.lock.json`` and fetched as that exact revision, so results are
reproducible. Delete an entry from the lock file to move it to the latest revision.

    uv run --project backend python eval/fetch_corpus.py
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ARTICLES = [
    "Advanced Encryption Standard",
    "RSA cryptosystem",
    "Public-key cryptography",
    "Transport Layer Security",
    "Cryptographic hash function",
]
DATA = Path(__file__).parent / "data"
OUT = DATA / "corpus"
LOCK = DATA / "corpus.lock.json"
HEADERS = {"User-Agent": "rag-study-assistant-eval/2.0 (open-source research tool)"}
STOP_SECTIONS = {
    "See also",
    "References",
    "Notes",
    "Further reading",
    "External links",
    "Citations",
    "Sources",
    "Bibliography",
}


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
        return bytes(r.read())


def latest_revision(title: str) -> int:
    q = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids",
            "titles": title,
            "redirects": "1",
            "format": "json",
            "formatversion": "2",
        }
    )
    page = json.loads(_get(f"https://en.wikipedia.org/w/api.php?{q}"))["query"]["pages"][0]
    return int(page["revisions"][0]["revid"])


class ArticleText(HTMLParser):
    """Collects headings, paragraphs and list items; skips references, tables and
    infoboxes. Produces Markdown with '#' headings."""

    SKIP = {"table", "style", "script", "sup", "figure", "math"}

    def __init__(self) -> None:
        super().__init__()
        self.out: list[str] = []
        self.buf: list[str] = []
        self.block: str | None = None
        self.skip_depth = 0
        self.stopped = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.stopped:
            return
        if tag in self.SKIP or self.skip_depth:
            self.skip_depth += 1 if tag not in {"br", "img", "wbr"} else 0
            return
        if tag in {"h2", "h3", "h4", "p", "li", "dd"}:
            self.block, self.buf = tag, []

    def handle_endtag(self, tag: str) -> None:
        if self.stopped:
            return
        if self.skip_depth:
            if tag not in {"br", "img", "wbr"}:
                self.skip_depth -= 1
            return
        if tag == self.block:
            text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
            if tag in {"h2", "h3", "h4"}:
                if text in STOP_SECTIONS:
                    self.stopped = True
                    return
                self.out.append("#" * int(tag[1]) + " " + text)
            elif text:
                self.out.append(("- " if tag == "li" else "") + text)
            self.block = None

    def handle_data(self, data: str) -> None:
        if self.block and not self.skip_depth and not self.stopped:
            self.buf.append(data)


def to_markdown(title: str, html: str) -> str:
    parser = ArticleText()
    parser.feed(html)
    return f"# {title}\n\n" + "\n\n".join(parser.out) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lock: dict[str, int] = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    for title in ARTICLES:
        rev = lock.get(title) or latest_revision(title)
        lock[title] = rev
        html = _get(f"https://en.wikipedia.org/w/rest.php/v1/revision/{rev}/html").decode()
        md = to_markdown(title, html)
        name = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") + ".md"
        (OUT / name).write_text(md, encoding="utf-8")
        print(f"{title}: revision {rev}, {len(md.split())} words", file=sys.stderr)
    LOCK.write_text(json.dumps(lock, indent=2) + "\n")


if __name__ == "__main__":
    main()
