"""CISA, State, Federal Register, Congress and the military feeds, on trimmed real records."""
import copy
import json
import tempfile
import unittest

from helpers import NEW, Ctx, FEEDS, Internet, at, fixture, raw, read, run
from world_events import match, state as memory
from world_events.sources import SourceError, advisories, cisa, congress, feeds, fedreg

KEY = "congress-SECRET-5e8a41"
ENV = {"CONGRESS_API_KEY": KEY}
HOSTILE = '<script>alert(1)</script> <img src=x onerror=alert(2)> \u202egnp.exe\u202c "quoted" javascript:alert(3)'
LATER = "2026-12-24T17:30:00Z"  # past every new source's limit


def status(data):
    return {s["name"]: s for s in data["sources"]}


def of_kind(data, kind):
    return [e for e in data["events"] if e["kind"] == kind]


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name


class Flaws(Folder):
    def test_grouped_by_day_added_with_urgency(self):
        data = run(self.folder, Internet())
        events = {e["id"]: e for e in of_kind(data, "exploited_flaw")}
        # 12-16 is more than 7 days old at this hour.
        self.assertEqual(sorted(events), ["cisa:2026-12-17", "cisa:2026-12-18", "cisa:2026-12-22"])
        new = events["cisa:2026-12-22"]
        self.assertEqual(new["title"], "Two software flaws now used in attacks: Apple and ServiceNow")
        self.assertEqual(new["score"], {"base": 25, "due": 5, "fresh": 10, "total": 40})
        self.assertEqual(new["cause_label"], "What the flaws are")
        self.assertEqual(len(new["more_causes"]), 1)
        self.assertTrue(events["cisa:2026-12-18"]["title"].startswith("Ten software flaws"))
        page = read(self.folder, "index.html")
        self.assertIn("CISA’s own words", page)
        for flaw in new["flaws"]:
            self.assertIn("Listed by CISA as <span class=\"nb\">%s</span>" % flaw["cve"], page)
        self.assertNotRegex(page, r"CISA added it to its list [^<]*\d:\d\d")
        self.assertNotIn("Dec 21, 2026, ", page)

    def test_ransomware_and_a_far_due_date(self):
        internet = Internet()
        flaw = dict(internet.cisa["vulnerabilities"][0], dateAdded="2026-12-23", dueDate="2027-01-13",
                    knownRansomwareCampaignUse="Known")
        internet.cisa = {"vulnerabilities": [flaw]}
        (event,) = of_kind(run(self.folder, internet), "exploited_flaw")
        self.assertEqual(event["score"], {"base": 25, "ransomware": 10, "fresh": 20, "total": 55})

    def test_the_github_copy_is_the_fallback(self):
        internet = Internet()
        internet.broken["cisa_primary"] = "403"
        data = run(self.folder, internet)
        self.assertIsNone(status(data)["cisa"]["error"])
        self.assertIn("copy on GitHub", status(data)["cisa"]["note"])
        self.assertTrue(of_kind(data, "exploited_flaw"))


class Advisories(Folder):
    """Levels are remembered; only a difference is news."""

    def internet(self, **levels):
        internet = Internet()
        for row in internet.advisories:
            for name, level in levels.items():
                if row["Title"].startswith(name.replace("_", " ")):
                    row["Title"] = "%s - Level %d: %s" % (row["Title"].split(" - ")[0], level, advisories.WORDS[level])
                    row["Updated"] = "2026-12-23T19:00:00-05:00"
        return internet

    def two_runs(self, **levels):
        run(self.folder, self.internet())
        data = run(self.folder, self.internet(**levels), "2026-12-24T17:00:00Z")
        return of_kind(data, "advisory"), data

    def test_first_run_stores_and_claims_nothing(self):
        data = run(self.folder, Internet())
        self.assertEqual(of_kind(data, "advisory"), [])
        page = read(self.folder, "index.html")
        self.assertNotIn("travel advisory raised", page)
        self.assertNotIn("United Arab Emirates", page)
        self.assertIn("First reading: 9 levels stored", page)

    def test_unchanged(self):
        events, data = self.two_runs()
        self.assertEqual(events, [])
        self.assertIn("Comparing 9 levels", status(data)["advisories"]["note"])

    def test_level_up(self):
        (event,), _ = self.two_runs(United_Arab_Emirates=4)
        self.assertEqual(event["title"], "United Arab Emirates travel advisory raised to Level 4: Do Not Travel")
        self.assertEqual(event["score"], {"base": 30, "fresh": 20, "total": 50})
        self.assertEqual(event["cause"]["quote"],
                         "Reconsider travel to the United Arab Emirates due to terrorism and armed conflict.")
        self.assertEqual(event["places"][0]["country"], "AE")
        self.assertIn("It was Level 3: Reconsider Travel.", event["facts"])
        page = read(self.folder, "index.html")
        self.assertIn("The State Department says: “Reconsider travel to the United Arab Emirates", page)
        self.assertIn("Travel warning raised for United Arab Emirates", page)

    def test_level_down(self):
        (event,), _ = self.two_runs(Russia=3)
        self.assertEqual(event["title"], "Russia travel advisory lowered to Level 3: Reconsider Travel")

    def test_a_change_is_still_listed_on_later_runs_then_leaves(self):
        self.two_runs(Russia=3)
        data = run(self.folder, self.internet(Russia=3), "2026-12-25T17:00:00Z")
        self.assertEqual(len(of_kind(data, "advisory")), 1)
        data = run(self.folder, self.internet(Russia=3), "2027-01-02T17:00:00Z")
        self.assertEqual(of_kind(data, "advisory"), [])

    def test_no_reason_is_said_so_and_never_made_up(self):
        (event,), _ = self.two_runs(Antigua=3)
        self.assertIsNone(event["cause"])
        self.assertIn("No reason found in the notice.", read(self.folder, "index.html"))

    def test_a_country_that_disappears_says_nothing_and_keeps_its_level(self):
        run(self.folder, self.internet())
        gone = self.internet()
        gone.advisories = [r for r in gone.advisories if not r["Title"].startswith("Russia")]
        data = run(self.folder, gone, "2026-12-24T17:00:00Z")
        self.assertEqual(of_kind(data, "advisory"), [])
        travel = read(self.folder, "index.html").split('id="travel"')[1].split("</section>")[0]
        self.assertNotIn("Russia", travel)
        data = run(self.folder, self.internet(Russia=3), "2026-12-25T17:00:00Z")
        self.assertEqual(len(of_kind(data, "advisory")), 1)

    def test_half_the_list_missing_is_a_failure(self):
        run(self.folder, self.internet())
        cut = self.internet()
        cut.advisories = cut.advisories[:3]
        data = run(self.folder, cut, "2026-12-24T17:00:00Z")
        self.assertIn("missing", status(data)["advisories"]["error"])

    def test_lost_or_damaged_memory_starts_again_without_changes(self):
        for damage in ("gone", "bad"):
            with self.subTest(damage), tempfile.TemporaryDirectory() as folder:
                run(folder, self.internet())
                path = folder + "/state.json"
                saved = json.loads(read(folder, "state.json"))
                if damage == "bad":
                    saved["sources"]["advisories"]["data"]["levels"] = {"Russia": "four"}
                else:
                    del saved["sources"]["advisories"]
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(saved, f)
                data = run(folder, self.internet(Russia=3), "2026-12-24T17:00:00Z")
                self.assertEqual(of_kind(data, "advisory"), [])
                self.assertIn("First reading", status(data)["advisories"]["note"])


class Documents(Folder):
    def test_security_words_and_the_delay_is_stated(self):
        data = run(self.folder, Internet(), "2026-12-18T17:00:00Z")
        events = of_kind(data, "presidential")
        self.assertEqual([e["title"] for e in events if e["score"]["base"] == 30],
                         ["Protecting Americans From Foreign Extremism",
                          "Presidential Determination Pursuant to Section 907 of the FREEDOM Support Act"])
        (event,) = [e for e in events if "Extremism" in e["title"]]
        self.assertIn("Signed Dec 9, 2026. Published in the Federal Register Dec 15, 2026.", event["facts"][0])
        self.assertIsNone(event["cause"])
        self.assertIn("4 to 7 days behind", read(self.folder, "index.html"))
        self.assertNotIn("Seafood", read(self.folder, "index.html"))

    def test_listed_for_fourteen_days_from_publication_not_signing(self):
        data = run(self.folder, Internet(), "2026-12-21T17:00:00Z")  # 12 days after signing
        self.assertTrue(any("Extremism" in e["title"] for e in of_kind(data, "presidential")))
        data = run(self.folder, Internet(), "2026-12-28T17:00:00Z")  # published 12-15
        self.assertTrue(any("Extremism" in e["title"] for e in of_kind(data, "presidential")))
        data = run(self.folder, Internet(), "2026-12-29T17:00:00Z")
        self.assertFalse(any("Extremism" in e["title"] for e in of_kind(data, "presidential")))


class Bills(Folder):
    def test_off_without_a_key(self):
        internet = Internet()
        data = run(self.folder, internet)
        self.assertFalse(status(data)["congress"]["enabled"])
        self.assertFalse([u for u, h in internet.asked if "congress" in u])
        self.assertIn("Not connected yet.", read(self.folder, "index.html"))

    def test_statuses_and_subject(self):
        data = run(self.folder, Internet(), env=ENV)
        (bill,) = of_kind(data, "congress")  # only S. 1744 has a national security subject on file
        self.assertEqual(bill["title"], "PORCUPINE Act (S. 1744) sent to the President")
        self.assertEqual(bill["score"], {"base": 30, "total": 30})
        self.assertEqual((bill["cause_label"], bill["cause"]["quote"]), ("Subject", "International Affairs"))
        self.assertEqual(congress.status("HR", "Became Public Law No: 119-162."), "law")
        self.assertEqual(congress.status("HR", "Received in the Senate and Read twice and referred to it."), "passed")
        self.assertEqual(congress.status("S", "Held at the desk."), "passed")
        self.assertIsNone(congress.status("S", "Placed on Senate Legislative Calendar under General Orders."))
        self.assertIsNone(congress.status("HR", "Committee on Energy and Natural Resources. Hearings held."))
        self.assertIsNone(congress.status("HR", "On motion to suspend the rules and pass the bill Failed."))

    def test_bills_not_looked_up_are_reported_not_hidden(self):
        internet = Internet()
        internet.congress["no_more_details"] = True
        data = run(self.folder, internet, env=ENV)
        # Some bills were read, so the source answered: it is partly read, not silent.
        self.assertIsNone(status(data)["congress"]["error"])
        self.assertTrue(status(data)["congress"]["partial"])
        self.assertTrue(of_kind(data, "congress"))
        page = read(self.folder, "index.html")
        self.assertIn("This page has not yet checked every new bill", page)
        self.assertNotIn("We cannot check Congress right now", page)
        self.assertNotIn("Congress.gov has not answered yet", page)

    def test_a_congress_that_answers_no_lookup_at_all_is_a_failure(self):
        internet = Internet()
        internet.congress["no_more_details"] = True
        internet.congress["details"] = {}
        data = run(self.folder, internet, env=ENV)
        self.assertIn("could not be read yet", status(data)["congress"]["error"])

    def test_the_key_is_only_ever_a_header(self):
        logs = []
        for mode in (None, "403", "timeout", "crash", "broken", "empty"):
            internet = Internet()
            if mode:
                internet.broken["congress"] = mode
            run(self.folder, internet, env=ENV, log=logs.append)
            sent = [(u, h) for u, h in internet.asked if "api.congress.gov" in u]
            self.assertTrue(sent)
            for url, headers in sent:
                self.assertNotIn(KEY, url)
                self.assertEqual(headers, {"X-Api-Key": KEY})
            for name in ("index.html", "data.json", "state.json", "filter-log.json"):
                self.assertNotIn(KEY, read(self.folder, name), (mode, name))
        self.assertNotIn(KEY, " ".join(logs))


class Military(Folder):
    def test_newest_first_and_no_repeats_across_feeds(self):
        internet = Internet()
        copy_of = raw("usni.xml").decode().replace("news.usni.org/2026", "www.navy.mil/copy")
        internet.feeds["navy"] = copy_of.encode()
        data = run(self.folder, internet)
        times = [i["time"] for i in data["military"]]
        self.assertEqual(times, sorted(times, reverse=True))
        headlines = [i["headline"] for i in data["military"]]
        self.assertEqual(len(headlines), len(set(headlines)))
        self.assertFalse(any(e["id"].startswith(("usni", "navy")) for e in data["events"]))
        page = read(self.folder, "index.html")
        self.assertIn("Everything on the military", page)
        self.assertIn('href="%s"' % data["military"][0]["link"], page)

    def test_old_items_leave(self):
        data = run(self.folder, Internet(), "2027-01-10T17:00:00Z")
        self.assertEqual(data["military"], [])

    def test_hostile_xml(self):
        bomb = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "xx">]><rss><channel/></rss>'
        for body in (bomb, bomb.decode().encode("utf-16"), b"<rss><channel></channel></rss>", b"<html>no</html>"):
            with self.subTest(body[:20]), self.assertRaises(SourceError):
                feeds.read(Ctx(lambda *a, **k: (200, body), at("2026-12-23T17:00:00Z")), "https://x.example/", "X")


class EachNewSource(Folder):
    def test_all_down_the_first_three_still_make_the_page(self):
        for mode in ("timeout", "403", "empty", "broken", "crash"):
            with self.subTest(mode), tempfile.TemporaryDirectory() as folder:
                internet = Internet()
                internet.broken = {n: mode for n in NEW}
                data = run(folder, internet, env=ENV)
                self.assertEqual({n for n, s in status(data).items() if s["error"]}, set(NEW))
                self.assertEqual({e["kind"] for e in data["events"] + data["signals"]}, {"outage"})
                self.assertTrue(data["events"] and data["signals"])
                page = read(folder, "index.html")
                self.assertIn("western Washington", page)
                self.assertNotIn(KEY, page)

    def test_stale_after_a_day_with_the_old_data_kept(self):
        for name in NEW:
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                internet = Internet()
                run(folder, internet, env=ENV)
                internet.broken[name] = "timeout"
                data = run(folder, internet, LATER, env=ENV)
                self.assertTrue(status(data)[name]["stale"])
                self.assertIn({"kind": "stale", "source": status(data)[name]["label"],
                               "time": "2026-12-23T17:00:00Z"}, data["notices"])
                if name in FEEDS:
                    self.assertTrue([i for i in data["military"] if i["outlet"] == status(data)[name]["label"]])

    def test_hostile_text_from_every_new_source(self):
        internet = Internet()
        run(self.folder, internet, env=ENV)
        bad = copy.deepcopy(internet)
        for flaw in bad.cisa["vulnerabilities"]:
            flaw.update(vendorProject=HOSTILE, vulnerabilityName=HOSTILE, shortDescription=HOSTILE)
        for row in bad.advisories:
            if row["Title"].startswith("Oman"):
                row["Title"] = "Oman - Level 4: Do Not Travel"
                row["Summary"] = "<p>Do not travel due to %s</p>" % HOSTILE.replace("<", "&lt;")
            if row["Title"].startswith("Israel"):
                row["Link"] = "javascript:alert(4)"
        for doc in bad.fedreg["results"]:
            doc.update(title="National security " + HOSTILE, subtype=HOSTILE, publication_date="2026-12-23")
        bad.fedreg["results"][0]["html_url"] = "javascript:alert(5)"
        for bill in bad.congress["bills"]:
            bill["title"] = HOSTILE
        for name in FEEDS:
            escaped = HOSTILE.replace("<", "&lt;").replace("\u202e", "").replace("\u202c", "")
            bad.feeds[name] = ("<rss><channel><item><title>%s</title><link>https://x.example.org/%s</link>"
                               "<pubDate>Wed, 23 Dec 2026 15:00:00 GMT</pubDate></item><item><title>y</title>"
                               "<link>javascript:alert(6)</link><pubDate>Wed, 23 Dec 2026 15:00:00 GMT</pubDate>"
                               "</item></channel></rss>" % (escaped, name)).encode()
        run(self.folder, bad, "2026-12-23T18:00:00Z", env=ENV)
        page = read(self.folder, "index.html")
        self.assertIn("&lt;script&gt;alert(1)", page)
        self.assertEqual(page.count("<script"), 2)
        self.assertNotIn("<img", page)
        self.assertNotIn('href="javascript', page)
        self.assertNotIn("\u202e", page)

    def test_saved_records_are_checked_again(self):
        run(self.folder, Internet(), env=ENV)
        saved = json.loads(read(self.folder, "state.json"))
        for name in NEW:
            data = saved["sources"][name]["data"]
            data["records"] = [{"link": "javascript:alert(1)"}, 7, None] + data.get("records", [])
        clean = memory.parse(json.dumps(saved).encode())
        for name in NEW:
            self.assertNotIn("javascript", json.dumps(clean["sources"][name]["data"]), name)


class RepeatsByCountry(Folder):
    def test_one_row_per_country_with_every_span_listed(self):
        internet = Internet()
        from helpers import alert
        internet.ioda = []
        for hour in (2, 6, 10):
            internet.ioda += [alert("region", "2951", "2026-12-23T%02d:00:00Z" % hour, 28, 176),
                              alert("region", "2951", "2026-12-23T%02d:00:00Z" % (hour + 2), 176, 176)]
        data = run(self.folder, internet)
        self.assertEqual(len(data["signals"]), 3)
        page = read(self.folder, "index.html")
        self.assertEqual(page.count('class="item dip"'), 1)
        self.assertIn("There were 3 drops here since Dec 22.", page)
        self.assertEqual(page.count("IODA chart: Nigeria"), 0)
        self.assertEqual(page.count("Dip in "), 0)
        log = json.loads(read(self.folder, "filter-log.json"))
        self.assertEqual([e["listed"] for e in log.values()], ["signals"] * 3)


if __name__ == "__main__":
    unittest.main()
