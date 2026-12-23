"""The owner's content choices of 2026-12-23."""
import unittest

from helpers import Internet, fixture, read, run
from test_policy import Folder

from world_events import match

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


if __name__ == "__main__":
    unittest.main()
