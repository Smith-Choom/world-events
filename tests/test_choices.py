"""The owner's content choices of 2026-12-23."""
import unittest

from helpers import Internet, fixture, read, run
from test_policy import ENV, Folder

from world_events import match
from world_events.sources import congress

NOW = match.parse_time("2026-12-23T17:00:00Z")
LEFT_OUT = ["DoW Awards Tucson Unified School District $41 million grant for Davis-Monthan AFB school",
            "FRCE Workforce Unites to Support Toys for Tots",
            "CSAF’s Holiday Message to the Force",
            "AF Week in Photos"]


def military(headlines):
    return match.military([{"headline": h, "link": "https://x.example/%d" % n, "outlet": "US Navy",
                            "time": "2026-12-22T10:00:00Z"} for n, h in enumerate(headlines)], NOW)


class CommunityNews(Folder):
    def test_exactly_these_of_the_saved_headlines_are_community_items(self):
        saved = fixture("military_headlines.json")
        self.assertEqual(len(saved), 36)
        self.assertEqual(sorted(i["headline"] for i in military(saved) if i["community"]), sorted(LEFT_OUT))

    def test_they_are_counted_and_listed_apart(self):
        internet = Internet()
        internet.feeds["navy"] = internet.feeds["navy"].replace(b"<title>", b"<title>Toys for Tots: ", 2)
        data = run(self.folder, internet)
        left = [i for i in data["military"] if i["community"]]
        self.assertTrue(left)
        page = read(self.folder, "index.html")
        section = page[page.index('<div class="community">'):]
        self.assertIn("%d community item" % len(left), section)
        for item in left:
            self.assertGreater(page.index(item["link"]), page.index('<div class="community">'))

class Vetoes(Folder):
    def bill(self, day, text, internet, now):
        internet.congress = fixture("congress.json")
        for b in internet.congress["bills"]:
            if b["number"] == "1744":
                b["latestAction"] = {"actionDate": day, "text": text}
        data = run(self.folder, internet, now, env=ENV)
        return [e for e in data["events"] if e["kind"] == "congress"]

    def test_the_real_wordings(self):
        for kind, text, expected in (
                ("S", "Vetoed by President.", "vetoed"),
                ("S", "Veto message received in Senate. Ordered held at the desk.", "vetoed"),
                ("HR", "Veto message received in Senate. Ordered held at the desk.", "vetoed"),
                ("SJRES", "Failed of passage in Senate over veto by Yea-Nay Vote. 53 - 45.", "override_failed"),
                ("HJRES", "Failed of passage in House over veto On passage, the objections ...", "override_failed"),
                ("HR", "Passed Senate over veto by Yea-Nay Vote. 81 - 13.", "override_passed"),
                ("HR", "Became Public Law No: 116-283.", "law")):
            self.assertEqual(congress.status(kind, text), expected, text)

    def test_one_alert_that_changes_status(self):
        internet = Internet()
        (first,) = self.bill("2026-12-19", "Vetoed by President.", internet, "2026-12-20T17:00:00Z")
        self.assertEqual(first["title"], "PORCUPINE Act (S. 1744) vetoed by the President")
        self.assertEqual(first["score"]["base"], 30)
        self.assertIn("Vetoed by President.", first["facts"][0])
        (noted,) = self.bill("2026-12-20", "The Chair directed the Clerk to notify the Senate.", internet,
                             "2026-12-21T17:00:00Z")
        self.assertEqual(noted["title"], first["title"])
        (later,) = self.bill("2026-12-22", "Failed of passage in Senate over veto by Yea-Nay Vote. 53 - 45.",
                             internet, "2026-12-22T17:00:00Z")
        self.assertEqual(later["id"], first["id"])
        self.assertIn("failed to pass the Senate over the veto", later["title"])

class LowAdvisories(unittest.TestCase):
    def test_every_level_change_is_listed_and_nothing_else_gets_under_the_limit(self):
        def document(kind, base):
            return {"id": "%s:%d" % (kind, base), "kind": kind, "base": base, "extras": {},
                    "started": "2026-12-15T00:00:00Z", "listed_from": "2026-12-20T00:00:00Z"}
        found = match.document_events([document("advisory", 5), document("advisory", 10),
                                       document("presidential", 5), document("congress", 15)], NOW)
        self.assertEqual([e["id"] for e in match.best_first(found)], ["advisory:10", "advisory:5"])
        self.assertEqual(match.document_events([document("advisory", 5)], match.parse_time("2026-12-28T00:00:00Z")), [])

class LongerForSecurityDocuments(unittest.TestCase):
    def test_others_keep_seven_days(self):
        def document(name, **extra):
            return dict({"id": name, "kind": "presidential", "base": 30, "extras": {},
                         "started": "2026-12-12T00:00:00Z", "listed_from": "2026-12-15T00:00:00Z"}, **extra)
        found = match.document_events([document("security", list_days=14), document("other")], NOW)
        self.assertEqual([e["id"] for e in found], ["security"])

class FactsApart(Folder):
    def test_a_new_layout_needs_no_sentence_taken_apart(self):
        data = run(self.folder, Internet(), env=ENV)
        events = data["events"] + data["signals"]
        self.assertTrue(all(e["reported_by"] and "started" in e and "ended" in e for e in events))
        flaws = next(e for e in events if e["kind"] == "exploited_flaw")
        self.assertEqual(flaws["count"], len(flaws["flaws"]))
        self.assertTrue(flaws["makers"] and flaws["products"] and flaws["due"])
        for flaw in flaws["flaws"]:
            for key in ("maker", "product", "due", "required_action", "what", "said_by", "link"):
                self.assertTrue(flaw[key], key)
        bill = next(e for e in events if e["kind"] == "congress")["bill"]
        self.assertEqual((bill["code"], bill["status"], bill["action"]), ("S. 1744", "sent", "Presented to President."))
        document = next(e for e in events if e["kind"] == "presidential")["document"]
        self.assertTrue(document["published"])
        outage = next(e for e in events if e["kind"] == "outage" and e["cause"])
        self.assertTrue(outage["cause"]["quote"] and outage["cause"]["link"])


if __name__ == "__main__":
    unittest.main()
