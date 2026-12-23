"""What NetBlocks posted after an outage, what may be said about it being over, and countries in a lead-in."""
import tempfile
import unittest

from helpers import Internet, alert, fake_post, run
from world_events import match, render
from world_events.sources import netblocks

DOWN = "Metrics show a loss of connectivity in #Iraq amid exams"
BACK = "Internet connectivity has been partially restored in #Iraq. The rest is unclear."


def post(number, text, created):
    return {"id": str(number), "url": "https://mastodon.social/@netblocks/%d" % number, "created_at": created,
            "content": "<p>%s</p>" % text, "tags": []}


def told(number, text, hour):
    return netblocks.mention(str(number), "https://mastodon.social/@netblocks/%d" % number,
                             "2026-12-22T%02d:00:00Z" % hour, "<p>%s</p>" % text)


def outage(text=DOWN, hour=8):
    record = fake_post(text, "2026-12-22T%02d:00:00Z" % hour)
    return match.build([record], [], {}, match.parse_time("2026-12-22T23:00:00Z"))[0][0]


class Later(unittest.TestCase):
    def test_newest_three_about_the_same_place_and_nothing_else(self):
        event = outage()
        posts = [told(n, "Metrics show internet connectivity in #Iraq is at %d%%" % n, 8 + n) for n in (2, 3, 4, 5)]
        posts += [told(9, "Internet connectivity has been restored in #Iran", 20),
                  told(8, "Internet connectivity in #Iraq was stable", 7)]
        used = match.attach_later([event], posts)
        self.assertEqual([p["link"][-1] for p in event["later_posts"]], ["5", "4", "3"])
        self.assertEqual(len(used), 4)
        self.assertEqual(sorted(event["later_posts"][0]), ["link", "publisher", "quote", "said_by", "time"])
        self.assertEqual((event["ended"], event["cause"]["quote"]), (None, "amid exams"))

    def test_the_same_region_and_network_where_named(self):
        def fits(first, later):
            event = outage(first)
            match.attach_later([event], [told(2, later, 12)])
            return bool(event["later_posts"])

        kyiv = "Metrics show a loss of connectivity in Kyiv, #Ukraine"
        self.assertTrue(fits(kyiv, "Internet connectivity has been restored in Kyiv, #Ukraine"))
        self.assertTrue(fits(kyiv, "Internet connectivity has been restored in #Ukraine"))
        self.assertFalse(fits(kyiv, "Internet connectivity has been restored in Kharkiv, #Ukraine"))
        self.assertFalse(fits(DOWN, "Service is restored on the network of Korek in #Iraq after an internet outage"))

    def test_attached_posts_are_not_counted_and_the_line_follows_the_last_read(self):
        with tempfile.TemporaryDirectory() as folder:
            internet = Internet()
            internet.ioda = []
            internet.netblocks = [post(1, DOWN, "2026-12-22T08:00:00Z")]
            event = run(folder, internet, "2026-12-22T09:00:00Z")["events"]
            event = [e for e in event if e["kind"] == "outage"][0]
            self.assertEqual((event["later_posts"], event["no_report_allowed"], event["unchecked_since"]),
                             ([], True, None))
            self.assertIn("We have seen no report that it is over.", render._over(render.blocks(), event))

            internet.broken = {"netblocks": "timeout"}
            data = run(folder, internet, "2026-12-22T10:00:00Z")
            event = [e for e in data["events"] if e["kind"] == "outage"][0]
            self.assertEqual((event["no_report_allowed"], event["unchecked_since"]), (False, "2026-12-22T09:00:00Z"))
            words = render._over(render.blocks(), event)
            self.assertIn("We could not check since", words)
            self.assertNotIn("no report", words)

            internet.broken = {}
            internet.netblocks.insert(0, post(2, BACK, "2026-12-22T10:30:00Z"))
            data = run(folder, internet, "2026-12-22T11:00:00Z")
            event = [e for e in data["events"] if e["kind"] == "outage"][0]
            self.assertEqual([p["quote"] for p in event["later_posts"]],
                             ["Internet connectivity has been partially restored in #Iraq."])
            self.assertEqual((event["ended"], event["no_report_allowed"]), (None, False))
            self.assertEqual((data["updates"]["count"], [e for e in data["events"] if e["kind"] == "update"]), (0, []))
            words = render._over(render.blocks(), event)
            self.assertIn("NetBlocks posted again on ", words)
            self.assertNotIn("no report", words)


class Ageing(unittest.TestCase):
    def test_an_alert_still_open_after_a_week_is_in_a_closed_list(self):
        folded = render.blocks()["more_items"].template
        self.assertIn("<details>", folded)
        self.assertNotIn("<details open", folded)


class LeadIn(unittest.TestCase):
    def test_a_country_the_statement_does_not_name_is_left_out_or_the_post_is_an_update(self):
        record = fake_post("As Iran threatens to declare war on Northern Iraq, network data show internet "
                           "connectivity has been knocked out")
        self.assertEqual((record["kind"], record["places"]), ("update", []))
        record = fake_post("Network data show a disruption to internet connectivity in Kharkiv, #Ukraine, "
                           "following an assault by Russia targeting energy infrastructure")
        self.assertEqual([p["name"] for p in record["places"]], ["Kharkiv, Ukraine"])
        record = fake_post("Metrics show restrictions to Telegram in #Iraq and #Jordan")
        self.assertEqual(len(record["places"]), 2)


if __name__ == "__main__":
    unittest.main()
