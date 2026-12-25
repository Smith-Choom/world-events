"""Which place a headline names. A wrong place is worse than none."""

import unittest

from world_events import places, worldmap
from world_events.big import entries


def found(sentence):
    return [(p["country"], p["region"]) for p in places.find_places(sentence)]


class Places(unittest.TestCase):
    def check(self, cases):
        for sentence, want in cases.items():
            with self.subTest(sentence):
                self.assertEqual(found(sentence), want)

    def test_every_state_and_two_springfields(self):
        for state in places.US_STATES:
            if state not in ("Washington", "Georgia"):
                self.assertEqual(found("Power cuts in %s today" % state), [("US", state)])
        self.check({"Springfield, Ohio outage": [("US", "Ohio")], "Springfield, Illinois outage": [("US", "Illinois")],
                    "Springfield outage": []})

    def test_every_country_but_the_one_that_is_also_a_state(self):
        for iso, c in places.COUNTRIES.items():
            if c["name"] != "Georgia":
                self.assertIn(iso, [i for i, _ in found("Power cuts in %s today" % c["name"])], c["name"])

    def test_every_capital_listed(self):
        for capital, iso in places.CAPITALS.items():
            self.assertIn(iso, [i for i, _ in found("Blast in %s today" % capital)], capital)

    def test_washington_and_georgia_need_a_clue(self):
        self.check({"Thousands in Washington without power": [], "Washington state storm": [("US", "Washington")],
                    "Georgia votes today": [], "Georgia Power crews respond": [("US", "Georgia")],
                    "Protests in Tbilisi, Georgia": [("GE", "Tbilisi")]})

    def test_a_word_that_only_looks_like_a_place(self):
        self.check({"Tanker hit in Gulf of Oman": [], "USS Delaware returns": [], "Christmas Turkey prices": [],
                    "Michael Jordan sues": [], "Kansas City outage": [], "Flooding in Congo": [],
                    "Reading council hit by cyber attack": [], "Nice attack trial": [], "Mobile outage": [],
                    "Of all the outages": [], "Alberta boy killed near Golden": [], "Attack on US base": []})

    def test_a_town_named_like_a_country_or_capital(self):
        self.check({"Peru, Maine crash": [("US", "Maine")], "Paris, Texas tornado": [("US", "Texas")],
                    "Outage in Ontario, California": [("US", "California")], "Fire in London, Ont.": [],
                    "Palestine, Texas fire": [("US", "Texas")], "Flood in Rome, N.Y.": []})

    def test_a_government_is_not_its_capital(self):
        self.check({"Paris says no": [], "Europe defends Kiev": [("UA", None)], "Blast in Kiev": [("UA", "Kyiv")]})

    def test_other_spellings_and_joined_names(self):
        self.check({"Türkiye quake": [("TR", None)], "Turkiye quake": [("TR", None)], "Blast in Kyiv": [("UA", "Kyiv")],
                    "Democratic Republic of the Congo floods": [("CD", None)], "Crash in Colombia-Xinhua": [("CO", None)],
                    "US-China trade truce": [("CN", None)], "Blackout in Transnistria": [("MD", "Transnistria")],
                    "Clashes in Kashmir": [], "M3.6 quake near SOUTH KOREA": [("KR", None)]})

    def test_netblocks_posts_are_read_as_before(self):
        for sentence, want in {"Internet down in Georgia": ("GE", None), "Footage from Kyiv": ("UA", "Kyiv")}.items():
            self.assertEqual([(p["country"], p["region"]) for p in places.find_places(sentence, netblocks=True)], [want])

    def test_our_spelling_still_has_a_point_on_the_map(self):
        for sentence in ("Blast in Kyiv", "Strikes on Gaza"):
            self.assertIsNotNone(worldmap.point(places.find_places(sentence)[0]), sentence)

    def test_a_large_event_is_placed_by_the_spelling_it_used(self):
        where, _ = entries._places([{"headline": "Dozens dead after flood in Turkiye"}])
        self.assertEqual([p["country"] for p in where], ["TR"])


if __name__ == "__main__":
    unittest.main()
