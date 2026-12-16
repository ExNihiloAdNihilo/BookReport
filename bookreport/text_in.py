"""Stage 1: turn scanned PDFs or page images into clean text.

    python3 -m bookreport.text_in OUT_DIR scan1.pdf [scan2.pdf ...]

OUT_DIR gets book.txt, pages.jsonl (text per scanned page, for passage IDs) and
report.txt (pages to look at). OCR results are cached, so a rerun is quick.
"""

import argparse
import collections
import concurrent.futures
import csv
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

DPI = 300
LOW_CONFIDENCE = 80
FEW_WORDS = 20
_END = re.compile(r"""[.!?:]["'”’)]*$""")
_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


def parse_tsv(tsv):
    """Tesseract TSV -> (paragraphs, each a list of lines; word confidences)."""
    paragraphs, confidences, last = [], [], (None, None)
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        if row["level"] != "5" or not text:
            continue
        paragraph = (row["block_num"], row["par_num"])
        if paragraph != last[0]:
            paragraphs.append([text])
        elif row["line_num"] != last[1]:
            paragraphs[-1].append(text)
        else:
            paragraphs[-1][-1] += " " + text
        last = (paragraph, row["line_num"])
        confidences.append(float(row["conf"]))
    return paragraphs, confidences


def _header_key(line):
    return "".join(c for c in line.casefold() if c.isalpha())


def strip_headers(pages):
    """Drop page numbers and repeating running heads from page tops and bottoms."""
    seen = collections.Counter()
    for page in pages:
        if page:
            seen.update({_header_key(page[0][0]), _header_key(page[-1][-1])} - {""})
    enough = max(4, len(pages) * 0.03)

    def is_furniture(line):
        key = _header_key(line)
        if not key:
            return any(c.isdigit() for c in line) and len(line) <= 12
        return len(line) <= 60 and seen[key] >= enough

    cleaned = []
    for page in pages:
        page = [list(paragraph) for paragraph in page]
        for end in (0, -1):
            if page and is_furniture(page[end][end]):
                del page[end][end]
                if not page[end]:
                    del page[end]
        cleaned.append(page)
    return cleaned


def join_lines(lines, vocabulary):
    """One paragraph from its lines, undoing end-of-line hyphenation."""
    text = lines[0]
    for line in lines[1:]:
        head = re.search(r"([^\W\d_]+)-$", text)
        tail = re.match(r"[^\W\d_]+", line)
        if head and tail and line[0].islower():
            whole = (head[1] + tail[0]).casefold()
            hyphened = f"{head[1]}-{tail[0]}".casefold()
            # Keep the hyphen only if the book writes it that way elsewhere.
            keep = hyphened in vocabulary and whole not in vocabulary
            text = (text if keep else text[:-1]) + line
        else:
            text += ("" if text.endswith(("-", "—")) else " ") + line
    return text


def clean(pages):
    """Raw pages (paragraphs of lines) -> (text per page, whole text, page starts).

    A page start is the number of words of the whole text before that page.
    """
    pages = strip_headers(pages)
    # A line's last word may be half a word, so it does not count.
    vocabulary = {
        word.casefold()
        for page in pages for paragraph in page for line in paragraph
        for word in _WORD.findall(line[:-1].rsplit(" ", 1)[0] if line.endswith("-") else line)
    }
    per_page = [[join_lines(p, vocabulary) for p in page] for page in pages]
    book, breaks = [], []  # breaks: where each page begins, as (paragraph, line)
    for page in pages:
        breaks.append(None)
        for number, paragraph in enumerate(page):
            # A sentence running over the page break stays one paragraph.
            if number == 0 and book and not _END.search(book[-1][-1]):
                breaks[-1] = (len(book) - 1, len(book[-1]))
                book[-1].extend(paragraph)
            else:
                if number == 0:
                    breaks[-1] = (len(book), 0)
                book.append(list(paragraph))
    joined = [join_lines(p, vocabulary) for p in book]
    before = [0]
    for text in joined:
        before.append(before[-1] + len(text.split()))
    starts = []
    for place in breaks:
        if place is None:  # an empty page starts where the previous one ended
            starts.append(None)
            continue
        paragraph, line = place
        inside = len(join_lines(book[paragraph][:line], vocabulary).split()) if line else 0
        starts.append(before[paragraph] + inside)
    for number in reversed(range(len(starts))):
        if starts[number] is None:
            starts[number] = starts[number + 1] if number + 1 < len(starts) else before[-1]
    return ["\n\n".join(page) for page in per_page], "\n\n".join(joined) + "\n", starts


def render(source, folder):
    """Page images for one input file, in order."""
    if source.suffix.lower() != ".pdf":
        return [source]
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png",
                    str(source.resolve()), str(folder / "p")], check=True)
    return sorted(folder.glob("p-*.png"), key=lambda p: int(p.stem.split("-")[-1]))


def ocr(image, cache):
    saved = cache / (hashlib.sha256(image.read_bytes()).hexdigest() + ".tsv")
    if not saved.exists():
        done = subprocess.run(
            ["tesseract", str(image.resolve()), "stdout", "-l", "eng", "--dpi", str(DPI), "tsv"],
            check=True, capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        part = saved.with_suffix(".part")
        part.write_bytes(done.stdout)
        part.rename(saved)
    return parse_tsv(saved.read_text(encoding="utf-8"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("inputs", type=pathlib.Path, nargs="+", help="PDFs or page images, in book order")
    args = parser.parse_args(argv)
    missing = [tool for tool in ("tesseract", "pdftoppm") if not shutil.which(tool)]
    if missing:
        sys.exit("not installed: " + ", ".join(missing))

    cache = args.out / "ocr"
    cache.mkdir(parents=True, exist_ok=True)
    images, origin = [], []
    for number, source in enumerate(args.inputs, 1):
        for page, image in enumerate(render(source, args.out / "images" / str(number)), 1):
            images.append(image)
            origin.append((source.name, page))
    if not images:
        sys.exit("no pages found")

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda image: ocr(image, cache), images))
    texts, whole, starts = clean([paragraphs for paragraphs, _ in results])

    (args.out / "book.txt").write_text(whole, encoding="utf-8")
    flagged = []
    with open(args.out / "pages.jsonl", "w", encoding="utf-8") as handle:
        for scan, ((source, page), text, (_, found)) in enumerate(zip(origin, texts, results), 1):
            mean = sum(found) / len(found) if found else 0.0
            record = {"scan": scan, "file": source, "page": page,
                      "confidence": round(mean, 1), "start_word": starts[scan - 1], "text": text}
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            if mean < LOW_CONFIDENCE or len(found) < FEW_WORDS:
                flagged.append(f"{source} page {page}: confidence {mean:.0f}, {len(found)} words")
    summary = f"{len(images)} pages, {len(flagged)} to look at\n" + "".join(f"{f}\n" for f in flagged)
    (args.out / "report.txt").write_text(summary, encoding="utf-8")
    print(summary, end="")


if __name__ == "__main__":
    main()
