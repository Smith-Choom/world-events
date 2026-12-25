"""Headlines and quotes in another language: our English beside the original, what the loader takes, what the page says."""
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from test_big import example, only as hosts
from test_large import QUIET, T, built, entry, page, data_with
from world_events import render, words
from world_events.big import listed, run as rounds

ES = "Madeup admite un intento de ciberataque"
EN = "Madeup admits an attempted cyberattack"
SAID, SAID_EN = "Detectamos una amenaza.", "We detected a threat."

def spanish(english=True, **values):
    one = entry(**values)
    one["sources"][0].update(headline=ES, language="es")
    one["quotes"] = [{"text": SAID, "who": "Madeup", "side": "victim", "link": one["sources"][0]["link"], "language": "es"}]
    if english:
        one["sources"][0]["english"], one["quotes"][0]["english"] = EN, SAID_EN
    return one


class Loader(unittest.TestCase):
    def one(self, spot="sources", **fields):
        data = example()
        data["entries"][0][spot][0].update(fields)
        try:
            listed.check(data["entries"][0], T)
            return True
        except listed.Bad:
            return False

    def test_what_is_taken_and_refused(self):
        for spot, most in (("sources", 300), ("quotes", 600)):
            self.assertTrue(self.one(spot))
            self.assertTrue(self.one(spot, language="es"))
            self.assertTrue(self.one(spot, language="en"))
            self.assertTrue(self.one(spot, language="es", english=EN))
            for bad in ({"english": EN}, {"language": "en", "english": EN}, {"language": "xx"}, {"language": "Spanish"}, {"language": None},
                        {"language": ["es"]}, {"language": "es", "english": ""}, {"language": "es", "english": None},
                        {"language": "es", "english": "<b>x</b>"}, {"language": "es", "english": "a\nb"},
                        {"language": "es", "english": "a\u202eb"}, {"language": "es", "english": " a"},
                        {"language": "es", "english": "x" * (most + 1)}, {"language": "es", "note": "x"}):
                self.assertFalse(self.one(spot, **bad), bad)
        same = example()["entries"][0]["sources"][0]["headline"]
        self.assertFalse(self.one(language="es", english=same.upper()))
        self.assertFalse(self.one(headline="Corto", language="es", english="x" * 61))

    def test_the_translation_goes_with_its_own_headline(self):
        """The first source refuses: the next headline leads, with its own English or with none."""
        one = spanish()
        one["sources"].append({"outlet": "Other Times", "headline": "Madeup says it was attacked", "link": "https://other.example.org/2",
                               "date": "2026-12-22"})
        event = listed.join([], listed.load(self.file(one), T, QUIET, hosts({"other.example.org"}))[0], T, ("cyber",))[0]
        self.assertEqual((event["title"], "english" in event, "language" in event), ("Madeup says it was attacked", False, False))
        event = listed.join([], listed.load(self.file(one), T, QUIET)[0], T, ("cyber",))[0]
        self.assertEqual((event["title"], event["english"], event["language"]), (ES, EN, "es"))
        with mock.patch.object(rounds, "refuses", lambda link: "news.example.com" in link):
            shown = rounds._shown(event, QUIET)
        self.assertEqual((shown["title"], "english" in shown), ("Madeup says it was attacked", False))

    def file(self, *entries):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "e.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "searched_at": None, "entries": list(entries)}, f)
        return path


class OnThePage(unittest.TestCase):
    ORIGINAL = '<span lang="es">%s</span>'

    def test_top_line(self):
        head = page(spanish(), data=built("2026-12-22")).split('class="status"')[1].split("</div>")[0]
        self.assertIn(EN, head.split("</h1>")[0])
        self.assertNotIn("“", head.split("</h1>")[0])  # quotation marks are for the publisher's words
        self.assertIn("Our translation. In Spanish: “%s”" % (self.ORIGINAL % ES), head)

    def test_closed_list_and_opened(self):
        text = page(spanish(), entry(2))
        one = next(x for x in text.split('<details class="item dip big"')[1:] if EN in x.split("</summary>")[0])
        head, body = one.split("</summary>", 1)
        self.assertEqual(re.search("<h3[^>]*>(.*?)</h3>", head).group(1), EN)
        self.assertIn("In Spanish: “%s”" % (self.ORIGINAL % ES), head)
        self.assertIn("“%s” " % (self.ORIGINAL % SAID), body)
        self.assertIn("In English (our translation): " + SAID_EN, body)
        self.assertLess(body.index(SAID), body.index(SAID_EN))
        self.assertIn("The Spanish headline is the publisher’s own, word for word. The English is ours.", body)

    def test_alone_and_in_the_full_list(self):
        text = page(spanish())
        self.assertIn("<h3>%s</h3><p class=\"soft\">Our translation." % EN, text)
        self.assertIn("<strong>%s</strong><span>Our translation." % EN, text)

    def test_row_and_the_maps_list(self):
        """The row of a topic that does not lead, and the list one marker opens for several countries."""
        war = spanish(number=3, area="military", place="Peru")
        text = page(war, data=built("2026-12-22"))
        self.assertIn("Example Times, in our translation: %s. In Spanish: “%s”. " % (EN, self.ORIGINAL % ES), text)
        text = page(spanish(place="Peru"), entry(2, place="Venezuela"))
        self.assertIn('>%s</a><span class="soft">Our translation. In Spanish: “' % EN, text)

    def test_without_our_english_it_says_so(self):
        text = page(spanish(english=False), entry(2), data=built("2026-12-22"))
        self.assertIn("The headline is in Spanish.", text)
        self.assertIn("The quote is in Spanish.", text)
        self.assertNotIn("ur translation", text)
        self.assertIn('aria-label="Ohio, US: a headline in Spanish"', page(spanish(english=False)))

    def test_every_original_carries_its_language(self):
        """Wherever the Spanish words stand, they are marked, except where a name can hold only one language."""
        for texts in (page(spanish()), page(spanish(), entry(2)), page(spanish(english=False)),
                      page(spanish(), data=built("2026-12-24"))):
            for words_ in (ES, SAID):
                self.assertEqual(texts.count(words_), texts.count(self.ORIGINAL % words_) + self.guess_box(texts, words_))
            for label in re.findall('aria-label="([^"]*)"', texts):
                self.assertNotIn(ES, label)
            for marked in re.findall(r'<span lang="[a-z]+"[^>]*>(.*?)</span>', texts):
                self.assertNotIn(marked, (EN, SAID_EN))

    @staticmethod
    def guess_box(text, words_):
        return sum(box.count(words_) for box in re.findall(r'<div class="guess".*?</div></details></div>', text, re.S))

    def test_right_to_left(self):
        one = spanish()
        one["sources"][0].update(headline="هجوم إلكتروني على الشركة", language="ar")
        self.assertIn('<span lang="ar" dir="rtl">', page(one))

    def test_hostile_english_stays_text(self):
        one = spanish()
        data = data_with(one)
        data["big"]["events"][0]["english"] = "<script>alert(1)</script>"
        self.assertNotIn("<script>alert(1)", render.page(data))

    def test_an_english_entry_is_as_before(self):
        marked = entry()
        marked["sources"][0]["language"] = "en"
        self.assertEqual(page(marked), page(entry()))
        self.assertNotIn(" lang=", page(entry()).split("<body", 1)[1])

    def test_every_language_has_a_name(self):
        for code, name in listed.LANGUAGES.items():
            self.assertRegex(code, "^[a-z]{2}$")
            self.assertTrue(name.istitle())
        self.assertNotIn("en", listed.LANGUAGES)
        self.assertLessEqual(set(listed.RIGHT_TO_LEFT), set(listed.LANGUAGES))
        self.assertIn("our translation", words.T["big.ours.quote"])


if __name__ == "__main__":
    unittest.main()
