"""Same event, only related, cause and false alarms."""
import unittest

from helpers import (alert, articles, at, build, fake_post, fixture, fixture_cloudflare, ioda_records,
                     post_record)
from world_events import match
from world_events.sources import cloudflare
from world_events.util import make_cause


def signals_from(name, now):
    return ioda_records(fixture(name)["data"], now)["records"]


class SameEvent(unittest.TestCase):
    def test_washington_netblocks_alone(self):
        explained, signals, _ = build([post_record("2026-12-21T16:22")], "2026-12-23T17:00:00Z")
        self.assertEqual(signals, [])
        event = explained[0]
        self.assertEqual(event["confidence"], "single_source")
        self.assertEqual([p["name"] for p in event["places"]], ["Washington, United States"])
        self.assertEqual(event["cause"]["quote"], "amid widespread power outages as a winter storm brings strong winds")
        self.assertEqual(event["start_kind"], "reported")
        self.assertEqual(event["score"]["total"], 50)

    def test_washington_does_not_absorb_an_oregon_signal(self):
        oregon = ioda_records([alert("region", "4449", "2026-12-21T15:00:00Z", 50, 200)], "2026-12-21T18:00:00Z")
        records = oregon["records"]
        explained, signals, _ = build([post_record("2026-12-21T16:22")] + records, "2026-12-21T18:00:00Z")
        self.assertEqual(records[0]["places"][0]["country"], "US")
        self.assertEqual((len(explained), len(signals)), (1, 1))

    def test_paraguay_merges(self):
        records = signals_from("ioda_paraguay.json", "2026-12-09T14:00:00Z")
        explained, signals, _ = build([post_record("2026-12-09T12:41")] + records, "2026-12-09T14:00:00Z")
        self.assertEqual((len(explained), len(signals)), (1, 0))
        self.assertEqual(explained[0]["confidence"], "multiple_sources")
        self.assertEqual(explained[0]["cause"]["quote"], "amid power outages during severe storms")

    def test_pavlodar_merges_although_the_post_came_late(self):
        records = signals_from("ioda_kazakhstan.json", "2026-12-12T23:00:00Z")
        explained, signals, _ = build([post_record("2026-12-12T22:49")] + records, "2026-12-12T23:00:00Z")
        self.assertEqual((len(explained), len(signals)), (1, 0))
        self.assertEqual(explained[0]["confidence"], "multiple_sources")
        self.assertIn("per the operator", explained[0]["cause"]["quote"])

    def test_late_post_reaches_back_only_to_the_same_named_region(self):
        records = signals_from("ioda_kazakhstan.json", "2026-12-12T23:00:00Z")
        elsewhere = fake_post("Internet connectivity was disrupted in #Kazakhstan's Akmola region earlier today "
                              "after a fault", "2026-12-12T22:49:00Z")
        _, signals, _ = build([elsewhere] + records, "2026-12-12T23:00:00Z")
        self.assertEqual(len(signals), 1)
        not_late = fake_post("Internet connectivity is down in #Kazakhstan's Pavlodar region", "2026-12-12T22:49:00Z")
        _, signals, _ = build([not_late] + records, "2026-12-12T23:00:00Z")
        self.assertEqual(len(signals), 1)

    def test_sri_lanka_merges(self):
        records = signals_from("ioda_srilanka.json", "2026-10-18T02:00:00Z")
        explained, signals, _ = build([post_record("2026-10-17T12:47")] + records, "2026-10-18T02:00:00Z")
        self.assertEqual((len(explained), len(signals)), (1, 0))
        self.assertEqual(explained[0]["confidence"], "multiple_sources")

    def test_two_argentine_provinces_stay_apart(self):
        records = signals_from("ioda_argentina_nigeria.json", "2026-12-23T12:00:00Z")
        _, signals, _ = build(records, "2026-12-23T12:00:00Z")
        for event in signals:
            regions = {p["region"] for p in event["places"]}
            self.assertFalse({"Entre Ríos", "Santa Cruz"} <= regions, regions)
        self.assertTrue(any("Entre Ríos" in e["title"] for e in signals))
        self.assertTrue(any("Santa Cruz" in e["title"] for e in signals))

    def test_two_netblocks_networks_stay_apart(self):
        a = fake_post("Metrics show a loss of connectivity on Alpha in #Iraq", number="1")
        b = fake_post("Metrics show a loss of connectivity on Bravo in #Iraq", number="2")
        self.assertEqual(len(build([a, b], "2026-12-21T17:00:00Z")[0]), 2)

    def test_a_platform_block_is_not_confirmed_by_a_measured_drop(self):
        post = post_record("2026-11-17T18:25")
        self.assertFalse(post["mergeable"])
        drop = ioda_records([alert("country", "IQ", "2026-11-17T18:00:00Z", 100, 400)], "2026-11-17T20:00:00Z")
        explained, signals, _ = build([post] + drop["records"], "2026-11-17T20:00:00Z")
        self.assertEqual(explained[0]["confidence"], "single_source")
        self.assertEqual(len(signals), 1)


class PossiblyRelated(unittest.TestCase):
    def washington(self, extra=()):
        return build([post_record("2026-12-21T16:22")], "2026-12-23T17:00:00Z", list(extra))[0][0]

    def test_storm_news_attaches_without_touching_cause_or_score(self):
        plain = self.washington()
        with_news = self.washington(articles())
        self.assertTrue(1 <= len(with_news["related_news"]) <= 3)
        self.assertEqual(plain["score"], with_news["score"])
        self.assertEqual(plain["cause"], with_news["cause"])
        self.assertEqual(plain["confidence"], with_news["confidence"])

    def test_news_never_fills_a_missing_cause(self):
        post = fake_post("Metrics show a decline in internet connectivity across western Washington state")
        event = build([post], "2026-12-21T20:00:00Z", articles())[0][0]
        self.assertTrue(event["related_news"])
        self.assertIsNone(event["cause"])

    def test_nigerian_terrorism_headline_does_not_appear(self):
        rows = [fixture("gdelt_rows.json")[-1]]
        self.assertIn("terrorist", rows[0]["title"])
        self.assertEqual(articles(rows), [])
        # Even with a topic tag, its headline is not about power or networks.
        rows[0] = dict(rows[0], themes="CYBER_ATTACK,1")
        self.assertEqual(articles(rows), [])

    def test_place_and_time_must_both_fit(self):
        found = articles()
        self.assertTrue(found)
        for change in ({"country": "CA"}, {"places": ["Oregon", "USOR"]},
                       {"seen": "2026-12-21T09:00:00Z"}, {"seen": "2026-12-22T17:00:00Z"}):
            moved = [dict(a, **change) for a in found]
            self.assertEqual(self.washington(moved)["related_news"], [], change)

    def test_one_per_near_identical_headline(self):
        found = articles()
        same = [dict(found[0], link=found[0]["link"] + str(i)) for i in range(5)]
        self.assertEqual(len(self.washington(same)["related_news"]), 1)


class Cause(unittest.TestCase):
    def test_needs_quote_name_and_link(self):
        link = "https://example.org/a"
        self.assertIsNotNone(make_cause("amid x", "NetBlocks", link))
        for parts in (("", "NetBlocks", link), ("amid x", "", link), ("amid x", "NetBlocks", None),
                      ("amid x", "NetBlocks", "javascript:alert(1)")):
            self.assertIsNone(make_cause(*parts))

    def test_build_fails_on_an_incomplete_cause(self):
        with self.assertRaises(ValueError):
            match.check_causes([{"id": "x", "cause": {"quote": "amid x", "said_by": "", "link": "https://a.b/"}}])

    def test_quote_is_the_posts_own_words(self):
        for created in ("2026-12-21T16:22", "2026-12-09T12:41", "2026-12-12T22:49", "2026-10-17T12:47",
                        "2026-11-23T18:29", "2026-11-18T17:20", "2026-10-08T01:22"):
            record = post_record(created)
            from world_events.sources.netblocks import plain
            from helpers import posts
            text = plain(posts(created)[0]["content"])
            self.assertIn(record["cause"]["quote"], text, created)
            self.assertTrue(record["places"], created)

    def test_notes_that_are_not_outages_are_left_out(self):
        self.assertIsNone(post_record("2026-12-09T01:21"))

    def test_a_quote_is_not_cut_at_an_abbreviation(self):
        self.assertIn("St. Petersburg", post_record("2026-10-18T01:46")["cause"]["quote"])

    def test_an_attacker_is_not_a_location(self):
        record = fake_post("Russia's spate of drone attacks on Ukraine has disrupted internet connectivity")
        self.assertEqual({p["country"] for p in record["places"]}, {"UA"})

    def test_a_town_is_not_a_network(self):
        record = fake_post("Metrics show a disruption to internet connectivity in Casablanca, #Morocco")
        self.assertIsNone(record["network"])
        self.assertEqual(post_record("2026-12-15T21:38")["network"], "Tigo")

    def test_places_come_from_before_the_cause(self):
        record = post_record("2026-10-24T14:50")
        self.assertEqual({p["country"] for p in record["places"]}, {"UA"})


class Cloudflare(unittest.TestCase):
    """Against the documentation's record. Not yet tried on live data."""

    def test_switched_off_without_a_key(self):
        self.assertFalse(cloudflare.enabled({}))
        self.assertFalse(cloudflare.enabled({"CLOUDFLARE_API_TOKEN": "  "}))

    def test_documented_record(self):
        record = cloudflare.normalize(fixture_cloudflare())
        self.assertEqual(record["places"][0]["country"], "UA")
        self.assertEqual(record["cause"]["quote"], "POWER_OUTAGE")
        self.assertEqual(record["origin"], "cloudflare")

    def test_unknown_is_not_a_cause(self):
        row = dict(fixture_cloudflare(), outage={"outageCause": "UNKNOWN", "outageType": "NATIONWIDE"})
        record = cloudflare.normalize(row)
        self.assertIsNone(record["cause"])
        event = build([record], "2022-10-25T12:00:00Z")[0][0]
        self.assertIsNone(event["cause"])

    def test_citing_netblocks_is_not_a_second_witness(self):
        row = dict(fixture_cloudflare(), linkedUrl="https://mastodon.social/@netblocks/1", locations=["US"],
                   startDate="2026-12-21T16:00:00Z", scope="Washington", endDate="2026-12-21T20:00:00Z")
        record = cloudflare.normalize(row)
        post = fake_post("Network data show a decline in internet connectivity in Washington state amid a winter storm",
                         created="2026-12-21T16:22:00Z")
        event = build([record, post], "2026-12-21T18:00:00Z")[0][0]
        self.assertEqual(len(event["reports"]), 2)
        self.assertEqual(event["confidence"], "single_source")


class FalseAlarms(unittest.TestCase):
    def test_the_62_country_burst(self):
        data = fixture("ioda_burst.json")["data"]
        self.assertGreaterEqual(len(data), 62)
        found = ioda_records(data, "2026-12-21T19:00:00Z")
        self.assertEqual(found["records"], [])
        self.assertEqual(found["open"], {})
        self.assertEqual(len(found["bursts"]), 1)

    def test_burst_is_ignored_even_when_the_drop_is_deep(self):
        alerts = [alert("country", c, "2026-12-21T17:00:00Z", 10, 300) for c in ("AD", "PY", "LK", "NG", "KZ")]
        self.assertEqual(ioda_records(alerts, "2026-12-21T19:00:00Z")["records"], [])
        self.assertEqual(len(ioda_records(alerts[:4], "2026-12-21T19:00:00Z")["records"]), 4)

    def test_limits(self):
        def found(value=50, normal=200, feed="bgp", back=None):
            alerts = [alert("country", "PY", "2026-12-21T10:00:00Z", value, normal, feed)]
            if back:
                alerts.append(alert("country", "PY", back, normal, normal, feed))
            return len(ioda_records(alerts, "2026-12-21T12:00:00Z")["records"])
        self.assertEqual(found(), 1)
        self.assertEqual(found(value=160), 0)                  # 80% of normal
        self.assertEqual(found(value=5, normal=39), 0)         # too small to judge
        self.assertEqual(found(feed="merit-nt"), 0)
        self.assertEqual(found(back="2026-12-21T10:30:00Z"), 0)  # under an hour
        self.assertEqual(found(back="2026-12-21T11:00:00Z"), 1)

    def test_signals_are_capped_and_old_ones_leave(self):
        drop = ioda_records([alert("country", "PY", "2026-12-21T10:00:00Z", 10, 200)], "2026-12-21T12:00:00Z")
        _, signals, _ = build(drop["records"], "2026-12-21T12:00:00Z")
        self.assertEqual(signals[0]["score"]["total"], 45)
        _, signals, long_running = build(drop["records"], "2026-12-30T12:00:00Z")
        self.assertEqual((len(signals), len(long_running)), (0, 1))
        ended = [dict(drop["records"][0], open=False, end="2026-12-21T14:00:00Z")]
        self.assertEqual(build(ended, "2026-12-30T12:00:00Z"), ([], [], []))


if __name__ == "__main__":
    unittest.main()
