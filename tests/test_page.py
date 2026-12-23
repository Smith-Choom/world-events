"""The page itself: every value escaped in every place it can land, the map, and the empty page."""
import copy
import datetime as dt
import html.parser
import json
import unittest

from helpers import NEW, Internet, fixture, read, run
from test_policy import ENV, Folder
from world_events import render, worldmap
from world_events.util import iso, parse_time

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
    def test_places_of_one_signal_that_would_overlap_share_a_marker_at_their_middle(self):
        merged = render._merged([("A", (100.0, 100.0)), ("B", (110.0, 100.0)), ("C", (400.0, 100.0))])
        self.assertEqual(merged, [(105.0, 100.0, ["A", "B"]), (400.0, 100.0, ["C"])])
        data = run(self.folder, Internet())
        data["events"], signal = [], data["signals"][0]
        data["signals"], data["long_running"] = [signal], []
        signal["places"] = [{"country": "US", "region": r, "name": r} for r in ("Connecticut", "Rhode Island")]
        page = render.page(data)
        self.assertEqual(page.count('<svg x="'), 1)
        self.assertIn('aria-label="Signal a: Connecticut, Rhode Island, ', page)
        self.assertIn("Connecticut; Rhode Island", page.split('<ul class="places">')[1])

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


def warnings(page):
    """How many lines the warning box was built with, not counting the browser's own old-page line."""
    box = page.split('<div class="warnings"')[1].split("</div>")[0]
    return box.count("<p>")


def sources_part(page):
    return page.split('<h2 id="h-sources">')[1].split("</section>")[0]


class Notices(Folder):
    def test_quiet_notes_sit_with_the_sources_and_the_top_only_points_to_them(self):
        internet = Internet()
        internet.ioda = fixture("ioda_burst.json")["data"]
        data = run(self.folder, internet, "2026-12-21T19:00:00Z")
        self.assertEqual(sorted(n["kind"] for n in data["notices"]), ["ioda_problem", "reset"])
        page = read(self.folder, "index.html")
        self.assertIn('<div class="warnings" hidden>', page)
        self.assertEqual(warnings(page), 0)
        self.assertIn('2 notes about the data. <a href="#sources">See sources</a>', page)
        self.assertIn("<b>History</b> was reset on", sources_part(page))
        self.assertIn("<b>IODA</b> appears to have had a measurement problem", sources_part(page))
        self.assertEqual(page.count("measurement problem"), 1)

    def test_the_ioda_note_drops_48_hours_after_the_faulty_minute(self):
        internet = Internet()
        internet.ioda = fixture("ioda_burst.json")["data"]
        data = run(self.folder, internet, "2026-12-21T19:00:00Z")
        minute = parse_time([n for n in data["notices"] if n["kind"] == "ioda_problem"][0]["time"])
        for after, kept in ((dt.timedelta(hours=47, minutes=59), True), (dt.timedelta(hours=48), False)):
            data = run(self.folder, internet, iso(minute + after))
            self.assertEqual("ioda_problem" in [n["kind"] for n in data["notices"]], kept, after)
            self.assertEqual("measurement problem" in read(self.folder, "index.html"), kept, after)

    def test_the_reset_note_drops_7_days_after_the_reset(self):
        run(self.folder, Internet())
        for now, kept in (("2026-12-30T16:59:00Z", True), ("2026-12-30T17:00:00Z", False)):
            run(self.folder, Internet("20261230163000"), now)
            self.assertEqual("was reset on" in read(self.folder, "index.html"), kept, now)

    def test_one_stale_source_is_one_line_at_the_top(self):
        internet = Internet()
        run(self.folder, internet)
        internet.broken["ioda"] = "403"
        run(self.folder, internet, "2026-12-23T20:30:00Z")
        page = read(self.folder, "index.html")
        self.assertIn('<div class="warnings" data-warn>', page)
        self.assertEqual(warnings(page), 1)
        self.assertIn("⚠ <b>IODA</b> is out of date since Dec 23, 12:00 PM Eastern.</p>", page)

    def test_all_down_for_days_is_still_one_line(self):
        internet = Internet()
        run(self.folder, internet)
        internet.broken = {n: "timeout" for n in ("netblocks", "ioda", "gdelt", "cloudflare") + NEW}
        data = run(self.folder, internet, "2026-12-27T18:00:00Z")
        self.assertGreater(len([n for n in data["notices"] if n["kind"] == "stale"]), 1)
        page = read(self.folder, "index.html")
        self.assertEqual(warnings(page), 1)
        self.assertIn("<b>No source answered</b>", page)
        self.assertNotIn("is out of date", sources_part(page).split("<ul")[0] + page.split("<main")[0].split("<nav")[1])


class Empty(Folder):
    def test_no_alerts_and_everything_down(self):
        internet = Internet()
        internet.broken = {n: "timeout" for n in ("netblocks", "ioda", "gdelt", "cloudflare") + NEW}
        run(self.folder, internet)
        page = read(self.folder, "index.html")
        self.assertIn("No alerts. No unexplained signals.", page)
        self.assertEqual(warnings(page), 1)
        self.assertIn("<b>No source answered</b> on the last try: NetBlocks, IODA, GDELT", page)
        self.assertIn("Nothing reported in the last 7 days.", page)
        self.assertNotIn('class="sheet"', page)
        self.assertNotIn("$", page)


if __name__ == "__main__":
    unittest.main()
