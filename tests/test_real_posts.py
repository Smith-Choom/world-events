"""Trimmed real NetBlocks posts that each taught a rule, and the count of updates that could not be sorted."""
import unittest

from helpers import build, fake_post, fixture
from test_page import only, outage, row, state, status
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
    def page(self, updates, alerts):
        said = next(e for e in state("update")["events"] if e["kind"] == "update")
        posts = [dict(said, id="%s %d" % (said["id"], n)) for n in range(updates)]
        return render.page(only(*posts + [outage(n) for n in range(alerts)], updates={"count": updates}))

    def test_an_update_is_never_hidden_by_a_calm_line(self):
        self.assertIn("NetBlocks posted 1 update", status(self.page(1, 0)))
        self.assertNotIn("No new alerts", status(self.page(1, 0)))
        self.assertIn("NetBlocks also posted 2 updates.", row(self.page(2, 1), "outages"))
        self.assertIn("No new alerts", status(self.page(0, 0)))


if __name__ == "__main__":
    unittest.main()
