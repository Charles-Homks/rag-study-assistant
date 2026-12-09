"""Download the evaluation corpus: five Wikipedia articles on cryptography.

Wikipedia text is licensed CC BY-SA 4.0, so it can be redistributed with attribution,
unlike most lecture notes. Each article is pinned to a revision id so results are
reproducible. Run:  uv run --project backend python eval/fetch_corpus.py
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ARTICLES = [
    "Advanced Encryption Standard",
    "RSA cryptosystem",
    "Public-key cryptography",
    "Transport Layer Security",
    "Cryptographic hash function",
]
OUT = Path(__file__).parent / "data" / "corpus"
LOCK = Path(__file__).parent / "data" / "corpus.lock.json"
API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "rag-study-assistant-eval/2.0 (open-source research tool)"}


def _get(params: dict[str, str]) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
        return json.load(r)


def to_markdown(title: str, text: str) -> str:
    """Wikipedia plain-text extracts mark headings as '== Heading =='."""
    text = re.sub(
        r"^(=+)\s*(.*?)\s*=+\s*$",
        lambda m: "#" * min(len(m.group(1)), 6) + " " + m.group(2),
        text,
        flags=re.M,
    )
    cut = re.search(
        r"^#+ (See also|References|Notes|Further reading|External links)\s*$", text, flags=re.M
    )
    if cut:
        text = text[: cut.start()]
    return f"# {title}\n\n{text.strip()}\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    for title in ARTICLES:
        params = {
            "action": "query",
            "prop": "extracts|revisions",
            "explaintext": "1",
            "rvprop": "ids",
            "redirects": "1",
        }
        if title in lock:
            # A pinned revision: fetch exactly that text.
            params |= {"revids": str(lock[title])}
        else:
            params |= {"titles": title}
        page = _get(params)["query"]["pages"][0]
        lock[title] = page["revisions"][0]["revid"]
        name = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") + ".md"
        (OUT / name).write_text(to_markdown(page["title"], page["extract"]), encoding="utf-8")
        print(
            f"{title}: revision {lock[title]}, {len(page['extract'].split())} words",
            file=sys.stderr,
        )
    LOCK.write_text(json.dumps(lock, indent=2) + "\n")


if __name__ == "__main__":
    main()
