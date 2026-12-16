"""Cleanup tests on invented text; no OCR needed."""

import unittest

from bookreport.text_in import clean, join_lines, parse_tsv, strip_headers


class TextInTest(unittest.TestCase):
    def test_tsv_becomes_paragraphs_and_lines(self):
        head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        row = lambda par, line, text: f"5\t1\t1\t{par}\t{line}\t1\t0\t0\t1\t1\t90\t{text}\n"
        tsv = head + row(1, 1, "The") + row(1, 1, '"cat') + row(1, 2, "sat.") + row(2, 1, "Next.")
        paragraphs, confidences = parse_tsv(tsv)
        self.assertEqual(paragraphs, [['The "cat', "sat."], ["Next."]])
        self.assertEqual(len(confidences), 4)

    def test_running_heads_and_page_numbers_go(self):
        pages = [[[f"{n} THE LONG WALK"], [f"Body {word}."], [str(n)]]
                 for n, word in enumerate(["one", "two", "three", "four", "five"], 1)]
        self.assertEqual(strip_headers(pages)[2], [["Body three."]])

    def test_a_first_line_seen_once_stays(self):
        pages = [[["Morning came."]], [["Night fell."]]]
        self.assertEqual(strip_headers(pages), pages)

    def test_hyphenation(self):
        self.assertEqual(join_lines(["a light-", "house"], set()), "a lighthouse")
        self.assertEqual(join_lines(["so well-", "known"], {"well-known"}), "so well-known")

    def test_sentence_across_pages_is_one_paragraph(self):
        texts, whole, starts = clean([[["The ferry left the har-"]], [["bour at noon."], ["It rained."]]])
        self.assertEqual(whole, "The ferry left the harbour at noon.\n\nIt rained.\n")
        self.assertEqual(len(texts), 2)
        # The split word counts to the page it began on.
        self.assertEqual(starts, [0, 5])


if __name__ == "__main__":
    unittest.main()
