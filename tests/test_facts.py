"""More in an opened alert: each second place may be missing, broken or slow, and its words are never trusted."""
import datetime as dt
import json
import re
import tempfile
import threading
import unittest
from unittest import mock

from helpers import NOW, Internet, at, bill_file, body, read, run

from world_events import facts, pipeline, render, threads
from world_events.facts import bills, holes, orders
from world_events.net import FetchError
from world_events.sources import SourceError, chart

ENV = {"CONGRESS_API_KEY": "congress-SECRET-5e8a41"}
CVE = "CVE-2026-145459"
APPLE = "https://support.apple.com/en-us/150281"
SAID = ("Apple is aware of a report that this issue may have been exploited in an extremely sophisticated attack "
        "against specific targeted individuals.")
PAGE = ("<h3>Phones</h3><p>Impact: A message may run code. %s</p><p>Description: Fixed.</p>"
        "<p>%s: Ann Example of Example Lab</p>" % (SAID, CVE)).encode("utf-8")
EVIL = '<script>alert(1)</script>"><img src=x onerror=alert(2)>'
HISTORY, MAKERS, FILES, TEXT = "iodapast", "makers", "billfiles", "ordertext"
# What each place adds to the page.
ADDS = {HISTORY: "Is this unusual here?", MAKERS: "Who was attacked?", FILES: "on the bill as first written",
        TEXT: "Its parts are headed"}


def internet():
    """Every second place has something to say."""
    net = Internet()
    net.maker_page = PAGE
    for v in net.cisa["vulnerabilities"]:
        if v["cveID"] == CVE:
            v["notes"] = APPLE + " ; https://nvd.nist.gov/vuln/detail/" + CVE
    for d in net.fedreg["results"]:
        d.update(executive_order_number="14442", start_page=81001, end_page=81002,
                 raw_text_url="https://www.federalregister.gov/documents/full_text/text/2026/12/15/%s.txt"
                              % d["document_number"])
    return net


def first_screen(page):
    return page[:page.index('<section class="panel"')]


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name

    def run_(self, net, now=NOW):
        data = run(self.folder, net, now, env=ENV)
        return data, read(self.folder, "index.html")

    def asked(self, net, part):
        return [url for url, _ in net.asked if part in url]


class EachPlace(Folder):
    def test_all_four_add_to_the_page_and_leave_the_first_screen_alone(self):
        data, page = self.run_(internet())
        for words_ in ADDS.values():
            self.assertIn(words_, page)
        for said in ("The President signed Executive Order 14442 on", "The full text is two pages long.",
                     "In the past year CISA listed", "What happens next?", "House: voice vote, Dec 1.",
                     "Introduced by Rep. Jane Q. Doe, Democrat, North Carolina.", SAID,
                     "It credits the find to: Ann Example of Example Lab."):
            self.assertIn(said, page)
        with mock.patch.object(facts, "run", lambda *a, **k: None), tempfile.TemporaryDirectory() as other:
            run(other, internet(), env=ENV)
            self.assertEqual(first_screen(read(other, "index.html")), first_screen(page))

    def test_each_one_missing_or_broken(self):
        for name, words_ in ADDS.items():
            for mode in ("timeout", "403", "empty", "broken", "crash"):
                with self.subTest(source=name, mode=mode), tempfile.TemporaryDirectory() as folder:
                    net = internet()
                    net.broken[name] = mode
                    data = run(folder, net, env=ENV)
                    page = read(folder, "index.html")
                    status = {s["name"]: s for s in data["sources"]}
                    if not (name == MAKERS and mode in ("empty", "broken")):  # a page with no sentence is an answer
                        self.assertNotIn(words_, page)
                        self.assertTrue(status[name]["error"])
                        self.assertIsNone(status[name]["last_success"])
                    self.assertEqual([s["name"] for s in data["sources"] if s["error"] and s["name"] != name], [])
                    for other, added in ADDS.items():
                        if other != name:
                            self.assertIn(added, page)

    def test_after_a_refusal_the_rest_are_not_asked(self):
        net = internet()
        net.ioda.append(dict(net.ioda[0], entity={"code": "2950", "name": "2950", "type": "region"}))
        net.broken[HISTORY] = "403"
        self.run_(net)
        self.assertEqual(len(self.asked(net, "entityCode=")), 1)  # two places have a dip

    def test_a_slow_one_is_left_behind(self):
        """Not timed with a clock: a busy computer is slow everywhere. The slow place stays silent until the run is
        over, so a run that waited for it shows in what it did, however long the rest took."""
        net = internet()
        release, asked, gave_up = threading.Event(), [], []
        self.addCleanup(release.set)

        def slow(url, **kw):
            if "govinfo.gov" in url:
                asked.append(url)
                if not release.wait(60):  # only a run that waits gets this far
                    gave_up.append(url)
                raise FetchError("too late")
            return net(url, **kw)

        net.now = at(NOW)
        # Long enough for the places that do answer, also on a busy computer.
        with mock.patch.object(facts, "EACH_SECONDS", 5):
            data = pipeline.run(self.folder + "/out", self.folder + "/state.json", None, env=ENV, now=at(NOW),
                                fetch=slow, log=lambda *a: None)
        self.assertTrue(asked)
        self.assertEqual(gave_up, [])  # the run came back while the slow place was still silent
        status = {s["name"]: s for s in data["sources"]}
        self.assertIn("time budget", status[FILES]["error"])
        self.assertIn("Its parts are headed", read(self.folder, "index.html"))

    def test_asked_again_only_after_a_day_and_after_a_failure_after_an_hour(self):
        net = internet()
        self.run_(net)
        net.asked.clear()
        _, page = self.run_(net, "2026-12-23T17:30:00Z")
        for part in ("govinfo.gov", "support.apple.com", "/full_text/"):
            self.assertEqual(self.asked(net, part), [], part)
        self.assertIn(SAID, page)  # remembered
        net.broken[FILES] = "403"
        data, page = self.run_(net, "2026-12-23T18:00:00Z")
        net.asked.clear()
        data, page = self.run_(net, "2026-12-24T17:30:00Z")
        self.assertEqual(len(self.asked(net, "govinfo.gov")), 1)
        self.assertIn(ADDS[FILES], page)  # the last answer is still shown
        status = {s["name"]: s for s in data["sources"]}
        self.assertEqual(status[FILES]["last_success"], "2026-12-23T17:00:00Z")
        net.asked.clear()
        self.run_(net, "2026-12-24T18:00:00Z")
        self.assertEqual(self.asked(net, "govinfo.gov"), [])  # failed half an hour ago
        self.run_(net, "2026-12-24T18:40:00Z")
        self.assertEqual(len(self.asked(net, "govinfo.gov")), 1)

    def test_damaged_memory_is_dropped_piece_by_piece(self):
        self.run_(internet())
        with open(self.folder + "/state.json", encoding="utf-8") as f:
            state = json.load(f)
        state["facts"][FILES]["items"]["119-s-1744"]["value"] = {"summary": 7}
        state["facts"][HISTORY]["items"] = "nonsense"
        state["facts"]["unknown"] = {"items": {}}
        cleaned = facts.clean_state(state["facts"])
        self.assertEqual(cleaned[FILES]["items"], {})
        self.assertEqual(cleaned[HISTORY]["items"], {})
        self.assertNotIn("unknown", cleaned)
        self.assertEqual(facts.clean_state([1]), {})


class Dips(Folder):
    def test_a_half_that_is_missing_is_never_a_quiet_month(self):
        net = internet()
        calls = []

        def half(url, **kw):
            if "entityCode=" in url:
                calls.append(url)
                if len(calls) % 2 == 0:
                    raise FetchError("api.ioda.inetintel.cc.gatech.edu timed out", timed_out=True)
            return net(url, **kw)

        net.now = at(NOW)
        data = pipeline.run(self.folder + "/out", self.folder + "/state.json", None, env=ENV, now=at(NOW),
                            fetch=half, log=lambda *a: None)
        self.assertEqual(len(calls), 2)
        self.assertNotIn(ADDS[HISTORY], read(self.folder, "index.html"))
        self.assertTrue({s["name"]: s for s in data["sources"]}[HISTORY]["error"])

    def test_no_readings_for_a_place_with_a_dip_is_a_gap(self):
        from world_events.facts import dips
        with self.assertRaises(SourceError):
            dips.fetch_one(lambda url, **kw: (200, body({"data": []})), ("region", "2951"), at(NOW))

    def test_an_old_count_is_not_shown(self):
        net = internet()
        self.run_(net)
        net.broken[HISTORY] = "403"
        _, page = self.run_(net, "2026-12-25T18:00:00Z")
        self.assertNotIn(ADDS[HISTORY], page)

    def test_the_words_for_the_counts(self):
        page = render.Page({"sources": [], "events": [], "signals": [], "long_running": [], "built_at": NOW,
                            "page_stale_hours": 2, "military": [], "notices": [], "advisories": {}})
        places = [{"country": "VE", "region": r, "name": r} for r in ("Cojedes", "Yaracuy")]
        line = lambda history: str(page.usual({"history": history, "places": places})[0][1])
        self.assertIn("on 12 of the past 30 days in each of these places. Drops are common here",
                      line([["Cojedes", 12], ["Yaracuy", 12]]))
        self.assertIn("Georgia Tech’s internet monitor", line([["Cojedes", 26], ["Yaracuy", 3]]))
        self.assertIn("record: Cojedes 26 and Yaracuy 3.", line([["Cojedes", 26], ["Yaracuy", 3]]))
        self.assertNotIn("common", line([["Cojedes", 26], ["Yaracuy", 3]]))
        self.assertEqual(page.usual({"places": places}), [])


class MakersPage(unittest.TestCase):
    def find(self, text, cve=CVE, host="support.apple.com"):
        return holes.find(text, cve, host)

    def test_the_sentence_of_this_hole(self):
        self.assertEqual(self.find(PAGE.decode())["said"], SAID)

    def test_nothing_when_the_page_has_no_such_sentence(self):
        for text in ("<p>Fixed.</p><p>%s: Ann</p>" % CVE,
                     "<p>Apple is not aware of any exploit.</p><p>%s: Ann</p>" % CVE,
                     "<p>%s</p><p>CVE-2020-0001: another</p><p>%s: Ann</p>" % (SAID, CVE),  # the other hole's
                     "<p>%s</p>" % SAID,  # the page does not name this hole
                     "<p>%s</p><p>%s9: Ann</p>" % (SAID, CVE)):
            self.assertIsNone(self.find(text), text)

    def test_other_makers(self):
        cisco = "<p>%s</p><p>In November 2026, the Cisco PSIRT became aware of active exploitation of this.</p>" % CVE
        self.assertIn("became aware", self.find(cisco, host="sec.cloudapps.cisco.com")["said"])
        two = cisco + "<p>Cisco has observed further exploitation.</p>"
        self.assertIsNone(self.find(two, host="sec.cloudapps.cisco.com"))
        named = "<p>Mitel has confirmed active exploitation of CVE-2026-1111 and %s.</p>" % CVE
        self.assertIn("Mitel has confirmed", self.find(named, host="www.mitel.com")["said"])

    def test_only_the_tried_makers_are_asked(self):
        event = {"flaws": [{"cve": CVE, "what": "Apple iOS and iPadOS contain a flaw",
                            "maker_link": "https://example.com/page"}]}
        self.assertEqual(holes.wanted({"events": [event]}), {})


class BillFiles(unittest.TestCase):
    URL = bills.URL % ("119", "s", "119", "s", "1744")

    def read(self, **kw):
        return bills.read(bill_file(self.URL, **kw), "119", "s", "1744")

    def test_no_summary_and_no_votes(self):
        found = bills.clean_value(self.read(summary="", actions=[], sponsor=""))
        self.assertEqual(found, {"summary": None, "votes": [], "sponsor": None})
        page = render.Page.__new__(render.Page)
        page.data = {"built_at": NOW}
        self.assertEqual([str(x) for x in page.bill_facts({"file": found})],
                         ["Congress’s researchers have not written a summary of it yet."])

    def test_votes_by_count_amendments_and_failures(self):
        found = self.read(actions=[
            ("2026-12-01", "Passed/agreed to in Senate: Passed Senate with an amendment by Voice Vote."),
            ("2026-12-10", "Resolving differences -- House actions: On motion that the House suspend the rules and "
                           "agree to the Senate amendment Agreed to by the Yeas and Nays: (2/3 required): 372 - 51 "
                           "(Roll no. 378)."),
            ("2026-12-11", "Failed of passage/not agreed to in Senate: Failed by Yea-Nay Vote. 40 - 58.")])
        self.assertTrue(found["summary"]["changed"])
        self.assertEqual([(v["chamber"], v["how"], v["final"], v["yeas"], v["nays"]) for v in found["votes"]],
                         [("Senate", "voice", False, 0, 0), ("House", "count", True, 372, 51)])

    def test_the_first_sentence_is_not_cut_at_an_abbreviation(self):
        self.assertEqual(self.read()["summary"]["text"],
                         "This bill directs the Department of Defense to report on U.S. readiness.")

    def test_another_bill_or_a_document_type_is_refused(self):
        with self.assertRaises(SourceError):
            bills.read(bill_file(self.URL), "119", "hr", "1744")
        with self.assertRaises(SourceError):
            bills.read(b'<!DOCTYPE x [<!ENTITY a "b">]><billStatus/>', "119", "s", "1744")


class Hostile(Folder):
    def test_every_new_field_is_escaped(self):
        net = internet()
        net.maker_page = PAGE.replace(b"individuals.", b"individuals &lt;script&gt;x()&lt;/script&gt;.").replace(
            b"Ann Example", b"Ann &lt;img src=x onerror=y()&gt; Example")
        for d in net.fedreg["results"]:
            d["executive_order_number"] = EVIL

        def evil(url, **kw):
            escaped = EVIL.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if "govinfo.gov" in url:
                return 200, bill_file(url, summary="<summaries><summary><actionDate>2026-11-01</actionDate>"
                                      "<actionDesc>%s</actionDesc><text>&lt;p&gt;This bill %s does things.&lt;/p&gt;"
                                      "</text></summary></summaries>" % (escaped, escaped.replace("&", "&amp;")),
                                      sponsor="<sponsors><item><fullName>Rep. %s, %s [D-NC-1]</fullName></item>"
                                              "</sponsors>" % (escaped, escaped))
            if "/full_text/" in url:
                number = url.rsplit("/", 1)[1][:-4]
                return 200, ("[FR Doc No: %s]\n Section 1. Purpose &lt;script&gt;. x\n Sec. 2. Good Heading. x"
                             % number).encode()
            return net(url, **kw)

        net.now = at(NOW)
        pipeline.run(self.folder + "/out", self.folder + "/state.json", None, env=ENV, now=at(NOW), fetch=evil,
                     log=lambda *a: None)
        page = read(self.folder, "index.html")
        for bad in ("<script>alert", "<script>x()", "<img src=x", "onerror=alert(2)>"):
            self.assertNotIn(bad, page)
        self.assertIn("&lt;script&gt;x()", page)
        self.assertIn("Good Heading", page)


class Headings(unittest.TestCase):
    def test_parts_without_the_usual_two(self):
        text = ("Section 1. Purpose. x [[Page 5]] Sec. 2. Visa\nGuidance. x Sec. 3. Severability. x "
                "Sec. 4. General Provisions. x")
        self.assertEqual(orders.parts(text), ["Purpose", "Visa Guidance"])
        self.assertEqual(orders.parts("No numbered parts."), [])


class OutageChart(unittest.TestCase):
    def test_a_post_without_towns_or_a_start_adds_nothing(self):
        start = at("2026-12-21T00:00:00Z")
        for text in ("", "Line chart of connectivity.", "Chart shows Springfield and Shelbyville."):
            self.assertIsNone(chart.read(text, start), text)

    def test_a_start_without_towns_and_hostile_names(self):
        def page(found):
            net = Internet()
            net.now = at(NOW)
            data = run(folder, net)
            for event in data["events"]:
                if event["kind"] == "outage":
                    event["chart"] = chart.checked(found)
            return render.page(data)

        with tempfile.TemporaryDirectory() as folder:
            began = {"quote": EVIL, "shows": True}
            only_start = page({"places": [], "kind": "places", "began": began})
            self.assertNotIn("How bad", only_start)
            self.assertIn("Its chart shows “&lt;script&gt;", only_start)
            named = page({"places": [{"name": EVIL, "low": 1, "then": 2}] * 2, "kind": "towns", "began": began})
            self.assertIn("How bad", named)
            for found in (only_start, named):
                self.assertNotIn("<script>alert", found)
                self.assertNotIn("<img src=x", found)


class NamedGroups(unittest.TestCase):
    def test_right_and_wrong(self):
        data = threads.load()
        for text in ("Sandworm returns", "A GRU officer", "APT28 used routers", "The FSB’s Center 16"):
            self.assertTrue(threads.named(data, text), text)
        for text in ("Iran’s IRGC hacked water systems", "Mr Carr resigned", "The Financial Stability Board (FSB)",
                     "A sandworm on the beach", "Grubby GRUB loaders", "Volt Typhoon, a Chinese group",
                     "A cozy bear", "North Korea’s Lazarus"):
            self.assertEqual(threads.named(data, text), [], text)

    def test_every_case_is_on_the_page(self):
        with tempfile.TemporaryDirectory() as folder:
            run(folder, Internet())
            page = read(folder, "index.html")
        article = page[page.index('id="threads"'):]
        article = article[:article.index("</article>")]
        for case in threads.load()["cases"]:
            self.assertIn(render.e(case["text"]), article)

    def test_every_source_of_a_case_is_linked(self):
        data = threads.load()
        rows = data["cases"] + [row for way in data["ways"] for row in way["rows"]]
        with tempfile.TemporaryDirectory() as folder:
            run(folder, Internet())
            page = read(folder, "index.html")
        for row in rows:
            for source in [row] + row.get("also", []):
                self.assertTrue(source["quote"] and source["who"], row["text"])
                self.assertTrue(source["link"].startswith("https://"), row["text"])
                self.assertIn('href="%s"' % render.e(source["link"]), page)

    def test_sentences_that_need_a_second_link_have_it(self):
        data = threads.load()
        rows = data["cases"] + [row for way in data["ways"] for row in way["rows"]]
        # What the first link does not say, by the words that need the second.
        for words, host in (("ESET had named", "welivesecurity.com"), ("ESET named", "gov.uk"),
                            ("to a GRU group, Sandworm", "cisa.gov"), ("SolarWinds software", "cisa.gov"),
                            ("France’s cyber agency said", "cbsnews.com")):
            row = [r for r in rows if words in r["text"]]
            self.assertEqual(len(row), 1, words)
            self.assertIn(host, " ".join(x["link"] for x in row[0].get("also", [])), words)

    def test_every_case_has_a_fold_and_a_blame_has_a_name(self):
        data = threads.load()
        folds = {t["id"] for t in data["threads"]}
        for case in data["cases"]:
            self.assertIn(case["thread"], folds, case["text"])
            if case["status"] == "attributed":
                self.assertTrue(case.get("by"), case["text"])
        self.assertEqual(threads.named(data, "A warning from US Cyber Command"), ["elections", "not tied to one target"])

    def test_a_case_whose_source_names_russia_is_not_called_unblamed(self):
        cases = threads.load()["cases"]
        for words in ("California was told", "Ukrainian gunners"):
            self.assertEqual([c["side"] for c in cases if words in c["text"]], ["russia"], words)

    def test_the_router_repair_is_told_once(self):
        texts = [c["text"] for c in threads.load()["cases"] if c["thread"] == "routers" and c["date"] == "2026-04"]
        self.assertEqual(len(texts), 2)
        self.assertEqual(sum(1 for t in texts if "FBI" in t), 1)

    def test_a_russian_claim_is_no_american_action(self):
        with tempfile.TemporaryDirectory() as folder:
            run(folder, Internet())
            page = read(folder, "index.html")
        american = page[page.index("What the US has done"):]
        american = american[:american.index("</details>")]
        self.assertNotIn("iPhones", american)
        count = sum(1 for c in threads.load()["cases"] if c["side"] == "us")
        self.assertIn("%d cases" % count, american)
        claim = page[page.index("Russia\u2019s FSB says") - 300:page.index("Russia\u2019s FSB says")]
        self.assertIn("A claim by Russia\u2019s FSB \u00b7 Disputed", claim)
        self.assertNotIn("No country blamed", claim)


if __name__ == "__main__":
    unittest.main()
