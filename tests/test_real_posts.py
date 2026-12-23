"""Trimmed real NetBlocks posts that each taught a rule, and the count of updates that could not be sorted."""
import unittest

from helpers import build, fake_post, fixture
from world_events import render

NOW = "2026-12-21T18:00:00Z"


class RealPosts(unittest.TestCase):
    def test_each_post_is_read_as_its_lesson_says(self):
        for case in fixture("netblocks_real.json"):
            record = fake_post(case["text"])
            found = (record["kind"], [p["name"] for p in record["places"]],
                     record["cause"]["quote"] if record["cause"] else None)
            self.assertEqual(found, (case["kind"], case["places"], case["cause"]), case["why"])


class Updates(unittest.TestCase):
    def data(self, updates, alerts):
        events = [{"kind": "update"}] * updates + [{"kind": "outage"}] * alerts
        return {"updates": {"count": updates}, "events": events, "signals": [], "long_running": []}

    def test_an_update_is_never_hidden_by_a_calm_line(self):
        self.assertEqual(render._summary(self.data(1, 0)),
                         "NetBlocks posted 1 update that could not be sorted. No unexplained signals.")
        self.assertEqual(render._summary(self.data(2, 1)),
                         "1 alert. NetBlocks also posted 2 updates that could not be sorted. No unexplained signals.")
        self.assertEqual(render._summary(self.data(0, 0)), "No alerts. No unexplained signals.")


if __name__ == "__main__":
    unittest.main()
