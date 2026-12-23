"""The page itself: every value escaped in every place it can land, the map, and the empty page."""
import copy
import html.parser
import json
import unittest

from helpers import NEW, Internet, read, run
from test_policy import ENV, Folder
from world_events import render, worldmap

BAD = '"\'><script>alert(1)</script><img src=x onerror=alert(2)> style="x" $items </svg>'
# Words the page chooses by, and times: these are never free text from a feed.
FIXED = {"kind", "confidence", "start_kind", "time_precision", "source", "time_kind", "started", "ended", "updated",
         "start", "end", "built_at", "seen", "time", "newest", "last_success"}
ALLOWED_TAGS = set("""a article aside body b br button circle defs details div dl dt dd footer h1 h2 h3 h4 head header html
li link main meta nav ol p path q rect script section span strong summary svg text time title ul use""".split())


class Tags(html.parser.HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.tags, self.attributes, self.ids, self.hrefs = [], set(), [], []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            self.attributes.add(name)
            if name == "id":
                self.ids.append(value)
            if name == "href":
                self.hrefs.append(value)


def spoil(value, key=""):
    """Every free string in the data replaced by a hostile one; every address by a script address."""
    if isinstance(value, dict):
        return {k: spoil(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [spoil(v, key) for v in value]
    if isinstance(value, str) and key not in FIXED:
        return "javascript:alert(3)" if key in ("link", "home") else BAD + value
    return value


class Escaping(Folder):
    def test_hostile_values_everywhere_stay_text(self):
        data = run(self.folder, Internet(), env=ENV)
        data["long_running"] = [copy.deepcopy(data["signals"][0]), copy.deepcopy(data["events"][0])]
        for event in data["long_running"]:
            event["id"] += " again"
        bad = spoil(data)
        for event in bad["events"] + bad["signals"] + bad["long_running"]:
            for place in event["places"]:  # keep the country, so the marker is still drawn
                place["country"] = "US"
                place["region"] = None
        page = render.page(bad)
        found = Tags(page)
        self.assertEqual(set(found.tags) - ALLOWED_TAGS, set())
        self.assertEqual(found.tags.count("script"), 1)
        self.assertEqual([a for a in found.attributes if a.startswith("on") or a == "style"], [])
        self.assertEqual([h for h in found.hrefs if h.startswith("javascript")], [])
        self.assertIn('aria-label="Alert 1: &quot;&#x27;&gt;&lt;script&gt;', page)
        self.assertEqual(len(found.ids), len(set(found.ids)))
        for ident in found.ids:
            self.assertNotIn("script>", ident)

    def test_every_link_inside_the_page_leads_somewhere(self):
        run(self.folder, Internet(), env=ENV)
        found = Tags(read(self.folder, "index.html"))
        self.assertEqual({h[1:] for h in found.hrefs if h.startswith("#")} - set(found.ids), set())


class Map(Folder):
    def test_markers_only_where_the_place_is_known_and_all_are_said_in_words(self):
        data = run(self.folder, Internet())
        page = render.page(data)
        self.assertIn('<svg x="', page)
        self.assertIn("no place, so", page)
        self.assertIn("Washington, United States", page.split('<ul class="places">')[1])
        nowhere = copy.deepcopy(data)
        for event in nowhere["events"] + nowhere["signals"]:
            for place in event["places"]:
                place["region"] = "Atlantis"
        page = render.page(nowhere)
        self.assertNotIn('<svg x="', page)
        self.assertIn("position not known, so not marked", page)

    def test_known_points(self):
        lon, lat = worldmap.point({"country": "US", "region": "Washington"})
        self.assertTrue(-125 < lon < -116 and 45 < lat < 50)
        self.assertTrue(worldmap.point({"country": "AE", "region": None}))
        self.assertIsNone(worldmap.point({"country": "US", "region": "Atlantis"}))
        self.assertIsNone(worldmap.point({"country": "XX", "region": None}))


class Empty(Folder):
    def test_no_alerts_and_everything_down(self):
        internet = Internet()
        internet.broken = {n: "timeout" for n in ("netblocks", "ioda", "gdelt", "cloudflare") + NEW}
        run(self.folder, internet)
        page = read(self.folder, "index.html")
        self.assertIn("No source answered on the last try, so things may be missing from this page. "
                      "No alerts. No unexplained signals.", page)
        self.assertIn("Nothing reported in the last 7 days.", page)
        self.assertNotIn('class="sheet"', page)
        self.assertNotIn("$", page)


if __name__ == "__main__":
    unittest.main()
