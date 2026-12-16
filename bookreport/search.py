"""Stage 2: find the passages that bear on a question.

    python3 -m bookreport.search OUT_DIR/passages.jsonl "Who hid the letters?" [-n 4]

Two searches run separately and take turns filling the results: embeddings,
which can find a passage described in other words, and keywords, which are
better when the question names things. Needs Ollama with the model below.

Passage embeddings are kept in embeddings.db beside the passages, so only the
first search of a book waits for them, and a stopped run carries on.
"""

import argparse
import array
import contextlib
import hashlib
import json
import math
import pathlib
import re
import sqlite3
import sys
import textwrap
import urllib.error
from dataclasses import dataclass

from bookreport import model

MODEL = "qwen3-embedding:0.6b"
# This model expects a task description on the question, and none on passages.
QUESTION_PREFIX = ("Instruct: Given a question about a book, retrieve the passage "
                   "that answers it\nQuery: ")
BATCH = 16

STOP = set("""a an the and or of to in on at for from with by about after before over
is are was were be been being does do did has have had he his him himself she her it its
they them their who whom whose what when where which why how that this these those as
not no so would could should one another into out up down back than then""".split())


@dataclass
class Hit:
    passage: dict
    meaning: int  # place in the embedding search, from 1
    keyword: int | None  # place in the keyword search, or None if no word matched


def alternate(first, second):
    """Both rankings in turn, best first, each item once."""
    out = {}
    for place in range(max(len(first), len(second))):
        for ranking in (first, second):
            if place < len(ranking):
                out.setdefault(ranking[place])
    return list(out)


def _unit(vector):
    length = math.sqrt(sum(x * x for x in vector)) or 1
    return array.array("f", (x / length for x in vector))


class Search:
    def __init__(self, passages, cache, embed=model.embed, progress=lambda done, total: None):
        if not passages:
            raise ValueError("there are no passages to search")
        self._passages = {p["id"]: p for p in passages}
        if len(self._passages) != len(passages):
            raise ValueError("two passages have the same id")
        self._embed = embed
        self._vectors = self._load(cache, progress)
        self._words = sqlite3.connect(":memory:")
        self._words.execute(
            "create virtual table p using fts5(id unindexed, text, tokenize='porter unicode61')")
        self._words.executemany("insert into p values (?, ?)",
                                [(p["id"], p["text"]) for p in passages])

    def _load(self, cache, progress):
        keys = {i: hashlib.sha256(f"{MODEL}\n{p['text']}".encode()).hexdigest()
                for i, p in self._passages.items()}
        with contextlib.closing(sqlite3.connect(cache)) as db:
            db.execute("create table if not exists vectors (key text primary key, vector blob)")
            saved = dict(db.execute("select key, vector from vectors"))
            missing = [i for i, key in keys.items() if key not in saved]
            for start in range(0, len(missing), BATCH):
                batch = missing[start:start + BATCH]
                vectors = self._embed(MODEL, [self._passages[i]["text"] for i in batch])
                rows = [(keys[i], _unit(v).tobytes()) for i, v in zip(batch, vectors, strict=True)]
                with db:  # saved batch by batch
                    db.executemany("insert or replace into vectors values (?, ?)", rows)
                saved.update(rows)
                progress(start + len(batch), len(missing))
        return {i: array.array("f", saved[key]) for i, key in keys.items()}

    def by_meaning(self, question):
        """Every passage id, closest in meaning first."""
        asked = _unit(self._embed(MODEL, [QUESTION_PREFIX + question])[0])
        close = {i: math.sumprod(asked, v) for i, v in self._vectors.items()}
        return sorted(close, key=lambda i: (-close[i], i))

    def by_keyword(self, question):
        """Ids of the passages that share a word with the question, best first."""
        words = [w for w in re.findall(r"[^\W_]+", question.casefold())
                 if w not in STOP and len(w) > 1]
        if not words:
            return []
        # Each word is quoted, so nothing in the question is read as query syntax.
        query = " OR ".join(f'"{w}"' for w in words)
        rows = self._words.execute(
            "select id from p where p match ? order by bm25(p), id", (query,))
        return [row[0] for row in rows]

    def find(self, question, n=4):
        meaning, keyword = self.by_meaning(question), self.by_keyword(question)
        place = {i: rank for rank, i in enumerate(keyword, 1)}
        return [Hit(self._passages[i], meaning.index(i) + 1, place.get(i))
                for i in alternate(meaning, keyword)[:n]]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("passages", type=pathlib.Path)
    parser.add_argument("question")
    parser.add_argument("-n", type=int, default=4, help="how many passages to return (default 4)")
    parser.add_argument("--full", action="store_true", help="print whole passages")
    args = parser.parse_args(argv)
    if args.n < 1:
        parser.error("-n must be at least 1")

    with open(args.passages, encoding="utf-8") as handle:
        passages = [json.loads(line) for line in handle]

    def progress(done, total):
        print(f"embedded {done}/{total} passages", file=sys.stderr, flush=True)

    try:
        search = Search(passages, args.passages.parent / "embeddings.db", progress=progress)
        hits = search.find(args.question, args.n)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace").strip()
        if error.code == 404:
            sys.exit(f"Ollama does not have the embedding model. Get it with: ollama pull {MODEL}")
        sys.exit(f"Ollama refused the request ({error.code}): {detail}")
    except urllib.error.URLError as error:
        sys.exit(f"Can't reach Ollama ({error.reason}). Is `ollama serve` running?")

    for hit in hits:
        keyword = f"#{hit.keyword}" if hit.keyword else "no match"
        print(f"{hit.passage['id']}  {hit.passage.get('section', '')}")
        print(f"  meaning #{hit.meaning}, keyword {keyword}")
        text = hit.passage["text"]
        if args.full:
            print(f"\n{text}\n")
        else:
            start = textwrap.shorten(text, width=240, placeholder=" ...")
            print(textwrap.indent(textwrap.fill(start, width=78), "  ") + "\n")


if __name__ == "__main__":
    main()
