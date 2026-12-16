"""Card merging and filtering, on invented entries; no model needed."""

import unittest

from bookreport.cards import drop_copies, merge, named_in


def entry(name, *facts, kind="person"):
    return {"name": name, "kind": kind, "facts": list(facts), "themes": ["sea"]}


class CardTests(unittest.TestCase):
    def test_a_short_name_joins_the_long_one(self):
        cards = merge([("p0001", entry("Quint", "Rows at night.")),
                       ("p0002", entry("Mr. Marlowe Quint", "Owns a boat."))])
        self.assertEqual([c["name"] for c in cards], ["Mr. Marlowe Quint"])
        self.assertEqual([f["passage"] for f in cards[0]["facts"]], ["p0001", "p0002"])

    def test_an_ambiguous_short_name_stays_apart(self):
        cards = merge([("p0001", entry("Fenwick", "a")), ("p0001", entry("Ada Fenwick", "b")),
                       ("p0001", entry("Tom Fenwick", "c"))])
        self.assertEqual(len(cards), 3)

    def test_groups_are_not_merged_by_part_of_a_name(self):
        cards = merge([("p0001", entry("Guild", "a", kind="group")),
                       ("p0001", entry("Harbour Guild", "b", kind="group"))])
        self.assertEqual(len(cards), 2)

    def test_a_name_must_be_in_the_passage(self):
        self.assertTrue(named_in("Captain Ostrander", "Then Ostrander's boat sank."))
        self.assertFalse(named_in("The Kraken", "Then the boat sank."))

    def test_copied_wording_is_set_aside(self):
        cards = merge([("p0001", entry("Quint", "He rowed out past the old stone pier.",
                                       "Quint is a keen rower."))])
        removed = drop_copies(cards, "At dawn he rowed out past the old stone pier alone.")
        self.assertEqual(len(removed), 1)
        self.assertEqual([f["text"] for f in cards[0]["facts"]], ["Quint is a keen rower."])


if __name__ == "__main__":
    unittest.main()
