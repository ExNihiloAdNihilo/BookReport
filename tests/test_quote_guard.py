"""All sample text here is invented; nothing comes from the book."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from bookreport.quote_guard import QuoteGuard, main

SOURCE = (
    "The purple walrus filed its taxes beneath a quiet moon. "
    "Members of the Society of Seven Lamps don't trust the harbour master."
)
NAMES = ["Society of Seven Lamps"]


class CopiedTextTests(unittest.TestCase):
    def setUp(self):
        self.guard = QuoteGuard(SOURCE, NAMES)

    def test_original_wording_passes(self):
        self.assertTrue(self.guard.check("A walrus doing paperwork at night.").ok)

    def test_five_word_run_is_rejected(self):
        report = self.guard.check("I hear the purple walrus filed its forms.")
        self.assertEqual(report.copied, ["the purple walrus filed its"])

    def test_four_word_run_passes(self):
        self.assertTrue(self.guard.check("Then the purple walrus filed a complaint.").ok)

    def test_case_punctuation_and_apostrophes_are_ignored(self):
        report = self.guard.check("LAMPS DON’T, trust -- the HARBOUR master!")
        self.assertFalse(report.ok)

    def test_long_copy_is_reported_as_one_run(self):
        report = self.guard.check("The purple walrus filed its taxes beneath a quiet moon.")
        self.assertEqual(report.copied, ["the purple walrus filed its taxes beneath a quiet moon"])

    def test_listed_name_counts_as_one_word(self):
        draft = "Ask the Society of Seven Lamps about it."
        self.assertTrue(self.guard.check(draft).ok)
        self.assertFalse(QuoteGuard(SOURCE).check(draft).ok)

    def test_empty_source_is_refused(self):
        with self.assertRaises(ValueError):
            QuoteGuard("")


class QuotationTests(unittest.TestCase):
    def setUp(self):
        self.guard = QuoteGuard(SOURCE, NAMES)

    def test_quoting_the_thread_passes(self):
        report = self.guard.check(
            'You said "parking is a racket" and I agree.',
            thread="Honestly, parking is a racket.",
        )
        self.assertTrue(report.ok)

    def test_quote_the_thread_never_said_is_rejected(self):
        report = self.guard.check("As he put it, “chaos pays rent”.", thread="Hello.")
        self.assertEqual(report.unsourced_quotes, ["chaos pays rent"])

    def test_single_quoted_word_passes(self):
        self.assertTrue(self.guard.check('That "coincidence" again.').ok)


class CommandLineTests(unittest.TestCase):
    def test_exit_code_follows_the_verdict(self):
        with tempfile.TemporaryDirectory() as folder:
            source, draft = Path(folder, "source.txt"), Path(folder, "draft.txt")
            source.write_text(SOURCE, encoding="utf-8")
            for text, expected in (("Something new.", 0), (SOURCE, 1)):
                draft.write_text(text, encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main([str(source), str(draft)]), expected)


if __name__ == "__main__":
    unittest.main()
