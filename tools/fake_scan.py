"""Make a fake paperback scan from invented text, then score the OCR against it.

    python3 tools/fake_scan.py make DIR          writes truth.txt, clean.pdf, rough.pdf
    python3 tools/fake_scan.py score truth.txt book.txt

`make` needs Pillow and the Liberation Serif font.
"""

import difflib
import pathlib
import random
import re
import sys

FONT = "/usr/share/fonts/liberation-serif-fonts/LiberationSerif-Regular.ttf"
WIDTH, HEIGHT, MARGIN, SIZE, LEADING = 1260, 2070, 105, 40, 48  # 4.2 x 6.9 in at 300 dpi

NAMES = ["Marlowe Quint", "Ada Fenwick", "Captain Ostrander", "the Harbour Guild", "Brother Ambrose",
         "Inspector Villiers", "Tobiah Crane", "the Lantern Society", "Mrs. Pettigrew", "young Ferris"]
ACTS = ["examined", "quietly pocketed", "denounced", "misremembered", "photographed", "traded away",
        "refused to discuss", "buried", "catalogued", "rowed out to find"]
THINGS = ["a well-known forgery", "the brass astrolabe", "seventeen unsigned letters", "the tide tables",
          "a half-eaten ledger", "the lighthouse keeper's diary", "an extraordinarily ugly clock",
          "the municipal waterworks", "a map of the northern shallows", "the second-hand submarine"]
PLACES = ["in the cellar", "at a quarter past eleven", "beneath the customs house", "during the regatta",
          "without the slightest explanation", "in 1887", "on the fourth of October", "behind closed shutters"]
SPEECH = ["Nobody reads the minutes,", "That is not my umbrella,", "We were never at the pier,",
          "Count the windows again,", "It was low tide, I swear it,", "You mustn't open the crate,"]


def sentence(rng):
    kind = rng.random()
    if kind < 0.18:
        return f'"{rng.choice(SPEECH)}" said {rng.choice(NAMES)}.'
    text = f"{rng.choice(NAMES)} {rng.choice(ACTS)} {rng.choice(THINGS)} {rng.choice(PLACES)}"
    if kind > 0.8:
        text += f", although {rng.choice(NAMES)} {rng.choice(ACTS)} {rng.choice(THINGS)}"
    return text[0].upper() + text[1:] + rng.choice([".", ".", ".", "?", "!"])


def layout(paragraphs, font, rng):
    """Lines as (text, indented, last-of-paragraph), hyphenating some long words."""
    lines = []
    for paragraph in paragraphs:
        line, indented = "", True
        for word in paragraph.split():
            room = WIDTH - 2 * MARGIN - (50 if indented else 0)
            trial = f"{line} {word}".strip()
            if font.getlength(trial) <= room:
                line = trial
                continue
            cut = len(word) // 2
            head = f"{line} {word[:cut]}-".strip()
            if len(word) >= 8 and word.isalpha() and font.getlength(head) <= room:
                lines.append((head, indented, False))
                line = word[cut:]
            else:
                lines.append((line, indented, False))
                line = word
            indented = False
        lines.append((line, indented, True))
    return lines


def make(folder):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    rng = random.Random(23)
    font = ImageFont.truetype(FONT, SIZE)
    small = ImageFont.truetype(FONT, 32)
    paragraphs = [" ".join(sentence(rng) for _ in range(rng.randint(1, 7))) for _ in range(130)]
    lines = layout(paragraphs, font, rng)
    per_page = (HEIGHT - 2 * MARGIN - 160) // LEADING
    pages = []
    for start in range(0, len(lines), per_page):
        number = len(pages) + 1
        page = Image.new("L", (WIDTH, HEIGHT), 255)
        draw = ImageDraw.Draw(page)
        head = "THE GLASS FERRY" if number % 2 else "PART ONE: THE SHALLOWS"
        draw.text((WIDTH // 2, MARGIN), head, font=small, fill=0, anchor="ma")
        draw.text((WIDTH // 2, HEIGHT - MARGIN), str(number), font=small, fill=0, anchor="md")
        for row, (text, indented, last) in enumerate(lines[start:start + per_page]):
            x, y = MARGIN + (50 if indented else 0), MARGIN + 80 + row * LEADING
            words = text.split()
            if last or len(words) < 2:
                draw.text((x, y), text, font=font, fill=0)
                continue
            gap = (WIDTH - MARGIN - x - sum(font.getlength(w) for w in words)) / (len(words) - 1)
            for word in words:  # justified, as a paperback is
                draw.text((x, y), word, font=font, fill=0)
                x += font.getlength(word) + gap
        pages.append(page)

    def rough(page):
        page = page.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, fillcolor=255)
        page = page.point(lambda v: 60 + v * 150 // 255)  # faded ink on yellowed paper
        page = Image.blend(page, Image.effect_noise(page.size, 40), 0.15)
        return page.filter(ImageFilter.GaussianBlur(0.9))

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "truth.txt").write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8")
    for name, images, quality in (("clean", pages, 95), ("rough", [rough(p) for p in pages], 60)):
        images[0].save(folder / f"{name}.pdf", save_all=True, append_images=images[1:],
                       resolution=300, quality=quality)
    print(f"{len(pages)} pages, {len(paragraphs)} paragraphs")


def score(truth, got):
    # Curly and straight quote marks count as the same.
    read = lambda p: pathlib.Path(p).read_text(encoding="utf-8").translate(
        str.maketrans("“”‘’", "\"\"''"))
    a, b = read(truth).split(), read(got).split()
    wrong, examples = 0, []
    for tag, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            wrong += max(j - i, m - k)
            examples.append(f"  {tag}: {' '.join(a[i:j])!r} -> {' '.join(b[k:m])!r}")
    count = lambda p: len(re.split(r"\n\s*\n", read(p).strip()))
    print(f"words {len(a)}, wrong {wrong} ({100 * wrong / len(a):.2f}%), "
          f"paragraphs {count(truth)} expected / {count(got)} got")
    print("\n".join(examples[:15]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["make"] and len(sys.argv) == 3:
        make(pathlib.Path(sys.argv[2]))
    elif sys.argv[1:2] == ["score"] and len(sys.argv) == 4:
        score(*sys.argv[2:])
    else:
        sys.exit(__doc__)
