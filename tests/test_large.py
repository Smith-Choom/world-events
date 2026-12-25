"""Large attacks on the page: the first screen, the opened entry, the map, and that without one nothing changes."""
import copy
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from helpers import NOW, Internet, at, read, run
from test_page import ALLOWED_TAGS, BAD, Tags, everything, only as page_data, order, flaw, flaws, part, row, state, status
from world_events import big, match, refusing, render
from world_events.big import listed, run as rounds

T = at(NOW)
QUIET = lambda *a: None


def entry(number=1, day="2026-12-22", **values):
    link = "https://news.example.com/%d" % number
    base = {"id": "made-up-%d" % number, "found": "search", "area": "cyber", "date": day, "place": "Ohio",
            "names": ["Madeup %d" % number], "quotes": [], "not_known": ["who"],
            "sources": [{"outlet": "Example Times", "headline": "Madeup %d hit by a cyberattack" % number, "link": link, "date": day}]}
    base.update(values)
    return base


def data_with(*entries, data=None, now=T):
    """The page's data with these entries, through the strict check as in a run."""
    data = data or page_data()
    data.setdefault("guesses", {})
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "e.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "searched_at": None, "entries": list(entries)}, f)
        rounds.add(data, {}, rounds.only_listed(now, QUIET, path), now, QUIET)
    return data


def page(*entries, **kw):
    return render.page(data_with(*entries, **kw))


def built(day, clock="17:00:00"):
    data = page_data()
    data["built_at"] = "%sT%sZ" % (day, clock)
    return data


QUOTES = [{"text": "We shut it down.", "who": "Madeup, in a notice", "side": "victim", "link": "https://news.example.com/1"},
          {"text": "We took it all.", "who": "Example Gang", "side": "attacker", "link": "https://news.example.com/1"}]


class FirstScreen(unittest.TestCase):
    def test_without_an_entry_the_page_is_the_same(self):
        for name in ("busy", "index", "nothing", "source-down", "update", "later-post", "same-event"):
            plain = state(name)
            self.assertEqual(render.page(data_with(data=copy.deepcopy(plain))), render.page(plain), name)
            self.assertNotIn("big", data_with(data=copy.deepcopy(plain)))

    def test_top_line_for_two_days(self):
        for day, clock, there in (("2026-12-22", "17:00:00", True), ("2026-12-23", "17:00:00", True),
                                  ("2026-12-24", "04:59:00", True), ("2026-12-24", "05:01:00", False)):  # midnight Eastern
            said = status(page(entry(), data=built(day, clock)))
            self.assertEqual("“Madeup 1 hit by a cyberattack”" in said, there, (day, clock))
        self.assertIn("Madeup 1", row(page(entry(), data=built("2026-12-24")), "cyber"))

    def test_the_newest_leads_and_says_how_it_got_here(self):
        made = page(entry(1, "2026-12-21"), entry(2, "2026-12-22", found="hand"))
        self.assertIn("“Madeup 2 hit by a cyberattack” Reported", status(made))
        self.assertRegex(made, '<h1><a href="#(b-[0-9a-f]+)" data-open="\\1">“Madeup 2')
        self.assertIn("by Example Times. Chosen by us.", status(made))
        self.assertIn("Cyber attacks and threats New Dec 22", row(made, "cyber"))
        self.assertIn("Also here: 1 more large attack.", row(made, "cyber"))
        self.assertIn("Found by our search, approved by us.", status(page(entry())))

    def test_the_row_does_not_say_the_big_line_again(self):
        first = row(page(entry(), data=built("2026-12-22")), "cyber")
        self.assertIn("The newest is the headline at the top of this page.", first)
        self.assertNotIn("Madeup 1", first)
        later = row(page(entry(), data=built("2026-12-24")), "cyber")
        self.assertIn("Example Times: “Madeup 1 hit by a cyberattack”. Found by our search", later)
        self.assertNotIn("at the top", later)

    def test_a_silent_source_is_still_said(self):
        plain = status(render.page(state("source-down")))
        self.assertIn("NetBlocks has not answered since", plain)
        self.assertIn("NetBlocks has not answered since", status(page(entry(), data=state("source-down"))))

    def test_holes_below_the_attacks(self):
        cyber = part(page(entry(), data=page_data(flaws(flaw()))), "cyber")
        self.assertLess(cyber.index("Madeup 1 hit"), cyber.index("Security holes hackers are using"))
        self.assertIn("Also here: 1 security hole.", row(page(entry(), data=page_data(flaws(flaw()))), "cyber"))

    def test_military_row(self):
        made = page(entry(area="military"), data=page_data(order()))
        self.assertIn("White House, Congress, military New Dec 22 Example Times: “Madeup 1", row(made, "washington"))
        self.assertIn("Madeup 1", part(made, "washington"))
        self.assertNotIn("Madeup 1", status(made) + row(made, "cyber"))


class Several(unittest.TestCase):
    def test_a_closed_list_newest_first(self):
        made = page(entry(1, "2026-12-21"), entry(2, "2026-12-22"), entry(3, area="military"), entry(4, area="military"))
        cyber = part(made, "cyber")
        self.assertIn("2 large attacks, newest first. Choose one to open it.", cyber)
        self.assertIn("2 large military events, newest first.", part(made, "washington"))
        self.assertLess(cyber.index("Madeup 2 hit"), cyber.index("Madeup 1 hit"))
        self.assertEqual(made.count('<details class="item dip big" id="b-'), 4)
        for ident in re.findall('<a href="#(b-[0-9a-f]+)"', made):  # the big line and the map still find their entry
            self.assertIn('id="%s"' % ident, made)

    def test_one_alone_stands_open(self):
        made = page(entry())
        self.assertNotIn("item dip big", made)
        self.assertNotIn("newest first. Choose one", made)


class Opened(unittest.TestCase):
    def test_headline_and_link_without_quotes(self):
        made = part(page(entry()), "cyber")
        self.assertIn("Our search found this story, and we approved it.", made)
        self.assertIn("We chose this story ourselves.", part(page(entry(found="hand")), "cyber"))
        self.assertIn("When It became known on Dec 22.", made)
        self.assertIn("Who did it? Not known yet.", made)
        self.assertIn("How do we know? One source reports it: Example Times. This entry has no confirmation from the victim.", made)
        self.assertNotIn("What the victim says", made)
        self.assertIn('href="https://news.example.com/1"', page(entry()))

    def test_no_two_links_of_an_entry_have_the_same_name(self):
        data = data_with(entry())
        first = data["big"]["events"][0]["reports"][0]
        data["big"]["events"][0]["reports"] = [first, dict(first, link="https://news.example.com/2")]
        made = part(render.page(data), "cyber")
        self.assertIn("Read it at Example Times Read it at Example Times (report 2)", made.replace(" ↗", "").replace(" (opens in a new tab)", ""))

    def test_confirmed_apart_from_claimed(self):
        made = part(page(entry(quotes=QUOTES)), "cyber")
        self.assertRegex(made, "What the victim says “We shut it down.” Said by Madeup, in a notice")
        self.assertRegex(made, "What only the attackers claim “We took it all.” Said by Example Gang")

    def test_hostile_text_stays_text(self):
        data = data_with(entry(quotes=QUOTES), entry(2, area="military"), data=everything())
        for ev in data["big"]["events"]:
            ev.update(title=BAD, publisher=BAD, place_text=BAD, reported_by=[BAD], unknown=[BAD])
            for thing in ev["quotes"] + ev["reports"]:
                thing.update({k: BAD for k in thing if k in ("text", "who", "publisher", "title")}, link="javascript:alert(1)")
        tags = Tags(render.page(data))
        self.assertLessEqual(set(tags.tags), ALLOWED_TAGS | {"h4"})
        self.assertFalse([h for h in tags.hrefs if "javascript" in h])
        self.assertEqual(len(tags.ids), len(set(tags.ids)))
        self.assertFalse({a for a in tags.attributes if a.startswith("on")})

    def test_every_link_inside_leads_somewhere(self):
        tags = Tags(page(entry(), entry(2), entry(3, area="military"), data=everything()))
        self.assertEqual(len(tags.ids), len(set(tags.ids)))
        self.assertLessEqual({h[1:] for h in tags.hrefs if h.startswith("#") and h != "#"} | set(tags.opens), set(tags.ids))

    def test_pins(self):
        """One marker for a country: its name is said first, and it opens the newest attack, which links to them all."""
        made = page(entry(), entry(2))
        self.assertIn(": 2 large cyber attacks. The newest: ", made)
        self.assertEqual(made.count(' large cyber attacks. The newest: '), 1)
        self.assertNotIn("large cyber attacks. The newest", page(entry()))
        self.assertIn("The headlines do not say where.", part(page(entry(place=None)), "cyber"))


class GuessQuote(unittest.TestCase):
    def test_a_country_outside_the_alliances_keeps_its_quoted_words(self):
        data = data_with(entry(place="Bangladesh"))
        made = part(render.page(data), "cyber")
        self.assertIn("It happened outside the United States, its allies", made)
        (guess,) = data["guesses"].values()
        self.assertEqual((guess["step"], guess["rule"]), ("Unlikely", 6))
        self.assertNotIn("“”", made)
        self.assertNotIn("points to", made.split("Could this be part of")[1])

    def test_every_answer_says_only_what_the_words_say(self):
        """Checklist version 4: Russia is named only where the source names it, and an attack alone is no answer."""
        for headline, place, step, words in (
                ("Cyberattack closes Madeup port", "Poland", "Cannot tell", "Example Times speaks of an attack, but the words we read do not name who did it."),
                ("Russian hackers behind cyberattack on Madeup port", "Poland", "Likely", "Example Times points to Russia: “Russian hackers”."),
                ("Officials suspect Russia may be behind cyberattack on Madeup port", "Poland", "Possible", "Example Times only suspects Russia: “"),
                ("Cyberattack closes Madeup port", "Ukraine", "Possible", "Example Times speaks of an attack on Ukraine: “Cyberattack”."),
                ("FBI seized servers of Russian hackers", "Russia", "Likely", "Example Times says the US acted against something Russian: “FBI … seized”.")):
            with self.subTest(headline):
                source = dict(entry()["sources"][0], headline=headline)
                data = data_with(entry(place=place, sources=[source]))
                (guess,) = data["guesses"].values()
                made = part(render.page(data), "cyber")
                self.assertEqual(guess["step"], step)
                self.assertIn(words, made)
                self.assertEqual("“Possible” means that a source only suspects Russia" in made, step == "Possible")
                self.assertNotIn("half the cases", made)


class NotKnown(unittest.TestCase):
    def test_one_sentence(self):
        said = lambda *keys: part(page(entry(not_known=list(keys))), "cyber")
        self.assertIn("What else is not known When it happened and when service returns.", said("who", "when", "back"))
        self.assertIn("What is not known Whether what the attackers say is true.", said("claim"))
        self.assertNotIn("not known", said())
        for key in listed.NOT_KNOWN:  # no key is lost
            self.assertIn("ot known", said(key))


class Claimed(unittest.TestCase):
    """Somebody says they did it and nobody has confirmed it: that stands under "Who did it?", and only there."""
    SAID = "We know of nobody who has confirmed the claim."

    def test_nobody_known_and_no_claim(self):
        made = part(page(entry(not_known=["who", "when"])), "cyber")
        self.assertIn("Who did it? Not known yet. What else is not known When it happened.", made)
        self.assertNotIn("claim", made.split("Our guess")[0])

    def test_nobody_known_and_a_claim(self):
        made = part(page(entry(not_known=["who", "when", "claim"], quotes=[q for q in QUOTES if q["side"] != "attacker"])), "cyber")
        self.assertIn("Who did it? Somebody claims to have done it. %s What else is not known When it happened." % self.SAID, made)
        self.assertNotIn("Not known yet.", made)
        self.assertNotIn("what the attackers say", made)
        self.assertNotIn("What else is not known", part(page(entry(not_known=["who", "claim"])), "cyber"))

    def test_a_name_only_from_a_quote_of_the_attackers(self):
        theirs = [dict(q, who="Example & Gang") for q in QUOTES if q["side"] == "attacker"]
        self.assertTrue(theirs)
        made = page(entry(not_known=["who", "claim"], quotes=theirs))
        self.assertIn("Who did it? Somebody claims to have done it: Example & Gang. %s" % self.SAID, part(made, "cyber"))
        self.assertIn("to have done it: Example &amp; Gang.", made)

    def test_a_claim_about_somebody_the_reports_name(self):
        made = part(page(entry(not_known=["claim"])), "cyber")
        self.assertIn("Who did it? The reports linked below may say. What is not known Whether what the attackers say is true.", made)
        self.assertNotIn(self.SAID, made)


class NoCause(unittest.TestCase):
    def test_each_kind_has_its_own_words(self):
        """An attack: who did it. A military event: only when nobody is known. Never a cause."""
        for area, topic in (("cyber", "cyber"), ("military", "washington")):
            known, unknown = (part(page(entry(area=area, not_known=n)), topic) for n in ([], ["who", "when"]))
            self.assertIn("Who did it? Not known yet.", unknown)
            self.assertNotIn("It is not known who did it", unknown)
            self.assertEqual("Who did it? The reports linked below may say." in known, area == "cyber")
            self.assertEqual("Who did it?" in known, area == "cyber")
            for made in (known, unknown):
                self.assertNotRegex(made.split("Everything on")[0], "(?i)likely cause|what caused it|no explanation|reported cause")


class Refusing(unittest.TestCase):
    def test_domain_and_everything_under_it(self):
        for link in ("https://cnn.com/a", "https://edition.cnn.com/a", "http://WWW.CNN.COM./a", "https://a.b.theguardian.com/"):
            self.assertTrue(refusing.refuses(link), link)
        for link in ("https://notcnn.com/a", "https://cnn.com.example.org/", "https://news.example.com/cnn.com"):
            self.assertFalse(refusing.refuses(link), link)

    def test_a_broken_file_shows_nobody(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "r.json")
            for content in ("", "{", "[]", '[{"domains": "cnn.com"}]', '[{"domains": [5]}]', '[{"outlet": "x"}]'):
                with open(path, "w") as f:
                    f.write(content)
                self.assertIsNone(refusing.read(path), content)
            self.assertIsNone(refusing.read(path + "x"))
        with mock.patch.object(refusing, "DOMAINS", None):
            self.assertTrue(refusing.refuses("https://news.example.com/"))

    def test_another_outlets_headline_takes_its_place(self):
        cnn = {"outlet": "CNN", "headline": "Madeup 1 attacked, says CNN", "link": "https://www.cnn.com/1", "date": "2026-12-22"}
        made = page(entry(sources=[cnn] + entry()["sources"]))
        self.assertIn("“Madeup 1 hit by a cyberattack”", status(made))
        self.assertNotIn("cnn", made.lower())
        self.assertNotIn("big", data_with(entry(sources=[cnn])))

    def test_related_news(self):
        start = {"started": "2026-12-22T10:00:00Z", "places": [{"country": "IQ", "region": None, "name": "Iraq"}]}
        news = [{"headline": "Iraq internet cut, says %s" % site, "outlet": site, "link": "https://www.%s/1" % site, "country": "IQ",
                 "places": ["Iraq"], "seen": "2026-12-22T10:%02d:00Z" % n}
                for n, site in enumerate(("cnn.com", "one.example", "two.example", "bbc.co.uk"))]
        for articles, earlier in ((news, ()), ([], news), (news[2:], news[:2])):
            self.assertEqual([a["outlet"] for a in match.related(start, articles, earlier)], ["one.example", "two.example", "bbc.co.uk"])
        self.assertEqual(match.related(start, news[:1]), [])


class Twice(unittest.TestCase):
    def test_by_hand_and_by_search_is_one(self):
        other = dict(entry(2)["sources"][0])
        found = entry(2, names=["madeup 1", "x corp"], sources=[other])
        events = data_with(found, entry(found="hand"))["big"]["events"]
        self.assertEqual([(e["id"], e["found_by"], len(e["reports"])) for e in events], [("big:listed:made-up-1", ["hand"], 2)])
        self.assertEqual(len(data_with(entry(), entry(2))["big"]["events"]), 2)
        self.assertEqual(len(data_with(entry(1, "2026-12-14"), entry(2, "2026-12-22", names=["Madeup 1"]))["big"]["events"]), 1)


class Run(unittest.TestCase):
    def test_a_whole_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "e.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "searched_at": None, "entries": [entry()]}, f)
            self.assertEqual((big.LISTED, big.ON), (True, False))
            with mock.patch.object(listed, "FILE", path):
                data = run(folder, Internet())
            self.assertEqual(len(data["big"]["events"]), 1)
            self.assertIn("big:listed:made-up-1", data["guesses"])
            self.assertIn("“Madeup 1 hit by a cyberattack”", status(read(folder, "index.html")))


if __name__ == "__main__":
    unittest.main()
