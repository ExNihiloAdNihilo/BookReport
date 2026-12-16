"""Stage 2, first step: split clean text into numbered passages.

    python3 -m bookreport.passages TEXT OUT_DIR [--pages pages.jsonl]

Writes OUT_DIR/passages.jsonl: id, section, words, text and, with --pages, the
scanned pages each passage came from. Passages never cross a section heading.
"""

import argparse
import bisect
import json
import pathlib
import re

TARGET = 500
HEADING = r"(?:CHAPTER|Chapter|BOOK|PART|APPENDIX)\b"
_SENTENCE_END = re.compile(r"""(?<=[.!?])["'”’)]*\s+""")


def body(text):
    """The book alone, without a Project Gutenberg header and licence."""
    start = re.search(r"^\*\*\* ?START OF [^\n]*\n", text, re.M)
    end = re.search(r"^\*\*\* ?END OF ", text, re.M)
    return text[start.end() if start else 0:end.start() if end else len(text)]


def _pieces(paragraph, target):
    """A paragraph, cut between sentences if it is far over the target."""
    if len(paragraph.split()) <= target * 3 // 2:
        return [paragraph]
    pieces, current, last = [], [], 0
    cuts = [m.end() for m in _SENTENCE_END.finditer(paragraph)] + [len(paragraph)]
    for cut in cuts:
        sentence = paragraph[last:cut].strip()
        last = cut
        if current and len(" ".join(current + [sentence]).split()) > target:
            pieces.append(" ".join(current))
            current = []
        current.append(sentence)
    return pieces + [" ".join(current)]


def split(text, target=TARGET, heading=HEADING):
    """Passages of about `target` words, in book order."""
    heading = re.compile(heading)
    passages, headings, current = [], [], []
    size = lambda parts: sum(len(part.split()) for _, part in parts)
    offset, fresh = 0, True  # words so far; no body text since the last heading

    def flush():
        if not current:
            return
        section = " / ".join(headings)
        previous = passages[-1] if passages else None
        words = size(current)
        joined = "\n\n".join(part for _, part in current)
        if previous and previous["section"] == section and words < target // 4:
            previous["text"] += "\n\n" + joined  # no tiny leftovers
            previous["words"] += words
        else:
            passages.append({"id": f"p{len(passages) + 1:04d}", "section": section,
                             "words": words, "start_word": current[0][0], "text": joined})
        current.clear()

    # Words are counted over the whole text, so offsets match text_in's page starts.
    start = text.find(body(text))
    offset = len(text[:start].split())
    for paragraph in re.split(r"\n\s*\n", body(text)):
        flat = " ".join(paragraph.split())
        if not flat:
            continue
        if heading.match(flat) and len(flat.split()) <= 12:
            flush()
            headings = (headings[-1:] if fresh else []) + [flat]
            fresh = True
        else:
            fresh = False
            at = offset
            for piece in _pieces(flat, target):
                if current and size(current) + len(piece.split()) > target * 6 // 5:
                    flush()
                current.append((at, piece))
                at += len(piece.split())
        offset += len(flat.split())
    flush()
    return passages


def add_pages(passages, pages):
    """Name the first and last scanned page of each passage."""
    starts = [page["start_word"] for page in pages]
    for passage in passages:
        ends = []
        for word in (passage["start_word"], passage["start_word"] + passage["words"] - 1):
            page = pages[max(bisect.bisect_right(starts, word) - 1, 0)]
            ends.append({"file": page["file"], "page": page["page"]})
        passage["scan_pages"] = ends


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("text", type=pathlib.Path)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--pages", type=pathlib.Path, help="pages.jsonl from text_in")
    parser.add_argument("--words", type=int, default=TARGET)
    parser.add_argument("--heading", default=HEADING, help="pattern a section heading starts with")
    args = parser.parse_args(argv)

    passages = split(args.text.read_text(encoding="utf-8-sig"), args.words, args.heading)
    if args.pages:
        with open(args.pages, encoding="utf-8") as handle:
            add_pages(passages, [json.loads(line) for line in handle])
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "passages.jsonl", "w", encoding="utf-8") as handle:
        for passage in passages:
            handle.write(json.dumps(passage, ensure_ascii=False) + "\n")
    sections = len({p["section"] for p in passages})
    print(f"{len(passages)} passages in {sections} sections, "
          f"{sum(p['words'] for p in passages)} words")


if __name__ == "__main__":
    main()
