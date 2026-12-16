"""Reject drafts that copy the source text or invent quotations."""

import argparse
import re
import sys
import unicodedata
from dataclasses import dataclass, field

DEFAULT_N = 5

_WORD = re.compile(r"[^\W_]+")
_QUOTED = re.compile(r'"([^"]+)"|“([^”]+)”|«([^»]+)»')


def words(text):
    """Lower-case words with punctuation and apostrophes removed."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("'", "").replace("’", "")
    return _WORD.findall(text)


@dataclass
class Report:
    copied: list = field(default_factory=list)
    unsourced_quotes: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.copied and not self.unsourced_quotes


class QuoteGuard:
    def __init__(self, source_text, names=(), n=DEFAULT_N):
        if n < 2:
            raise ValueError("n must be at least 2")
        self.n = n
        # Longest first, so a long name wins over a shorter one inside it.
        self._names = sorted((w for w in map(words, names) if w), key=len, reverse=True)
        source = self._tokens(source_text)
        if len(source) < n:
            # An empty or unreadable source would pass every draft.
            raise ValueError("source text is too short to check against")
        self._grams = {tuple(source[i : i + n]) for i in range(len(source) - n + 1)}

    def _tokens(self, text):
        """Words of the text, with each listed name joined into one token."""
        found, tokens, i = words(text), [], 0
        while i < len(found):
            for name in self._names:
                if found[i : i + len(name)] == name:
                    tokens.append(" ".join(name))
                    i += len(name)
                    break
            else:
                tokens.append(found[i])
                i += 1
        return tokens

    def check(self, draft, thread=""):
        return Report(self._copied(draft), self._unsourced_quotes(draft, thread))

    def _copied(self, draft):
        tokens = self._tokens(draft)
        runs = []  # [start, end) spans of the draft, overlapping ones merged
        for i in range(len(tokens) - self.n + 1):
            if tuple(tokens[i : i + self.n]) not in self._grams:
                continue
            if runs and i <= runs[-1][1]:
                runs[-1][1] = i + self.n
            else:
                runs.append([i, i + self.n])
        return [" ".join(tokens[start:end]) for start, end in runs]

    def _unsourced_quotes(self, draft, thread):
        """Quoted passages of two words or more that the thread never said."""
        said = f" {' '.join(words(thread))} "
        bad = []
        for match in _QUOTED.finditer(draft):
            quoted = next(group for group in match.groups() if group is not None)
            found = words(quoted)
            if len(found) >= 2 and f" {' '.join(found)} " not in said:
                bad.append(quoted.strip())
        return bad


def _read(path):
    with open(path, encoding="utf-8-sig") as handle:
        return handle.read()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="plain-text copy of the book")
    parser.add_argument("draft", help="draft reply to check")
    parser.add_argument("--thread", help="the forum thread being answered")
    parser.add_argument("--names", help="names that count as one word, one per line")
    args = parser.parse_args(argv)

    names = []
    if args.names:
        names = [line for line in _read(args.names).splitlines() if not line.startswith("#")]
    guard = QuoteGuard(_read(args.source), names)
    report = guard.check(_read(args.draft), _read(args.thread) if args.thread else "")

    for phrase in report.copied:
        print(f"COPIED: {phrase}")
    for quote in report.unsourced_quotes:
        print(f"QUOTE NOT IN THREAD: {quote}")
    print("PASS" if report.ok else "REJECTED")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
