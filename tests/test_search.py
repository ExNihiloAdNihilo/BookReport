"""Search tests on invented text, with a stand-in for the embedding model."""

import tempfile
import unittest
from pathlib import Path

from bookreport.search import QUESTION_PREFIX, Search, alternate


def passage(number, text):
    return {"id": f"p{number:04d}", "section": "CHAPTER I", "text": text}


PASSAGES = [
    passage(1, "Marlowe Quint rowed out to the lighthouse before dawn."),
    passage(2, "Ada Fenwick kept the accounts for the Harbour Guild."),
    passage(3, "A storm took the roof off the customs house."),
]


class FakeModel:
    """One dimension per topic, so a test can say what is close to what."""

    TOPICS = [("lighthouse", "beacon"), ("accounts", "bookkeeper"), ("storm", "gale")]

    def __init__(self):
        self.seen = []

    def __call__(self, model, texts):
        self.seen += texts
        return [[1.0 + sum(word in text.casefold() for word in topic) * 10
                 for topic in self.TOPICS] for text in texts]


class AlternateTests(unittest.TestCase):
    def test_takes_turns(self):
        self.assertEqual(alternate(["a", "b", "c"], ["x", "y", "z"]), list("axbycz"))

    def test_a_shared_item_appears_once(self):
        self.assertEqual(alternate(["a", "b", "c"], ["a", "c", "d"]), list("abcd"))

    def test_one_ranking_may_be_short_or_empty(self):
        self.assertEqual(alternate(["a", "b", "c"], ["x"]), list("axbc"))
        self.assertEqual(alternate(["a", "b"], []), list("ab"))


class SearchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name, "embeddings.db")
        self.model = FakeModel()
        self.search = Search(PASSAGES, self.cache, embed=self.model)

    def test_meaning_finds_a_passage_with_no_words_in_common(self):
        self.assertEqual(self.search.by_keyword("the gale"), [])
        self.assertEqual(self.search.by_meaning("the gale")[0], "p0003")

    def test_keywords_are_stemmed(self):
        self.assertEqual(self.search.by_keyword("rowing"), ["p0001"])

    def test_a_question_of_only_common_words_has_no_keyword_results(self):
        self.assertEqual(self.search.by_keyword("who was it?"), [])

    def test_query_syntax_in_a_question_is_harmless(self):
        self.assertEqual(self.search.by_keyword('Fenwick" AND (NEAR * :'), ["p0002"])

    def test_both_searches_contribute(self):
        hits = self.search.find("Was Fenwick caught in the gale?", n=2)
        self.assertEqual([h.passage["id"] for h in hits], ["p0003", "p0002"])
        self.assertIsNone(hits[0].keyword)
        self.assertEqual(hits[1].keyword, 1)

    def test_no_more_hits_than_passages(self):
        self.assertEqual(len(self.search.find("beacon", n=10)), 3)

    def test_only_the_question_gets_the_instruction(self):
        self.assertEqual(self.model.seen, [p["text"] for p in PASSAGES])
        self.search.by_meaning("beacon")
        self.assertEqual(self.model.seen[-1], QUESTION_PREFIX + "beacon")


class CacheTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name, "embeddings.db")
        Search(PASSAGES, self.cache, embed=FakeModel())

    def test_a_second_run_embeds_nothing(self):
        model = FakeModel()
        Search(PASSAGES, self.cache, embed=model)
        self.assertEqual(model.seen, [])

    def test_only_a_changed_passage_is_embedded_again(self):
        changed = [*PASSAGES[:2], passage(3, "A gale flattened the fish market.")]
        model = FakeModel()
        Search(changed, self.cache, embed=model)
        self.assertEqual(model.seen, ["A gale flattened the fish market."])

    def test_a_stopped_run_keeps_its_finished_batches(self):
        many = [passage(n, f"Invented passage number {n}.") for n in range(100, 140)]
        calls = []

        def stops(model, texts):
            if calls:
                raise KeyboardInterrupt
            calls.append(texts)
            return [[1.0, 0.0]] * len(texts)

        with self.assertRaises(KeyboardInterrupt):
            Search(many, self.cache, embed=stops)
        model = FakeModel()
        Search(many, self.cache, embed=model)
        self.assertEqual(model.seen, [p["text"] for p in many[len(calls[0]):]])


class InputTests(unittest.TestCase):
    def test_no_passages(self):
        with self.assertRaises(ValueError):
            Search([], ":memory:", embed=FakeModel())

    def test_duplicate_ids(self):
        with self.assertRaises(ValueError):
            Search([PASSAGES[0], PASSAGES[0]], ":memory:", embed=FakeModel())


if __name__ == "__main__":
    unittest.main()
