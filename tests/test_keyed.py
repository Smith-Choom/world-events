"""The two sources that need a key, on made-up data: what they give, and what the page says when they fail."""
import os
import unittest

from helpers import Internet, fixture, fixture_cloudflare, read, run
from test_page import part, row, status, text
from test_policy import Folder

CLOUDFLARE = "cf-made-up-0123456789abcdef"
CONGRESS = "cg-made-up-fedcba9876543210"
ENV = {"CLOUDFLARE_API_TOKEN": CLOUDFLARE, "CONGRESS_API_KEY": CONGRESS}
CANNOT = "We cannot check Congress right now."


def note(number, start, cause, places=(), end=None, kind="NATIONWIDE"):
    return dict(fixture_cloudflare(), id=str(number), startDate=start, endDate=end, locations=list(places),
                scope=None, linkedUrl="https://example.org/%d" % number, asns=[], asnsDetails=[],
                outage={"outageCause": cause, "outageType": kind})


def leaks(folder, logged):
    """Any eight characters of either key, in the log or in any file written."""
    text_ = "\n".join(logged)
    for root, _, names in os.walk(folder):
        for name in names:
            with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                text_ += f.read()
    return [key for key in (CLOUDFLARE, CONGRESS) for i in range(len(key) - 7) if key[i:i + 8] in text_]


class Cloudflare(Folder):
    def only(self, *notes):
        internet = Internet()
        internet.netblocks, internet.ioda, internet.cloudflare = [], [], list(notes)
        data = run(self.folder, internet, env=ENV)
        return [e for e in data["events"] if e["kind"] == "outage"], read(self.folder, "index.html")

    def test_no_place_means_no_marker_and_no_invented_place(self):
        events, page = self.only(note(1, "2026-12-22T10:00:00Z", "UNKNOWN"),
                                 note(2, "2026-12-22T10:00:00Z", "SOFTWARE"))
        self.assertEqual([e["places"] for e in events], [[], []])  # and the two are not merged
        self.assertNotIn('class="pin', page)
        self.assertIn("Place not given", page)
        self.assertIn("The report names no place.", part(page, "outages"))

    def test_an_unknown_cause_is_never_shown_as_a_cause(self):
        events, page = self.only(note(1, "2026-12-22T10:00:00Z", "UNKNOWN", ["PY"]))
        self.assertIsNone(events[0]["cause"])
        self.assertIn("We have found no reported cause yet.", part(page, "outages"))
        self.assertNotIn("Unknown", part(page, "outages"))

    def test_an_ended_one_is_not_going_on_and_an_old_one_is_left_out(self):
        events, page = self.only(note(1, "2026-12-21T10:00:00Z", "WEATHER", ["PY"], "2026-12-21T12:00:00Z"),
                                 note(2, "2026-12-03T10:00:00Z", "POWER_OUTAGE", ["PF"], "2026-12-03T12:00:00Z"))
        self.assertEqual([e["places"][0]["country"] for e in events], ["PY"])
        self.assertIn("It ended on Dec 21", status(page))
        self.assertNotIn("It was still going when we last checked.", text(page))
        self.assertIn("Cloudflare Radar lists it as: “Weather”", part(page, "outages"))

    def test_the_licence_is_credited(self):
        _, page = self.only(note(1, "2026-12-22T10:00:00Z", "WEATHER", ["PY"]))
        self.assertIn("https://creativecommons.org/licenses/by-nc/4.0/", page)
        self.assertIn("CC BY-NC 4.0", part(page, "about"))


class CongressSentence(Folder):
    def test_it_goes_when_the_source_works_and_returns_when_it_fails(self):
        internet = Internet()
        run(self.folder, internet)
        self.assertIn(CANNOT, row(read(self.folder, "index.html"), "washington"))
        run(self.folder, internet, "2026-12-23T17:30:00Z", env=ENV)
        self.assertNotIn(CANNOT, read(self.folder, "index.html"))
        internet.broken = {"congress": "403"}
        run(self.folder, internet, "2026-12-23T18:00:00Z", env=ENV)
        self.assertIn(CANNOT, row(read(self.folder, "index.html"), "washington"))


class WrongKey(Folder):
    def test_the_run_goes_on_says_so_and_shows_no_part_of_the_key(self):
        logged = []
        internet = Internet()
        run(self.folder, internet, env=ENV, log=logged.append)
        internet.broken = {"cloudflare": "403", "congress": "403"}
        run(self.folder, internet, "2026-12-25T17:00:00Z", env=ENV, log=logged.append)
        page = read(self.folder, "index.html")
        about = part(page, "about")
        self.assertEqual(about.count("Has not answered since Dec 23 at 12:00 PM Eastern."), 2)
        self.assertIn("Congress.gov has not answered since Dec 23 at 12:00 PM Eastern", text(page))
        self.assertIn("cloudflare: FAILED", "\n".join(logged))
        self.assertIn("congress: FAILED", "\n".join(logged))
        self.assertEqual(leaks(self.folder, logged), [])

    def test_wrong_from_the_start(self):
        logged = []
        internet = Internet()
        internet.broken = {"cloudflare": "403", "congress": "403"}
        run(self.folder, internet, env=ENV, log=logged.append)
        page = read(self.folder, "index.html")
        self.assertEqual(part(page, "about").count("Has not answered yet."), 2)
        self.assertEqual(leaks(self.folder, logged), [])


class Overridden(Folder):
    """A vetoed security bill scores 30 and stays one alert when the veto is overridden. Made-up data only."""

    def bill(self, internet, day, words_, now):
        internet.congress = fixture("congress.json")
        for b in internet.congress["bills"]:
            if b["number"] == "1744":
                b["latestAction"] = {"actionDate": day, "text": words_}
        data = run(self.folder, internet, now, env=ENV)
        (event,) = [e for e in data["events"] if e["kind"] == "congress"]
        return event, read(self.folder, "index.html")

    def test_vetoed_then_overridden_then_law(self):
        internet = Internet()
        vetoed, page = self.bill(internet, "2026-12-19", "Vetoed by President.", "2026-12-20T17:00:00Z")
        self.assertIn("Was vetoed by the President, Dec 19.", part(page, "washington"))
        passed, page = self.bill(internet, "2026-12-21", "Passed Senate over veto by Yea-Nay Vote. 81 - 13.",
                                 "2026-12-21T17:00:00Z")
        self.assertEqual((passed["id"], passed["bill"]["status"], passed["score"]["base"]),
                         (vetoed["id"], "override_passed", 30))
        self.assertIn("Passed one chamber over the veto, Dec 21.", part(page, "washington"))
        law, page = self.bill(internet, "2026-12-22", "Became Public Law No: 119-99.", "2026-12-22T17:00:00Z")
        self.assertEqual((law["id"], law["bill"]["status"], law["score"]["base"]), (vetoed["id"], "law", 30))
        self.assertIn("Became law, Dec 22.", part(page, "washington"))


if __name__ == "__main__":
    unittest.main()
