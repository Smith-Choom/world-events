"""The page itself: every value escaped, every link from the data, the map, and each state of the first screen."""
import base64
import copy
import hashlib
import html
import html.parser
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from helpers import NEW, Internet, fixture, read, run
from test_policy import ENV, Folder
from world_events import places, render, words, worldmap
from world_events.util import safe_url

BAD = '"\'><script>alert(1)</script><img src=x onerror=alert(2)> style="x" $pins {n} </svg>'
# Words the page chooses by, and times: these are never free text from a feed.
FIXED = {"kind", "confidence", "start_kind", "time_precision", "source", "time_kind", "started", "ended", "updated",
         "start", "end", "built_at", "seen", "time", "newest", "last_success", "since", "checked", "noticed",
         "advisory_date", "added", "due", "signed", "published", "action_date", "unchecked_since"}
ALLOWED_TAGS = set("""a article body br button dd defs details dialog div dl dt footer h1 h2 h3 head header html i li
link main meta p path script section span strong style summary svg title b ul use""".split())
BLOCKS = set("div dd dt h1 h2 h3 li p span strong summary button".split())
ALL_SOURCES = ("netblocks", "ioda", "gdelt", "cloudflare") + NEW


def state(name):
    return fixture(os.path.join("states", name + ".json"))


class Tags(html.parser.HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.tags, self.attributes, self.ids, self.hrefs, self.opens = [], set(), [], [], []
        self.text, self.hidden = [], 0
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag in ("style", "script", "svg"):
            self.hidden += 1
        for name, value in attrs:
            self.attributes.add(name)
            if name == "id":
                self.ids.append(value)
            if name == "href":
                self.hrefs.append(value)
            if name == "data-open":
                self.opens.append(value)

    def handle_endtag(self, tag):
        if tag in ("style", "script", "svg"):
            self.hidden -= 1
        if tag in BLOCKS:
            self.text.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def text(markup):
    """What a reader sees, in one line."""
    return re.sub(r" ([.,:])", r"\1", " ".join("".join(Tags(str(markup)).text).split()))


def part(page, ident):
    """The text of one panel."""
    start = page.index('id="%s"' % ident)
    start = page.rindex("<", 0, start)
    end = page.find('<section class="panel"', start + 10)
    return text(page[start:end if end > 0 else page.index("<dialog")])


def status(page):
    return text(page[page.index('<div class="status">'):page.index('<div class="rail">')])


def row(page, ident):
    start = page.index('<a class="row" href="#%s"' % ident)
    return text(page[start:page.index("</a>", start)])


def strip(page):
    start = page.index('<a class="strip"')
    return text(page[start:page.index("</a>", start)])


def spoil(value, key=""):
    """Every free string in the data replaced by a hostile one; every address by a script address."""
    if isinstance(value, dict):
        return {k: spoil(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [spoil(v, key) for v in value]
    if isinstance(value, str) and key not in FIXED:
        if key in ("link", "home", "maker_link", "restored"):
            return "javascript:alert(3)"
        return value if key in ("country", "name_of_source", "type", "status") else BAD + value
    return value


def everything():
    """Every kind of thing at once."""
    data = state("busy")
    data["events"] += [e for e in state("update")["events"] if e["kind"] == "update"]
    data["long_running"] = [copy.deepcopy(data["signals"][0]), copy.deepcopy(data["events"][-1])]
    for event in data["long_running"]:
        event["id"] += " again"
    return data


class Headline(unittest.TestCase):
    def test_an_outage_row_says_its_day(self):
        self.assertIn("Dec 21: Iraq.", row(render.page(only(outage(started="2026-12-21T16:22:00Z"))), "outages"))
        two = only(outage(started="2026-12-21T16:22:00Z"), outage(2, started="2026-12-23T03:00:00Z"))
        self.assertIn("The newest is from Dec 22.", row(render.page(two), "outages"))  # 10 PM Eastern

    def test_a_click_on_it_opens_what_it_is_about(self):
        def first(name, data=None):
            page = render.page(data or state(name))
            head = page[page.index("<h1>"):page.index("</h1>")]
            tags = Tags(page)
            self.assertLessEqual(set(re.findall('href="#([^"]+)"', head)), set(tags.ids), name)
            return re.findall('data-open="([^"]+)"', head)

        self.assertEqual(first("nothing"), [])
        self.assertRegex(first("index")[0], "^o-|^outages$|^t-|^cyber$")
        self.assertEqual(first("source-down"), ["about"])
        self.assertEqual(first("update"), ["cyber"])
        self.assertRegex(first("post", only(*[ev for ev in state("update")["events"] if ev["kind"] == "update"]))[0], "^u-")


class TopLine(unittest.TestCase):
    def test_the_sources_in_one_sentence(self):
        data = state("nothing")  # two of the eleven are not connected in this one
        self.assertIn("9 of 11 sources answered on the last try. The list says more about the others.", part(render.page(data), "about"))
        data["sources"] = [s for s in data["sources"] if s["enabled"]]
        self.assertIn("All 9 sources answered on the last try.", part(render.page(data), "about"))
        data["sources"][0]["error"] = "timeout"
        self.assertIn("8 of 9 sources answered on the last try.", part(render.page(data), "about"))

    def test_the_order_the_about_text_gives(self):
        """Take away what leads, one kind after the other."""
        self.assertIn("then an internet outage, a raised travel warning, security holes, a presidential order",
                      part(render.page(state("nothing")), "about"))
        data, seen = everything(), []
        for s in data["sources"]:
            s.update(stale=False, error=None)
        for kind in ("outage", "advisory", "exploited_flaw", "presidential"):
            head = render.page(data).split("<h1>")[1].split("</h1>")[0]
            seen.append(re.search('data-open="([a-z]+)', head).group(1))
            data["events"] = [ev for ev in data["events"] if ev["kind"] != kind]
        self.assertEqual([{"outages": "o"}.get(s, s) for s in seen], ["o", "t", "cyber", "washington"])


class Late(unittest.TestCase):
    def test_one_missed_try_is_not_told_as_a_long_silence(self):
        data = state("nothing")
        for s in data["sources"]:
            if s["name"] == "advisories":
                s.update(error="timeout", stale=False, last_success="2026-12-23T15:00:00Z")
        line = row(render.page(data), "travel")
        self.assertIn("The State Department did not answer on our last try. We last read it on Dec 23 at 10:00 AM Eastern.", line)
        next(s for s in data["sources"] if s["name"] == "advisories")["stale"] = True
        self.assertIn("The State Department has not answered since Dec 23 at 10:00 AM Eastern.", row(render.page(data), "travel"))

    def test_the_us_russia_row_counts_what_is_missing(self):
        gone = [{"name": n, "label": label, "side": "government", "since": "2026-12-23T15:00:00Z"}
                for n, label in (("doj", "US Justice Department"), ("ukgov", "UK government"))]
        for n, value in ((1, "1 source missing"), (2, "2 sources missing")):
            made = row(render.page(only(usru={"unread": gone[:n], "statements": []})), "usru")
            self.assertIn(value, made)
            self.assertIn("We could not read the US Justice Department", made)


class UsRussia(unittest.TestCase):
    def test_the_row_says_what_nobody_is_blamed_for(self):
        made = render.page(only(usru={"statements": []}))
        self.assertIn("No official blame We know of no government or court that has blamed today’s alerts", row(made, "usru"))

    def test_the_news_comes_before_how_we_look(self):
        made = render.page(only(usru={"statements": []}))
        self.assertIn('<details class="det"><summary>How we look for statements</summary>', made)
        said = part(made, "usru")
        self.assertLess(said.index("We know of no government"), said.index("How we look for statements"))
        self.assertLess(said.index("Russia’s own side is left out"), said.index("Security holes are looked up"))


class Escaping(unittest.TestCase):
    def test_hostile_values_everywhere_stay_text(self):
        bad = spoil(everything())
        for name, source in zip(("netblocks", "cisa"), bad["sources"]):
            source["name"] = name
        page = render.page(bad)
        found = Tags(page)
        self.assertEqual(set(found.tags) - ALLOWED_TAGS, set())
        self.assertEqual(found.tags.count("script"), 2)
        self.assertEqual(found.tags.count("style"), 1)
        self.assertEqual([a for a in found.attributes if a.startswith("on") or a == "style"], [])
        self.assertEqual([h for h in found.hrefs if "javascript" in h], [])
        self.assertIn("&lt;script&gt;alert(1)", page)
        self.assertNotIn("&amp;lt;", page)  # escaped once, not twice

    def test_outside_links_are_the_datas_own_and_marked(self):
        data = everything()
        page = render.page(data)
        allowed = set(re.findall(r'"(https?://[^"]+)"', json.dumps(data, ensure_ascii=False)))
        allowed |= {render.NATURAL_EARTH, render.CLOUDFLARE_LICENCE}
        outside = [h for h in Tags(page).hrefs if not h.startswith("#") and h.split("?")[0] not in ("style.css", "data.json", "how.html")]
        self.assertTrue(outside)
        self.assertEqual(set(outside) - allowed, set())
        for link in outside:
            self.assertTrue(safe_url(link, True), link)
        for anchor in re.findall(r'<a href="http[^>]*>.*?</a>', page):
            self.assertIn('target="_blank" rel="noopener noreferrer"', anchor)
            self.assertIn("(opens in a new tab)", anchor)

    def test_every_link_inside_the_page_leads_somewhere_and_no_address_is_twice(self):
        for data in [everything()] + [state(n) for n in ("index", "nothing", "same-event", "source-down")]:
            found = Tags(render.page(data))
            self.assertEqual({h[1:] for h in found.hrefs if h.startswith("#") and h != "#"} - set(found.ids), set())
            self.assertEqual(set(found.opens) - set(found.ids), set())
            self.assertEqual(len(found.ids), len(set(found.ids)))

    def test_the_only_inline_script_is_our_own_and_the_policy_names_it(self):
        with open(os.path.join(render.WEB, "first.js"), encoding="utf-8") as f:
            ours = f.read()
        digest = base64.b64encode(hashlib.sha256(ours.encode()).digest()).decode()
        for page in (render.page(state("busy")), render.page(spoil(everything())), render.how()):
            self.assertEqual(re.findall(r"<script>(.*?)</script>", page, re.S), [ours])
            self.assertEqual(re.findall(r"script-src ([^;]*);", page), ["'self' 'sha256-%s'" % digest])

    def test_the_overview_does_not_wait_for_the_script_file(self):
        for page in (render.page(state("busy")), render.how()):
            self.assertRegex(page, r'<script src="app\.js\?v=\w+" defer></script>')  # without "defer" nothing shows until it has come
            self.assertLess(page.index("<script>"), page.index("<link"))  # nor does the inline one wait for the style file

    def test_the_address_of_script_and_style_changes_with_the_file(self):
        """A browser may keep a file for ten minutes: under its old address it would run beside the new page."""
        with tempfile.TemporaryDirectory() as web, tempfile.TemporaryDirectory() as out:
            shutil.copytree(render.WEB, web, dirs_exist_ok=True)
            seen = []
            with mock.patch.object(render, "WEB", web):
                for change in (None, "app.js", "style.css"):
                    if change:
                        with open(os.path.join(web, change), "a", encoding="utf-8") as f:
                            f.write("/* changed */")
                    render.write(out, state("busy"))
                    marks = []
                    for page in ("index.html", "how.html"):
                        with open(os.path.join(out, page), encoding="utf-8") as f:
                            text = f.read()
                        marks.append(dict(re.findall(r'(?:src|href)="(app\.js|style\.css)\?v=(\w+)"', text)))
                    self.assertEqual(marks[0], marks[1])
                    for name, mark in marks[0].items():
                        with open(os.path.join(out, name), "rb") as f:
                            self.assertEqual(hashlib.sha256(f.read()).hexdigest()[:10], mark, name)
                    seen.append(marks[0])
        self.assertEqual([set(b.items()) - set(a.items()) == {(n, b[n])} for a, b, n in zip(seen, seen[1:], ("app.js", "style.css"))],
                         [True, True])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_script_waits_for_the_style_file(self):
        """Safari runs a deferred script before a slow style file has come: every marker would be put at 0."""
        program = """
let styled = process.argv[2] === 'styled', ran = 0;
const on = {}, link = {addEventListener: (n, f) => { on.link = f; }};
global.document = {readyState: 'interactive', documentElement: {classList: {add: () => { ran++; }}, dataset: {}},
                   querySelector: s => s === 'link' ? link : null, querySelectorAll: () => [], addEventListener: () => {}};
global.getComputedStyle = () => ({getPropertyValue: () => styled ? '#fff' : ''});
global.addEventListener = (n, f) => { on[n] = f; };
global.setInterval = () => {};
eval(require('fs').readFileSync(process.argv[1], 'utf8'));
const before = ran; if (on.link) { on.link(); on.load(); }
console.log(JSON.stringify([before, ran]));
"""
        for state_, expected in (("styled", [1, 1]), ("late", [0, 1])):
            done = subprocess.run(["node", "-e", program, os.path.join(render.WEB, "app.js"), state_], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout), expected, state_)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_answers_open_while_the_script_file_is_missing(self):
        program = """
const seen = {}, classes = new Set(), on = {};
const list = {add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c)};
global.document = {documentElement: {dataset: {}, classList: list}, addEventListener: (n, f) => { on[n] = f; }};
global.location = {search: '?size=3', hash: ''};
global.localStorage = {getItem: k => k === 'we-theme' ? 'dark' : '1'};
global.addEventListener = (n, f) => { on[n] = f; };
const link = {target: {closest: () => true, tagName: 'A'}}, script = {target: {tagName: 'SCRIPT'}}, js = () => classes.has('js');
const code = require('fs').readFileSync(process.argv[1], 'utf8');
eval(code); seen.start = [js(), document.documentElement.dataset.size, document.documentElement.dataset.theme];
on.click({target: {closest: () => null}}); seen.elsewhere = js();
on.click(link); seen.click = js();
eval(code); on.error(script); seen.error = js();
eval(code); classes.add('ready'); on.click(link); on.error(script); seen.ready = js();
console.log(JSON.stringify(seen));
"""
        done = subprocess.run(["node", "-e", program, os.path.join(render.WEB, "first.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"start": [True, "3", "dark"], "elsewhere": True, "click": False,
                                                   "error": False, "ready": True})

    def test_the_only_inline_style_is_the_one_the_policy_names(self):
        page = render.page(state("busy"))
        rules = re.search(r"<style>(.*?)</style>", page, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(rules.encode()).digest()).decode()
        self.assertIn("style-src 'self' 'sha256-%s'" % digest, page)
        self.assertRegex(rules, r"^(#pin\d+\{left:[\d.]+%;top:[\d.]+%\})+$")
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("unsafe-inline", page)
        self.assertRegex(page, r'<script src="app\.js\?v=\w+" defer></script>')
        self.assertNotRegex(page, r'\$[a-z]')


class Map(unittest.TestCase):
    def test_known_points(self):
        lon, lat = worldmap.point({"country": "US", "region": "Washington"})
        self.assertTrue(-125 < lon < -116 and 45 < lat < 50)
        self.assertTrue(worldmap.point({"country": "AE", "region": None}))
        self.assertIsNone(worldmap.point({"country": "US", "region": "Atlantis"}))
        self.assertIsNone(worldmap.point({"country": "XX", "region": None}))

    def test_no_position_means_no_marker_but_the_row_and_the_list_keep_the_place(self):
        data = state("index")
        data["signals"], data["long_running"] = [], []
        outage = next(e for e in data["events"] if e["kind"] == "outage")
        outage["places"] = [{"country": "US", "region": "Atlantis", "name": "Atlantis, United States"}]
        page = render.page(data)
        self.assertNotIn('class="pin', page)
        self.assertIn("Nothing to mark on the map right now.", page)
        self.assertIn("Atlantis, US", row(page, "outages"))
        self.assertIn("Atlantis, US", part(page, "outages"))

    def test_washington_is_said_as_the_state(self):
        page = render.page(state("index"))
        self.assertEqual(status(page).split(" First")[0], "Internet outage reported in Washington state, US")
        self.assertIn("<b>Washington state</b>", page)

    def test_plain_region_names(self):
        def name(country, region, full):
            return render.place_name({"country": country, "region": region, "name": full})
        self.assertEqual(name("HK", "Eastern", "Eastern, Hong Kong"), "Eastern district, Hong Kong")
        self.assertEqual(name("KE", "Western", "Western, Kenya"), "Western region, Kenya")
        self.assertEqual(name("US", "Ohio", "Ohio, United States"), "Ohio, US")
        self.assertEqual(name("NG", "Lagos", "Lagos, Nigeria"), "Lagos, Nigeria")
        self.assertEqual(name("IQ", None, "Iraq"), "Iraq")

    def test_no_heading_level_is_skipped(self):
        data = everything()
        data["guesses"] = {x["id"]: {"kind": "dip", "rule": 8, "tag": "", "step": "Cannot tell", "words": ""}
                           for x in data["signals"]}
        self.assertIn(words.T["guess.title"], part(render.page(data), "dips"))
        for made in (render.page(data), render.how()):
            levels = [int(n) for n in re.findall("<h([1-6])", made)]
            self.assertIn(2, levels)
            for before, level in zip([1] + levels, levels):
                self.assertLessEqual(level, before + 1)

    def test_a_dip_names_the_country_once(self):
        page = render.page(state("index"))
        self.assertNotIn("Hong Kong, Hong Kong", page)
        self.assertNotIn("Hong Kong in Hong Kong", page)
        self.assertIn("stopped responding in Eastern district, Hong Kong.", page)


class Washington(unittest.TestCase):
    def regions(self, sentence, tags=()):
        return [(p["country"], p["region"]) for p in places.find_places(sentence, list(tags))]

    def test_the_state_only_when_the_post_says_so(self):
        for sentence in ("a disruption in western Washington", "an outage in Washington state",
                         "across the state of Washington"):
            self.assertIn(("US", "Washington"), self.regions(sentence), sentence)
        for sentence, tags in (("officials in Washington said", ()), ("an outage", ("Washington",)),
                               ("an outage in Washington, D.C.", ("Washington",)),
                               ("an outage in northern Washington, D.C.", ())):
            self.assertNotIn(("US", "Washington"), self.regions(sentence, tags), sentence)


class FirstScreen(unittest.TestCase):
    """One state file for each case the reference shows."""

    def test_today(self):
        page = render.page(state("index"))
        self.assertIn("Internet outage reported in Washington state, US", status(page))
        self.assertIn("internet drops, cause unknown", strip(page))
        self.assertIn("No new alerts", render.page(state("nothing")))

    def test_several_outages_a_raised_warning_and_related_news(self):
        page = render.page(state("busy"))
        self.assertIn("3 internet outages reported in the last 7 days", status(page))
        self.assertIn("The US also raised its travel warning for Ecuador.", status(page))
        self.assertIn("1 raised Ecuador went up to Level 3", row(page, "travel"))
        self.assertIn("2 news stories may be about this.", part(page, "outages"))
        self.assertIn("Possibly related news", part(page, "outages"))
        self.assertIn("NetBlocks posted that service is back", part(page, "outages"))
        self.assertIn("Travel warning raised for Ecuador", part(page, "travel"))

    def test_an_update_is_never_hidden_by_a_calm_line(self):
        page = render.page(state("update"))
        self.assertIn("No internet outage is confirmed. NetBlocks posted 1 update.", status(page))
        self.assertIn("No outage confirmed", row(page, "outages"))
        self.assertNotIn("None reported", row(page, "outages"))

    def test_a_later_post(self):
        page = render.page(state("later-post"))
        self.assertIn("NetBlocks posted again", status(page))
        self.assertNotIn("no report that it is over", status(page))
        self.assertIn("NetBlocks posted again on Dec 23 at 9:05 AM Eastern:", part(page, "outages"))
        self.assertIn("NetBlocks’ newer post of Dec 23", part(page, "outages"))

    def test_two_that_may_be_one(self):
        page = render.page(state("same-event"))
        self.assertIn("2 of them may be the same event.", status(page))
        self.assertIn("This may be the same event as Internet outage in", part(page, "outages"))
        self.assertIn("May be the same event as", part(page, "outages"))

    def test_nothing(self):
        page = render.page(state("nothing"))
        self.assertIn("No new alerts right now", status(page))
        self.assertIn("Every connected source answered.", status(page))
        self.assertIn("None reported", row(page, "outages"))
        self.assertIn("No new ones", row(page, "cyber"))
        self.assertIn("No internet drops with an unknown cause", strip(page))
        self.assertIn("What is a drop?", strip(page))

    def test_a_silent_source(self):
        page = render.page(state("source-down"))
        self.assertIn("We could not check for internet outages", status(page))
        self.assertIn("NetBlocks has not answered since Dec 23 at 9:12 AM Eastern.", status(page))
        self.assertIn("Could not check", row(page, "outages"))
        self.assertIn("so newer items may be missing", part(page, "outages"))


def only(*events, **lists):
    """Today's sources with nothing in them but what is given."""
    data = state("nothing")
    data["events"], data["military"] = list(events), []
    data.update(lists)
    return data


def event(kind, number=1, **values):
    base = {"id": "made-up:%s:%d" % (kind, number), "kind": kind, "started": "2026-12-22T10:00:00Z",
            "score": {"base": 40, "total": 40}, "places": [], "reports": [], "reported_by": ["NetBlocks"]}
    base.update(values)
    return base


def outage(number=1, place=("IQ", None, "Iraq"), **values):
    base = dict(places=[dict(zip(("country", "region", "name"), place))] if place else [], cause=None,
                start_kind="started", open=False, ended=None, time_precision="minute", confidence="single_source",
                reports=[{"source": "netblocks", "link": "https://example.org/p%d" % number}])
    base.update(values)
    return event("outage", number, **base)


def travel(level, before, number=1):
    return event("advisory", number, country="Ecuador", level=level, previous_level=before, cause=None,
                 advisory_date="2026-12-22", noticed="2026-12-23T10:00:00Z", link="https://example.org/t",
                 places=[{"country": "EC", "region": None, "name": "Ecuador"}])


def order(signed="2026-12-18", kind="Executive Order", national=True):
    return event("presidential", title="Securing the Grid", publisher="Federal Register",
                 link="https://example.org/o",
                 document={"signed": signed, "published": "2026-12-22", "type": kind, "national_security": national})


def bill(status="passed"):
    return event("congress", bill={"status": status, "title": "Cyber Act", "code": "H.R. 1", "action_date": "2026-12-22"},
                 link="https://example.org/b")


def flaw(what="Quantum CatDV has a hole.", maker="Quantum", product="CatDV", action="Apply mitigations.",
         link="https://example.org/fix", ransomware=False):
    return {"cve": "CVE-2026-1", "name": "A hole", "what": what, "maker": maker, "product": product,
            "added": "2026-12-22", "due": "2026-12-26", "required_action": action, "maker_link": link,
            "link": link or "https://example.org/kev", "ransomware": ransomware}


def flaws(*items):
    return event("exploited_flaw", flaws=list(items))


class Sentences(unittest.TestCase):
    """Every template with a condition, most of which no reference page shows."""

    def said(self, data):
        return text(render.page(data))

    def test_one_outage_with_no_place(self):
        page = render.page(only(outage(place=None, start_kind="reported")))
        self.assertIn("Internet outage reported First reported", status(page))
        self.assertIn("Place not given", row(page, "outages"))
        self.assertIn("The report names no place.", part(page, "outages"))

    def test_one_outage_that_began_and_ended(self):
        page = render.page(only(outage(ended="2026-12-22T12:00:00Z")))
        self.assertIn("It began on Dec 22 at 5:00 AM Eastern.", status(page))
        self.assertIn("It ended on Dec 22 at 7:00 AM Eastern.", status(page))

    def test_whether_it_is_over(self):
        for values, sentence in (
                (dict(open=True), "It was still going when we last checked."),
                (dict(no_report_allowed=True), "We have seen no report that it is over."),
                (dict(unchecked_since="2026-12-23T09:00:00Z"),
                 "We could not check for newer posts since Dec 23 at 4:00 AM Eastern.")):
            page = render.page(only(outage(**values)))
            self.assertIn(sentence, status(page), values)
            self.assertIn(sentence, part(page, "outages"), values)
        # Neither allowed nor unchecked: nothing is claimed either way.
        page = render.page(only(outage(no_report_allowed=False)))
        self.assertNotIn("over", status(page))

    def test_later_posts_win_and_an_unsafe_one_is_dropped(self):
        post = {"said_by": "NetBlocks", "time": "2026-12-23T09:00:00Z", "quote": "Service is back.",
                "link": "https://example.org/later"}
        page = render.page(only(outage(no_report_allowed=True, later_posts=[post])))
        self.assertIn("NetBlocks posted again", status(page))
        self.assertNotIn("We have seen no report", self.said(only(outage(no_report_allowed=True, later_posts=[post]))))
        page = render.page(only(outage(no_report_allowed=True, later_posts=[dict(post, link="javascript:x")])))
        self.assertNotIn("posted again", page)

    def test_causes(self):
        cause = {"said_by": "NetBlocks", "quote": "amid protests", "link": "https://example.org/c"}
        page = part(render.page(only(outage(cause=cause))), "outages")
        self.assertIn("NetBlocks says: “amid protests”", page)
        self.assertIn("It does not prove the cause.", page)
        self.assertIn("See what NetBlocks cites", page)
        cloudflare = {"said_by": "Cloudflare Radar", "quote": "CABLE_CUT", "link": "https://example.org/c"}
        report = [{"source": "cloudflare", "link": "https://example.org/r"}]
        page = part(render.page(only(outage(cause=cloudflare, reports=report, reported_by=["Cloudflare Radar"]))),
                    "outages")
        self.assertIn("Cloudflare Radar lists it as: “Cable cut”", page)
        self.assertIn("Read the record at Cloudflare Radar", page)
        self.assertNotIn("It does not prove the cause.", page)
        self.assertIn("We have found no reported cause yet.", part(render.page(only(outage())), "outages"))

    def test_how_sure_and_narrower(self):
        page = part(render.page(only(outage(confidence="multiple_sources", narrower=True,
                                            reported_by=["NetBlocks", "Cloudflare Radar"]))), "outages")
        self.assertIn("2 organizations have reported it: NetBlocks and Cloudflare Radar.", page)
        self.assertIn("Somewhere in Iraq. The post names a place we cannot put on the map.", page)

    def test_more_than_three_places_and_all_the_same(self):
        many = [outage(n, ("NG", "Lagos", "Lagos, Nigeria"), possibly_same=["made-up:outage:%d" % (n % 5 + 1)])
                for n in range(1, 6)]
        page = render.page(only(*many))
        self.assertIn("Lagos (Nigeria), Lagos (Nigeria), Lagos (Nigeria) and 2 more.", row(page, "outages"))
        self.assertIn("They may be the same event.", status(page))

    def test_an_old_outage_still_going(self):
        old = outage(open=True, long_running=True)
        page = render.page(only(long_running=[old]))
        self.assertIn("No new ones Iraq. Going on for more than a week.", row(page, "outages"))
        self.assertIn("Going on for more than a week.", part(page, "outages"))
        self.assertIn('class="pin al"', page)
        self.assertNotIn("None reported", row(page, "outages"))

    def test_travel_raised_lowered_and_changed(self):
        page = render.page(only(travel(3, 2)))
        self.assertIn("The US raised its travel warning for Ecuador From Level 2 to Level 3", status(page))
        self.assertIn("Travel warning raised for Ecuador", part(page, "travel"))
        self.assertIn("No reason found in the notice.", part(page, "travel"))
        page = render.page(only(travel(1, 2)))
        self.assertIn("1 lowered Ecuador went down to Level 1: “Exercise Normal Precautions”.", row(page, "travel"))
        self.assertIn("Travel warning lowered for Ecuador", part(page, "travel"))
        self.assertIn("No new alerts", status(page))
        self.assertNotIn('class="pin', page)
        page = render.page(only(travel(3, None)))
        self.assertIn("1 change Ecuador is now at Level 3", row(page, "travel"))
        self.assertIn("Travel warning changed for Ecuador", part(page, "travel"))
        self.assertIn("The State Department has Ecuador at Level 3", part(page, "travel"))
        self.assertIn("2 changes", row(render.page(only(travel(3, 2), travel(1, 2, 2))), "travel"))

    def test_no_travel_change_says_since_when(self):
        data = only()
        data["advisories"] = {"since": "2026-12-23T12:00:00Z"}
        self.assertIn("since we started comparing on Dec 23.", row(render.page(data), "travel"))
        data["advisories"] = {"since": "2026-12-01T12:00:00Z"}
        self.assertIn("No country’s warning level has changed in the last 7 days.", row(render.page(data), "travel"))

    def test_orders_and_bills(self):
        page = render.page(only(order()))
        self.assertIn("The President signed “Securing the Grid”", status(page))
        self.assertIn("1 order The President signed “Securing the Grid” on Dec 18.", row(page, "washington"))
        self.assertIn("The President signed this order on Dec 18.", part(page, "washington"))
        page = render.page(only(order(None, "Memorandum")))
        self.assertIn("New from the President: “Securing the Grid”", status(page))
        self.assertIn("1 document New from the President", row(page, "washington"))
        self.assertIn("This document was published on Dec 22.", part(page, "washington"))
        self.assertIn("Memorandum, published Dec 22.", part(page, "washington"))
        page = render.page(only(order(kind="Proclamation")))
        self.assertIn("The President signed this document on Dec 18.", part(page, "washington"))
        for step, sentence in words.STEPS.items():
            page = render.page(only(bill(step)))
            self.assertIn("1 bill A security bill %s: Cyber Act." % sentence, row(page, "washington"))
        self.assertIn("1 order, 1 bill", row(render.page(only(order(), bill())), "washington"))

    def test_congress_not_connected_is_said(self):
        page = render.page(only())
        self.assertIn("We cannot check Congress right now.", row(page, "washington"))
        data = only()
        for source in data["sources"]:
            source.update(enabled=True, last_success=data["built_at"])
        self.assertNotIn("We cannot check Congress right now.", render.page(data))

    def test_security_holes(self):
        ios = "Apple iOS and iPadOS has a hole."
        apple = dict(what=ios, maker="Apple", product="iOS", link="https://support.apple.com/x",
                     action="Apply the update.")
        page = render.page(only(flaws(flaw(**apple))))
        self.assertIn("Hackers are using a known security hole CISA added it", status(page))
        self.assertIn("One is in iPhones and iPads.", row(page, "cyber"))
        self.assertIn("If you use an iPhone or iPad, install the latest update.", part(page, "cyber"))
        self.assertIn("Use in ransomware: not known, says CISA.", part(page, "cyber"))
        # Not an update page, or CISA asks for something else: the maker's instructions, nothing more.
        for change in (dict(link="https://example.org/x"), dict(action="Discontinue use."), dict(link="")):
            page = part(render.page(only(flaws(flaw(**dict(apple, **change))))), "cyber")
            self.assertNotIn("install the latest update", page, change)
            self.assertIn("If you use an iPhone or iPad, follow the maker’s instructions.", page, change)
        self.assertIn("Find it in CISA’s list", part(render.page(only(flaws(flaw(**dict(apple, link=""))))), "cyber"))
        two = flaws(flaw(**apple), flaw(ransomware=True, **apple), flaw())
        page = render.page(only(two))
        self.assertIn("Hackers are using 3 known security holes", status(page))
        self.assertIn("Some are in iPhones and iPads.", row(page, "cyber"))
        self.assertIn("1 more, in software for organizations", part(page, "cyber"))
        self.assertIn("Use in ransomware: known", part(page, "cyber"))
        page = render.page(only(flaws(flaw())))
        self.assertIn("All are in software for organizations.", row(page, "cyber"))
        self.assertIn("1 in software for organizations", part(page, "cyber"))

    def test_a_product_not_in_the_table_is_never_given_a_user(self):
        page = render.page(only(flaws(flaw("Zed Router has a hole.", "Zed", "Router"))))
        self.assertIn("Security holes that hackers are using.", row(page, "cyber"))
        self.assertNotIn("organizations", row(page, "cyber"))
        self.assertIn("1 in other software", part(page, "cyber"))
        self.assertIn("If you use Zed Router, follow the maker’s instructions.", part(page, "cyber"))

    def test_a_long_list_shows_eight_and_a_button(self):
        page = render.page(only(*[outage(n) for n in range(1, 11)]))
        self.assertIn(">Show all 10</button>", page)
        self.assertEqual(page.count('<li class="x" tabindex="-1">'), 2)
        self.assertNotIn(">Show all", render.page(only(outage())))

    def test_dips_over_and_still_going(self):
        data = state("index")
        for dip in data["signals"]:
            dip.update(open=False, ended="2026-12-23T16:00:00Z")
        self.assertIn("All of them are over.", strip(render.page(data)))
        data["signals"] = data["signals"][:1]
        page = render.page(data)
        self.assertIn("1 internet drop, cause unknown In 1 country.", strip(page))
        self.assertIn("It began", part(page, "dips"))
        self.assertIn("and lasted about", part(page, "dips"))
        self.assertEqual([render.length("2026-12-23T10:00:00Z", "2026-12-23T%s:00Z" % end)
                          for end in ("10:20", "11:10", "15:00")], ["20 minutes", "1 hour", "5 hours"])

    def test_notes_about_today_and_old_page_line(self):
        data = only()
        data["notices"] = [{"kind": "reset", "time": "2026-12-23T10:00:00Z"},
                           {"kind": "ioda_problem", "time": "2026-12-22T02:45:00Z", "countries": 61},
                           {"kind": "stale", "source": "IODA", "time": None}]
        about = part(render.page(data), "about")
        self.assertIn("This page began collecting on Dec 23 at 5:00 AM Eastern.", about)
        self.assertIn("61 countries seemed to have a drop in the same minute.", about)
        self.assertIn("IODA has not answered yet.", about)
        page = render.page(data)
        self.assertIn('<p hidden class="band" data-old="%s" data-hours="2">' % data["built_at"], page)
        self.assertIn("If that is more than 2 hours ago, this page is out of date.", page)


class ThroughThePipeline(Folder):
    def test_one_failed_source_on_the_first_run(self):
        internet = Internet()
        internet.broken = {"netblocks": "timeout"}
        internet.ioda = []
        run(self.folder, internet, env=ENV)
        page = read(self.folder, "index.html")
        self.assertIn("We could not check for internet outages", status(page))
        self.assertIn("NetBlocks has not answered yet.", status(page))
        self.assertIn("Could not check", row(page, "outages"))
        self.assertNotIn("Every connected source answered", page)
        self.assertNotIn("None reported.", part(page, "outages"))

    def test_data_gone_stale(self):
        internet = Internet()
        run(self.folder, internet)
        internet.broken = {n: "timeout" for n in ALL_SOURCES}
        run(self.folder, internet, "2026-12-27T18:00:00Z")
        page = read(self.folder, "index.html")
        self.assertIn("NetBlocks has not answered since Dec 23 at 12:00 PM Eastern.", status(page))
        for name in ("netblocks", "ioda", "cisa", "advisories"):
            self.assertIn("so newer items may be missing", text(page), name)
        self.assertNotIn("Every connected source answered", page)

    def test_everything_down_and_nothing_remembered(self):
        internet = Internet()
        internet.broken = {n: "timeout" for n in ALL_SOURCES}
        run(self.folder, internet)
        page = read(self.folder, "index.html")
        self.assertIn("We could not check 3 of our sources", status(page))
        for ident in ("outages", "cyber", "travel"):
            self.assertIn("Could not check", row(page, ident))
        self.assertIn("We could not check for internet drops", strip(page))


if __name__ == "__main__":
    unittest.main()
