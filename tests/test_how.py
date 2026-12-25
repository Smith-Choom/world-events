"""The page "How to read this page": it explains the words the real page uses, and quotes the real entry."""
import html
import os
import re
import tempfile
import unittest

from test_large import entry, page
from test_page import Tags, state, text
from world_events import checklist, render, words
from world_events.big import listed

with open(os.path.join(render.WEB, "how.html"), encoding="utf-8") as f:
    HOW = f.read()
QUOTE = {"text": "Contained.", "who": "a spokesperson", "side": "victim", "link": "https://news.example.com/1"}


class How(unittest.TestCase):
    def test_every_label_it_explains_is_on_the_page(self):
        labels = [text(b) for b in re.findall(r"<dt><b>(.*?)</b>", HOW)]
        self.assertGreater(len(labels), 5)
        made = text(page(entry(quotes=[QUOTE], not_known=["who", "when", "claim"])))
        for label in labels:
            self.assertIn(label, made)
        for said in ("Somebody claims to have done it. We know of nobody who has confirmed the claim.", "What else is not known When it happened."):
            self.assertIn(said, made)
            self.assertIn(said, text(HOW))

    def test_the_words_about_our_guess_fit_the_live_rules(self):
        """The same cases through the live checklist, so words and rules cannot drift apart."""
        said = lambda words, *countries: checklist.decide({"kind": "outage", "text": words, "countries": countries})["step"]
        self.assertEqual(said("Russian hackers attacked the power grid.", "GB"), "Likely")
        self.assertEqual(said("The FBI seized servers of Russian hackers.", "US"), "Likely")
        self.assertEqual(said("A cyberattack hit the bank. Russian hackers are suspected.", "GB"), "Possible")
        self.assertEqual(said("A cyberattack hit the bank.", "UA"), "Possible")
        self.assertEqual(said("A cyberattack hit the bank.", "GB"), "Cannot tell")
        self.assertIn(said("The storm cut the power.", "GB"), ("Unlikely", "Very unlikely"))
        rules = text(HOW[HOW.index("What our guess can say"):HOW.index("Three words")])
        for words_ in ("A source only suspects Russia, or Ukraine was attacked and nobody is named.",
                       "names Russia as the one who did it", "the US acted against something Russian", "75 past cases"):
            self.assertIn(words_, rules)
        for words_ in ("a source only suspects Russia, or that Ukraine was attacked and nobody is named",
                       "names Russia as the one who did it", "the US acted against something Russian", "75 past cases"):
            self.assertIn(words_, words.T["guess.possible"])

    def test_the_example_is_the_entry_as_we_list_it(self):
        with open(listed.FILE, "rb") as f:
            known = [x for x in listed.parse_json(f.read())["entries"] if x["id"] == "usps-2026-12"]
        said = html.unescape(HOW)
        for x in known:  # it leaves the list one day; the example has its date
            self.assertIn("“%s”" % x["sources"][0]["headline"], said)
            for thing in [q["text"] for q in x["quotes"]] + [s["link"] for s in x["sources"]]:
                self.assertIn(thing, said)

    def test_the_score_leads_to_the_newer_test(self):
        self.assertIn("75 past cases", words.T["score.now"])
        self.assertIn('id="guess"', HOW)

    def test_it_is_written_beside_the_page_and_linked(self):
        with tempfile.TemporaryDirectory() as folder:
            render.write(folder, state("nothing"))
            self.assertEqual(sorted(os.listdir(folder)), ["app.js", "how.html", "index.html", "lettering-license.txt", "lettering.woff2", "style.css"])
            with open(os.path.join(folder, "index.html"), encoding="utf-8") as f:
                self.assertIn('<a href="how.html">How to read this page</a>', f.read())
        tags = Tags(HOW)
        self.assertEqual({h.split("?")[0] for h in tags.hrefs if not h.startswith("https://")}, {"style.css", "./"})
        self.assertFalse({a for a in tags.attributes if a.startswith("on") or a == "style"})


if __name__ == "__main__":
    unittest.main()
