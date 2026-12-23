"""An outage only when a post says service is down now; a cause only from outside the service; merge only when sure."""
import unittest

from helpers import alert, build, fake_post, ioda_records
from world_events import render
from world_events.sources import netblocks

NOW = "2026-12-21T18:00:00Z"


def drop(country):
    found = alert("country", country, "2026-12-21T14:00:00Z", 40, 100, "ping-slash24")
    return ioda_records([found], NOW)["records"][0]


def merged(text, country):
    events = build([fake_post(text), drop(country)], NOW)
    found = [e for part in events for e in part]
    return any(e["confidence"] == "multiple_sources" for e in found)


class Kinds(unittest.TestCase):
    def test_service_back_or_unclear_is_never_an_outage(self):
        for text in (
                "Connectivity is now at normal levels in #Gabon, ending a three-day election shutdown",
                "Internet connectivity levels have stabilized in #Venezuela after yesterday's power outage",
                "The internet shutdown in #Iraq has been lifted after exams ended",
                "Update: #Ethiopia is once again connected to the global internet after two weeks",
                "#Uganda ends five-day internet shutdown as results are announced",
                "Officials in #Cameroon deny plans to restrict the internet during the vote",
                "A court in #Uganda has ruled that last year's internet shutdown was unlawful"):
            record = fake_post(text)
            self.assertEqual(record["kind"], "update", text)
            self.assertIsNone(record["cause"], text)
            self.assertTrue(record["title"].startswith("NetBlocks posted an update about internet service"), text)

    def test_an_update_is_not_counted_and_ends_nothing(self):
        down = fake_post("Internet disrupted across #Iraq", "2026-12-21T10:00:00Z", "1")
        update = fake_post("The internet shutdown in #Iraq has been lifted after exams ended", number="2")
        netblocks.end_restored([down, update], [])
        self.assertIsNone(down["end"])
        events = [e for part in build([down, update], NOW) for e in part]
        self.assertEqual(sorted(e["kind"] for e in events), ["outage", "update"])

    def test_still_down_is_an_outage(self):
        for text in (
                "Internet has gone down again in #Iraq just hours after service was restored",
                "Connectivity in #Gabon has not returned to normal, three days after the election shutdown began",
                "A nationwide internet shutdown is now in effect in #Cameroon",
                "Sudatel customers in #Sudan have been offline since this morning"):
            self.assertEqual(fake_post(text)["kind"], "outage", text)


class Causes(unittest.TestCase):
    def test_service_or_time_is_not_a_cause(self):
        for text in (
                "Internet has gone down again in #Iraq just hours after service was restored",
                "Connectivity in #Gabon has not returned to normal, three days after the election shutdown began",
                "⚠️ Confirmed: Live metrics show a nationwide internet blackout in #Syria as exams begin"):
            record = fake_post(text)
            self.assertIsNone(record["cause"], text)
            self.assertIn(record["said"]["quote"][-20:], text)

    def test_something_outside_is(self):
        record = fake_post("Orange Mali reports its internet service is down in #Mali because of a damaged cable")
        self.assertEqual(record["cause"]["quote"], "because of a damaged cable")


class Merges(unittest.TestCase):
    def test_the_whole_country_merges(self):
        self.assertTrue(merged("Internet connectivity has collapsed in #Iraq", "IQ"))

    def test_anything_narrower_or_unsure_does_not(self):
        for text, country in (
                ("Outage on Korek Telecom in #Iraq; other networks not affected", "IQ"),
                ("Internet disrupted in Basra, #Iraq after a fiber cut", "IQ"),
                ("Internet disrupted in #Iraq and #Syria as exams begin", "SY"),
                ("Orange Mali reports its internet service is down in #Mali because of a damaged cable", "ML")):
            self.assertFalse(merged(text, country), text)
            events = [e for part in build([fake_post(text), drop(country)], NOW) for e in part]
            self.assertTrue(any(e["possibly_same"] for e in events), text)

    def test_a_town_we_cannot_place_shows_the_words(self):
        event = build([fake_post("Internet disrupted in Basra, #Iraq after a fiber cut")], NOW)[0][0]
        self.assertTrue(event["narrower"])
        data = {"built_at": NOW, "sources": [], "events": [event], "signals": [], "long_running": []}
        self.assertIn("Somewhere in Iraq. The post names a place we cannot put on the map.",
                      render.Page(data).outage(event))


if __name__ == "__main__":
    unittest.main()
