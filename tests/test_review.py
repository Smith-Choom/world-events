"""One test or more for each finding of the independent review of f6f0658."""
import json
import os
import shutil
import socket
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))

from helpers import Ctx, Internet, alert, at, body, build, fake_post, gkg_zip, ioda_records, post_record, read, run
from test_policy import ENV, Folder
from notify import notify
from world_events import filterlog, net, pipeline, render, state as memory
from world_events.sources import advisories, common, congress, gdelt, ioda, netblocks

IRAQ_BACK = "⚠️ Update: Internet connectivity has been restored in #Iraq after a 12-hour outage"
IRAN_BACK = "Internet connectivity is returning in #Iran following a nationwide blackout"


def raw_post(number, text, created):
    return {"id": str(number), "url": "https://mastodon.social/@netblocks/%s" % number,
            "created_at": created, "content": "<p>%s</p>" % text, "tags": []}


def collected(*rows, now="2026-12-23T12:00:00Z"):
    return netblocks.collect(Ctx(lambda url, **kw: (200, body(list(rows))), at(now)), {})["records"]


class RecoveryPosts(unittest.TestCase):
    """Finding A."""

    def test_the_two_reproduced_posts_are_not_outages(self):
        self.assertIsNone(fake_post(IRAQ_BACK))
        self.assertIsNone(fake_post(IRAN_BACK))

    def test_other_wordings_of_coming_back(self):
        for text in ("After a 12-hour outage, internet connectivity has been restored in #Iraq",
                     "Metrics show a restoration of internet connectivity in #Iraq after a blackout",
                     "Internet service is back online in #Iraq following the shutdown",
                     "Mobile internet has now resumed in #Iraq after a week offline",
                     "Internet connectivity has been partially restored in #Iraq as the blackout continues"):
            self.assertIsNone(fake_post(text), text)

    def test_an_incident_that_goes_on_is_kept(self):
        self.assertIsNotNone(post_record("2026-12-09T12:41"))
        for text in ("📉 ICYMI: No signs of recovery as Yandex suffers a sustained connectivity loss consistent with "
                     "extensive infrastructure damage",
                     "A power outage has knocked out internet connectivity in La Palma; the losses are attributed "
                     "to storms, with near-total recovery now evident",
                     "Internet remains offline in #Iraq although power has been restored",
                     "A disruption to internet connectivity in #Iraq continues; service has not been restored"):
            self.assertIsNotNone(fake_post(text), text)

    def test_a_duration_or_the_outage_itself_is_no_cause(self):
        for tail in ("after a 12-hour outage", "following a nationwide blackout", "after more than 16 hours",
                     "amid the internet shutdown", "after days of disruption"):
            record = fake_post("Internet connectivity remains offline in #Iraq " + tail)
            self.assertIsNone(record["cause"], tail)
        record = fake_post("Internet connectivity remains offline in #Iraq after a 12-hour outage amid protests")
        self.assertEqual(record["cause"]["quote"], "amid protests")

    def test_a_clear_restoration_ends_the_named_outage_only(self):
        records = collected(
            raw_post(3, IRAQ_BACK, "2026-12-22T20:00:00Z"),
            raw_post(2, "Metrics show a loss of connectivity in #Iran amid unrest", "2026-12-22T09:00:00Z"),
            raw_post(1, "Metrics show a loss of connectivity in #Iraq amid exams", "2026-12-22T08:00:00Z"))
        ended = {r["places"][0]["country"]: (r["end"], r.get("restored")) for r in records}
        self.assertEqual(ended["IQ"], ("2026-12-22T20:00:00Z", "https://mastodon.social/@netblocks/3"))
        self.assertEqual(ended["IR"], (None, None))
        explained = build(records, "2026-12-23T12:00:00Z")[0]
        event = [e for e in explained if e["places"][0]["country"] == "IQ"][0]
        self.assertEqual(event["ended"], "2026-12-22T20:00:00Z")
        rows = render._rows(render.blocks(), event, {})
        self.assertIn('<a href="https://mastodon.social/@netblocks/3" rel="noopener noreferrer">'
                      "NetBlocks reports service restored</a>", rows)
        saved = common.clean_report([r for r in records if r.get("restored")][0])
        self.assertEqual(saved["restored"], "https://mastodon.social/@netblocks/3")

    def test_a_vague_or_partial_restoration_ends_nothing(self):
        outage = raw_post(1, "Metrics show a loss of connectivity in #Iraq amid exams", "2026-12-22T08:00:00Z")
        for text in ("Internet connectivity has been partially restored in #Iraq",
                     "Internet connectivity has been restored in #Iraq's Basra region",
                     "Internet connectivity has been restored after the outage",
                     "Connectivity to Telegram has been restored in #Iraq as restrictions to web platforms end"):
            records = collected(raw_post(2, text, "2026-12-22T20:00:00Z"), outage)
            self.assertEqual([r["end"] for r in records], [None], text)


class Titles(unittest.TestCase):
    """Finding H."""

    def test_the_lead_in_is_stripped_and_the_title_ends_at_a_clause(self):
        self.assertEqual(post_record("2026-12-12T22:49")["title"],
                         "Internet connectivity was disrupted in #Kazakhstan's Pavlodar region earlier today")
        record = fake_post("ℹ️ Confirmed: A power outage has knocked out internet connectivity across much of "
                           "La Palma, Canary Islands; the losses in service are attributed to storms")
        self.assertEqual(record["title"], "A power outage has knocked out internet connectivity across much of "
                                          "La Palma, Canary Islands")

    def test_a_long_title_is_cut_at_a_clause(self):
        record = fake_post("Network data show a disruption to internet connectivity in parts of #Pakistan, as President "
                           "Zardari imposes emergency rule, suspending the provincial government %s"
                           % ("and everyone connected with it " * 6))
        self.assertTrue(record["title"].endswith("imposes emergency rule"), record["title"])


def drop(code="2951", when="2026-12-23T04:00:00Z", kind="region", now="2026-12-23T17:00:00Z"):
    return ioda_records([alert(kind, code, when, 28, 176)], now)["records"]


class Merging(unittest.TestCase):
    """Finding B."""

    def entries(self, reports, now="2026-12-23T17:00:00Z"):
        explained, signals, long_running = build(reports, now)
        return explained + signals + long_running

    def region_drop(self, when="2026-12-23T04:00:00Z"):
        records = ioda_records([alert("region", "4449", when, 50, 200)], "2026-12-23T17:00:00Z")["records"]
        self.assertEqual(records[0]["places"][0]["country"], "US")
        return records[0]

    def post(self, text, when="2026-12-23T06:00:00Z", number="1"):
        return fake_post(text, when, number)

    def assert_apart(self, reports):
        events = self.entries(reports)
        self.assertEqual(len(events), len(reports), [e["title"] for e in events])
        self.assertNotIn("multiple_sources", [e["confidence"] for e in events])
        return events

    def test_a_country_post_and_a_regional_drop_are_possibly_the_same(self):
        events = self.assert_apart([self.post("Metrics show a disruption to internet connectivity in #USA"),
                                    self.region_drop()])
        ids = [e["id"] for e in events]
        self.assertEqual([e["possibly_same"] for e in events], [[ids[1]], [ids[0]]])

    def test_a_named_network_never_takes_a_drop_that_names_none(self):
        region = self.region_drop()["places"][0]["region"]
        post = self.post("Metrics show a loss of connectivity on Alpha in %s, #USA" % region)
        post["places"] = self.region_drop()["places"]
        post["network"] = "Alpha"
        self.assert_apart([post, self.region_drop()])

    def test_a_drop_open_for_weeks_keeps_its_own_start(self):
        old = self.region_drop("2026-12-05T04:00:00Z")
        old["open"], old["end"] = True, None
        post = self.post("Metrics show a disruption to internet connectivity")
        post["places"] = old["places"]
        events = self.assert_apart([post, old])
        self.assertEqual(sorted(e["started"][:10] for e in events), ["2026-12-05", "2026-12-23"])
        self.assertEqual([e["possibly_same"] for e in events], [[], []])

    def test_same_region_still_merges(self):
        post = self.post("Metrics show a disruption to internet connectivity")
        post["places"] = self.region_drop()["places"]
        self.assertEqual([e["confidence"] for e in self.entries([post, self.region_drop()])], ["multiple_sources"])

    def test_two_posts_with_different_reasons_stay_two(self):
        a = self.post("Metrics show a disruption to internet connectivity in #Iraq amid exams")
        b = self.post("Metrics show a disruption to internet connectivity in #Iraq amid protests",
                      "2026-12-23T08:00:00Z", "2")
        events = self.assert_apart([a, b])
        self.assertEqual(sorted(e["cause"]["quote"] for e in events), ["amid exams", "amid protests"])

    def test_a_reported_alert_is_never_a_signal_without_explanation(self):
        post = self.post("Metrics show a disruption to internet connectivity in #Iraq")
        explained = build([post], "2026-12-23T17:00:00Z")[0]
        old = dict(explained[0], long_running=True, open=True)
        self.assertIsNone(old["cause"])
        data = {"events": [], "signals": [], "long_running": [old]}
        self.assertEqual(render._summary(data), "1 alert. No unexplained signals.")
        self.assertEqual(render._alert_events(data), [old])
        self.assertEqual(render._old_drops(data), [])


class SilentServer:
    """A local server that takes the connection and never says a word."""

    def __enter__(self):
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(64)
        return "https://127.0.0.1:%d/" % self.socket.getsockname()[1]

    def __exit__(self, *exc):
        self.socket.close()


class TimeBudget(Folder):
    """Finding C. Real sockets and the real fetch, with the budget made short."""

    def setUp(self):
        super().setUp()
        self.seconds, pipeline.SOURCE_SECONDS = getattr(pipeline, "SOURCE_SECONDS", 60), 2
        self.addCleanup(setattr, pipeline, "SOURCE_SECONDS", self.seconds)

    def hanging(self, internet, name, after=0):
        """internet, except that requests to `name` past the first `after` go to the silent server."""
        server = SilentServer()
        address = server.__enter__()
        self.addCleanup(server.__exit__)
        asked = []

        def fetch(url, **kw):
            if name in url:
                asked.append(url)
                if len(asked) > after:
                    return net.fetch(address, **kw)
            return internet(url, **kw)
        return fetch, asked

    def test_a_source_that_hangs_costs_its_budget_and_no_more(self):
        fetch, _ = self.hanging(Internet(), "ioda")
        begun = time.monotonic()
        data = run(self.folder, fetch)
        self.assertLess(time.monotonic() - begun, 8)
        errors = {s["name"]: s["error"] for s in data["sources"]}
        self.assertIn("127.0.0.1", errors["ioda"])
        self.assertIsNone(errors["netblocks"])

    def test_news_files_stop_at_the_first_timeout_and_keep_what_was_read(self):
        internet = Internet()
        fetch, asked = self.hanging(internet, "gdeltv2/2026", after=2)
        data = run(self.folder, fetch)
        self.assertEqual(len(asked), 3)  # of four: none after the one that hung
        error = [s["error"] for s in data["sources"] if s["name"] == "gdelt"][0]
        self.assertIn("2 news files could not be read", error)
        saved = json.loads(read(self.folder, "state.json"))["sources"]["gdelt"]["data"]
        self.assertTrue(saved["records"])

    def test_bill_lookups_stop_at_the_first_timeout(self):
        internet = Internet()
        fetch, asked = self.hanging(internet, "/v3/bill/", after=1)
        data = run(self.folder, fetch, env=ENV)
        self.assertEqual(len(asked), 2)
        error = [s["error"] for s in data["sources"] if s["name"] == "congress"][0]
        self.assertIn("could not be read yet", error)


class BadNumbers(Folder):
    """Finding D."""

    def test_the_page_is_built_whatever_ioda_sends(self):
        for bad in ("1e999", "Infinity", "-Infinity", "NaN", "1" * 400, '"nan"', '"1e999"'):
            internet = Internet()
            rows = [alert("region", "2951", "2026-12-23T04:00:00Z", 28, 176),
                    alert("region", "4449", "2026-12-23T04:00:00Z", 28, 176)]
            text = json.dumps({"data": rows[:1]}), json.dumps(rows[1])
            for key in ("value", "historyValue", "time"):
                spoiled = text[1].replace('"%s": %s' % (key, json.dumps(rows[1][key])), '"%s": %s' % (key, bad))
                answer = (text[0][:-2] + ", " + spoiled + "]}").encode()

                def fetch(url, **kw):
                    return (200, answer) if "entityType=region" in url else internet(url, **kw)
                shutil.rmtree(self.folder)  # nothing remembered from the last try
                os.mkdir(self.folder)
                data = run(self.folder, fetch)
                self.assertTrue(read(self.folder, "index.html"), (key, bad))
                json.loads(read(self.folder, "data.json"), parse_constant=self.fail)
                self.assertTrue(data["signals"], (key, bad))

    def test_the_filter_log_and_one_event_cannot_stop_the_page(self):
        original = filterlog.update, render._when
        self.addCleanup(lambda: (setattr(filterlog, "update", original[0]), setattr(render, "_when", original[1])))

        def boom(*args):
            raise ZeroDivisionError

        def one_bad(event):
            if event["kind"] == "outage" and event["confidence"] == "signal_only":
                boom()
            return original[1](event)
        filterlog.update, render._when = boom, one_bad
        data = run(self.folder, Internet())
        self.assertEqual(data["signals"], [])
        self.assertTrue(data["events"])
        self.assertIn("NetBlocks says", read(self.folder, "index.html"))

    def test_a_poisoned_state_file_neither_breaks_nor_injects(self):
        run(self.folder, Internet())
        state = json.loads(read(self.folder, "state.json"))
        hostile = '"><script>alert(1)</script>'
        slot = state["sources"]["ioda"]["data"]
        record = dict(slot["records"][0], id="ioda:x", places=[], title=hostile, open=False,
                      end="2026-12-23T05:00:00Z")
        slot["records"].append(record)
        slot["open"] = {"bgp|country|IQ": {"start": 10 ** 30, "ratio": 0.1, "value": 1, "normal": 100}}
        state["sources"]["netblocks"]["data"]["records"][0].update(title=hostile, restored="javascript:alert(1)")
        state["sources"]["netblocks"]["error"] = hostile
        state["filter_log"] = {hostile: {"listed": "signals", "minutes": 1e308}}
        raw = json.dumps(state).replace('"sources":{', '"sources":{"x":NaN,', 1).encode()
        self.assertIsNotNone(memory.parse(raw))
        with open(os.path.join(self.folder, "state.json"), "wb") as f:
            f.write(raw)
        data = run(self.folder, Internet(), "2026-12-23T17:30:00Z")
        page = read(self.folder, "index.html")
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("javascript:", page)
        self.assertTrue(data["events"])
        self.assertNotIn("ioda:x", read(self.folder, "state.json"))

    def test_a_date_at_the_edge_of_time_does_not_stop_the_build(self):
        run(self.folder, Internet())
        state = json.loads(read(self.folder, "state.json"))
        state["saved_at"] = "0001-01-01T00:00:00+05:00"
        with open(os.path.join(self.folder, "state.json"), "w") as f:
            json.dump(state, f)
        self.assertTrue(run(self.folder, Internet(), "2026-12-23T17:30:00Z")["events"])


class OldData(Folder):
    """Finding F."""

    def errors(self, data):
        return {s["name"]: s["error"] for s in data["sources"]}

    def test_old_ioda_readings_are_not_working(self):
        records = [alert("region", "2951", "2026-12-23T04:00:00Z", 28, 176)]
        out = ioda_records(records, "2026-12-23T09:00:00Z")
        self.assertNotIn("problem", out)
        out = ioda_records(records, "2026-12-23T11:00:00Z")
        self.assertEqual(out["problem"], "the newest reading is 7 hours old")

    def test_an_old_news_file_is_not_working(self):
        internet = Internet("20261223130000")
        data = run(self.folder, internet)
        self.assertIn("the newest file is 4 hours old", self.errors(data)["gdelt"])


class SmallThings(Folder):
    """Finding G."""

    def test_a_failed_news_file_is_asked_for_again_and_a_lost_one_is_said(self):
        internet = Internet("20261223163000")
        down = ["20261223160000"]

        def fetch(url, **kw):
            if any(stamp in url for stamp in down):
                raise net.FetchError("gdelt answered 404", 404)
            return internet(url, **kw)
        ctx = Ctx(fetch, at("2026-12-23T16:45:00Z"))
        first = gdelt.collect(ctx, {})
        self.assertEqual(first["through"], "2026-12-23T15:45:00Z")
        del internet.asked[:]
        down[:] = []
        second = gdelt.collect(ctx, first)
        self.assertIn("20261223160000", " ".join(url for url, _ in internet.asked))
        self.assertEqual((second["through"], second["missed"]), ("2026-12-23T16:30:00Z", []))
        internet.stamp = "20261223200000"
        later = gdelt.collect(Ctx(internet, at("2026-12-23T20:05:00Z")), first)
        self.assertEqual(later["missed"], ["2026-12-23T16:00:00Z"])
        self.assertEqual(gdelt.note(later, ctx.now), "1 news file of the last three days could not be read.")

    def test_a_country_back_on_the_list_is_compared_from_when_it_was_last_seen(self):
        def reading(levels, previous, now):
            rows = [{"Title": "%s - Level %d: x" % (n, level), "Updated": now, "Link": "https://travel.state.gov/x"}
                    for n, level in levels.items()]
            return advisories.collect(Ctx(lambda url, **kw: (200, body(rows)), at(now)), previous)
        first = reading({"Chad": 2, "Peru": 2, "Fiji": 1}, {}, "2026-12-01T12:00:00Z")
        second = reading({"Peru": 2, "Fiji": 1}, first, "2026-12-10T12:00:00Z")
        third = reading({"Chad": 3, "Peru": 2, "Fiji": 1}, second, "2026-12-11T12:00:00Z")
        self.assertEqual([c["after"] for c in third["records"]], ["2026-12-01T12:00:00Z"])

    def test_the_rss_fallback_is_decoded_before_the_declaration_check(self):
        feed = ('<?xml version="1.0" encoding="utf-16"?><!DOCTYPE rss [<!ENTITY a "b">]>'
                "<rss><channel><item><link>https://mastodon.social/@netblocks/1</link>"
                "<pubDate>Wed, 23 Dec 2026 10:00:00 +0000</pubDate><description>&a;</description>"
                "</item></channel></rss>").encode("utf-16")
        with self.assertRaises(netblocks.SourceError):
            netblocks._from_rss(feed)

    def test_a_huge_news_field_takes_no_time(self):
        row = [""] * 27
        row[2], row[8], row[26] = "1", "INTERNET", "<PAGE_TITLE>" * 20000
        begun = time.monotonic()
        self.assertIsNone(gdelt.article(row))
        self.assertLess(time.monotonic() - begun, 1)


class Issues(unittest.TestCase):
    """Finding E. The pretend gh answers both ways of listing, so the old code can be tried against it."""

    def run_with(self, issues, source):
        calls = []

        def gh(*args):
            calls.append(args)
            if args[0] == "api":  # --paginate gives every page
                wanted = [i for i in issues if i["user"] == "github-actions[bot]"]
                return "".join(json.dumps(i) + "\n" for i in wanted)
            if args[1] == "list":  # newest first, first hundred, whoever wrote them
                return json.dumps(issues[:100])
            return ""
        notify([source], gh)
        return [c for c in calls if c[0] == "issue" and c[1] != "list"]

    def test_a_strangers_issue_is_neither_counted_nor_closed(self):
        theirs = [{"number": 7, "title": "Source not answering: IODA", "user": "someone"}]
        down = {"label": "IODA", "enabled": True, "stale": True, "error": "x", "last_success": None}
        self.assertEqual([c[1] for c in self.run_with(theirs, down)], ["create"])
        self.assertEqual(self.run_with(theirs, dict(down, stale=False, error=None)), [])

    def test_the_bots_issue_is_found_past_the_first_hundred(self):
        others = [{"number": n, "title": "t%d" % n, "user": "someone"} for n in range(150)]
        mine = {"number": 500, "title": "Source not answering: IODA", "user": "github-actions[bot]"}
        up = {"label": "IODA", "enabled": True, "stale": False, "error": None, "last_success": None}
        self.assertEqual([c[:3] for c in self.run_with(others + [mine], up)], [("issue", "close", "500")])


if __name__ == "__main__":
    unittest.main()
