"""Four fixes before going public: claim only what is checked, a company's word on a hole, one entry for one
release, and no invented clock times. Every record here is made up."""
import re
import unittest

from helpers import body, feed, run

from test_usru import HOLE, Folder, Internet

from world_events import words
from world_events.sources import said

CVE = "CVE-2026-145459"
DAY = "Wed, 23 Dec 2026 12:00:00 GMT"
# 2026-12-22 12:00 UTC, the way the Justice Department stamps a release: noon, whatever the hour was.
NOON = "1797940800"
TIED = "A Russian state-sponsored hacking group has exploited %s to read mail." % CVE


def release(title, url, date=NOON, teaser="A hacker working for the Russian government was sentenced."):
    return {"title": title, "date": date, "url": url, "teaser": teaser}


def boxes(page):
    return [part.split("</dl>")[0] for part in page.split('class="guess"')[1:]]


class Nobody(Folder):
    """Fix 1: a sentence about silence may claim only what the code checks."""

    def test_no_sentence_says_that_nobody_has_said_it(self):
        text = "\n".join(words.T.values())
        for claim in ("No government or court we read has", "No government or court has spoken",
                      "nobody has explained", "Nobody we read has"):
            self.assertNotIn(claim, text)

    def test_the_topic_says_what_is_matched_and_how(self):
        self.go(Internet())
        page = self.page()
        self.assertIn("We know of no government or court that has blamed", page)
        self.assertIn("tying a statement to one is done by hand", page)

    def test_a_statement_naming_the_country_of_an_outage_is_pointed_to(self):
        net = Internet()  # the saved outage is in Washington, United States, from December 21
        link = "https://www.justice.gov/opa/pr/made-up-outage"
        net.said["doj"] = body({"results": [release("Russian Charged Over United States Power Grid Attack", link)]})
        data = self.go(net)
        outage = [g for g in data["guesses"].values() if g["kind"] == "outage"][0]
        self.assertEqual([m["link"] for m in outage["maybe"]], [link])
        page = self.page()
        self.assertIn("It may be about this; read it", page)
        self.assertNotIn("We know of no government or court that has blamed", page)
        for box in boxes(page):
            if "It may be about this" in box:
                self.assertNotIn("We know of no", box)

    def test_the_countrys_name_alone_is_not_enough(self):
        for title in ("U.S. Attorney: Russian Sentenced for Cyberattacks on Oil and Gas Infrastructure",
                      "Russian Hacker Sentenced in the United States for Abuse of Power and Fraud"):
            with self.subTest(title):
                net = Internet()
                net.said["doj"] = body({"results": [release(title, "https://www.justice.gov/opa/pr/other")]})
                data = self.go(net)
                self.assertFalse([g for g in data["guesses"].values() if g.get("maybe")])

    def test_an_older_statement_or_a_companys_is_not_pointed_to(self):
        net = Internet()
        net.said["doj"] = body({"results": [release(
            "Russian Charged Over United States Power Grid Attack", "https://www.justice.gov/opa/pr/old", "1797076800")]})
        net.said["eset"] = feed(("Sandworm hits the United States", "https://www.welivesecurity.com/en/x", DAY, "x"))
        data = self.go(net)
        self.assertFalse([g for g in data["guesses"].values() if g.get("maybe")])


class Holes(Folder):
    """Fix 2: line 5 of the checklist comes before line 8."""

    def company(self, text, title="Mail server attacks"):
        net = Internet()
        net.said["microsoft"] = feed((title, "https://www.microsoft.com/security/made-up", DAY, text))
        data = self.go(net)
        return data["guesses"][HOLE]

    def test_a_company_that_ties_the_hole_to_a_state_group_makes_it_likely(self):
        for text in (TIED,
                     "Forest Blizzard has been exploiting %s since November." % CVE,
                     "%s was exploited as a zero-day by the Russia-linked group." % CVE,
                     "We saw %s used in attacks by Sandworm." % CVE):
            with self.subTest(text):
                g = self.company(text)
                self.assertEqual((g["step"], g["rule"]), ("Likely", 5))
        page = self.page()
        self.assertIn("Microsoft says a state’s hackers used %s" % CVE, page)
        self.assertIn("We saw %s used in attacks by Sandworm" % CVE, page)
        self.assertIn('href="https://www.microsoft.com/security/made-up"', page)

    def test_a_passing_or_crowded_mention_stays_at_line_8_and_is_only_linked(self):
        for text in ("Sandworm is busy this year. Administrators should also patch %s." % CVE,
                     "Sandworm previously exploited flaws such as %s." % CVE,
                     "Sandworm has not exploited %s." % CVE,
                     "Sandworm exploited CVE-2026-1111 and %s." % CVE,
                     "Sandworm exploited %s. APT29 did the same." % CVE,
                     "Sandworm exploited %s. Chinese hackers did too." % CVE,
                     "Sandworm exploited %s, as did ransomware gangs." % CVE,
                     "%s is exploited by attackers, and Sandworm is watching." % CVE):
            with self.subTest(text):
                g = self.company("Secret reports. " + text if "Sandworm" not in text else text)
                self.assertNotEqual(g["rule"], 5)
                self.assertNotIn("company", g)
        self.assertIn("Also names one of these holes", self.page())

    def test_two_names_for_one_group_are_one_group(self):
        self.assertIn(CVE, said.ties("Sandworm at work", "Seashell Blizzard exploited %s last week." % CVE))


class Twice(Folder):
    """Fix 3: one thing released on two pages of one department is one entry."""

    OPA = "https://www.justice.gov/opa/pr/made-up-sentence"
    DISTRICT = "https://www.justice.gov/usao-cdca/pr/made-up-sentence"

    def entries(self, first, second):
        net = Internet()
        net.said["doj"] = body({"results": [release(first, self.DISTRICT), release(second, self.OPA)]})
        return [s for s in self.go(net)["usru"]["statements"] if s["who"] == "US Justice Department"]

    def test_the_same_release_twice_is_shown_once_with_both_links(self):
        rows = self.entries("Russian Man Sentenced to Over 8 Years for Laundering Ransom Money",
                            "Russian man sentenced to more than 8 years for laundering ransom money")
        self.assertEqual([(r["link"], r["also"]) for r in rows], [(self.OPA, [self.DISTRICT])])
        self.assertIn('href="%s"' % self.DISTRICT, self.page())

    def test_two_cases_on_one_day_stay_apart(self):
        for first, second in (
                ("Russian Man Sentenced to Over 8 Years for Laundering Ransom Money",
                 "Russian Man Sentenced to Over 5 Years for Laundering Ransom Money"),
                ("Russian National Charged With Hacking Water Systems",
                 "Russian National Charged With Hacking Power Systems")):
            with self.subTest(first):
                self.assertEqual(len(self.entries(first, second)), 2)


class Dates(Folder):
    """Fix 4: a date without a time is shown as a date."""

    def test_a_justice_department_release_shows_no_clock_time(self):
        data = self.go(Internet())
        sides = {s["who"]: s["date_only"] for s in data["usru"]["statements"]}
        self.assertTrue(sides["US Justice Department"])
        self.assertFalse(sides["UK government"])
        heads = re.findall(r"<li><span>([^<]*(?:<[^/][^>]*>[^<]*</[a-z]+>)?[^<]*)</span>", self.page())
        doj = [h for h in heads if "US Justice Department" in h]
        uk = [h for h in heads if "UK government" in h]
        self.assertTrue(doj and uk)
        self.assertFalse([h for h in doj if re.search(r"\d:\d\d [AP]M", h)], doj)
        self.assertTrue([h for h in uk if re.search(r"\d:\d\d [AP]M", h)], uk)


if __name__ == "__main__":
    unittest.main()
