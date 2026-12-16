"""Splitting tests on invented text."""

import unittest

from bookreport.passages import add_pages, split


def paragraph(word, count):
    return " ".join([word] * (count - 1) + [word + "."])


class PassageTests(unittest.TestCase):
    def test_sections_are_not_crossed(self):
        text = f"CHAPTER I\n\n{paragraph('tide', 30)}\n\nCHAPTER II\n\n{paragraph('fog', 30)}\n"
        passages = split(text, target=100)
        self.assertEqual([p["section"] for p in passages], ["CHAPTER I", "CHAPTER II"])
        self.assertEqual([p["id"] for p in passages], ["p0001", "p0002"])

    def test_part_and_chapter_headings_combine(self):
        passages = split("PART ONE\n\nCHAPTER I\nThe Pier\n\nIt rained.\n")
        self.assertEqual(passages[0]["section"], "PART ONE / CHAPTER I The Pier")

    def test_size_and_tiny_leftover(self):
        text = "\n\n".join([paragraph("a", 70), paragraph("b", 119), paragraph("c", 5)])
        self.assertEqual([p["words"] for p in split(text, target=100)], [70, 124])

    def test_long_paragraph_is_cut_between_sentences(self):
        text = " ".join(paragraph("oar", 10) for _ in range(30))
        passages = split(text, target=100)
        self.assertEqual([p["words"] for p in passages], [100, 100, 100])
        self.assertTrue(all(p["text"].endswith(".") for p in passages))

    def test_nothing_is_lost(self):
        text = "\n\n".join(paragraph(w, 70) for w in "abcdefg")
        joined = " ".join(p["text"] for p in split(text, target=100))
        self.assertEqual(joined.split(), text.split())

    def test_gutenberg_wrapper_is_dropped(self):
        text = "Licence\n*** START OF THE EBOOK ***\nIt rained.\n*** END OF THE EBOOK ***\nTerms\n"
        self.assertEqual([p["text"] for p in split(text)], ["It rained."])

    def test_scan_pages(self):
        passages = split(f"{paragraph('a', 60)}\n\n{paragraph('b', 60)}\n", target=60)
        pages = [{"file": "x.pdf", "page": n, "start_word": s} for n, s in ((1, 0), (2, 50), (3, 100))]
        add_pages(passages, pages)
        self.assertEqual([[e["page"] for e in p["scan_pages"]] for p in passages], [[1, 2], [2, 3]])


if __name__ == "__main__":
    unittest.main()
