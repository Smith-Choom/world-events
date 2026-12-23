"""One test or more for each finding of the independent review of f6f0658."""
import unittest

from helpers import alert, at, build, fake_post, fixture_cloudflare, ioda_records, post_record, posts, Ctx, body
from world_events import render
from world_events.sources import common, netblocks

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


if __name__ == "__main__":
    unittest.main()
