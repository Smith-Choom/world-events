"""One test for each fault found in the two reviews of 2026-12-23. Made-up data only; each fails without its fix."""
import copy
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest
from unittest import mock

from helpers import HERE, NOW, Internet, alert, at, body, feed, fixture_cloudflare, read, run
from test_page import part, row, state, strip, text
from test_policy import Folder
from world_events import guess, pipeline, render, state as memory
from world_events.util import iso

ROOT = os.path.join(HERE, "..")
KEYS = {"CLOUDFLARE_API_TOKEN": "x", "CONGRESS_API_KEY": "y"}


class Orders(Folder):
    def test_ordinary_orders_left_off_are_not_denied(self):
        internet = Internet()
        order = internet.fedreg["results"][0]
        internet.fedreg = {"results": [dict(order, title="Closing of Federal Offices on December 24, 2026",
                                            subtype="Executive Order", publication_date="2026-12-22")]}
        data = run(self.folder, internet)
        self.assertEqual([e for e in data["events"] if e["kind"] == "presidential"], [])
        page = read(self.folder, "index.html")
        self.assertIn("No new security orders", row(page, "washington"))
        self.assertNotIn("No new orders", text(page))


def bill(number, title, day, action, congress):
    return {"congress": congress, "type": "HR", "number": str(number), "title": title,
            "latestAction": {"actionDate": day, "text": action}}


class TwoCongresses(Internet):
    """Congress.gov with a list and details for each Congress. Both use the same bill numbers."""

    def __init__(self, old=(), new=(), new_area="Armed Forces and National Security"):
        super().__init__()
        self.lists, self.new_area = {119: list(old), 120: list(new)}, new_area

    def __call__(self, url, headers=None, **kw):
        found = re.search(r"api\.congress\.gov/v3/bill/(\d+)(?:/hr/(\d+))?(/titles)?", url)
        if not found:
            return super().__call__(url, headers, **kw)
        self.asked.append((url, headers or {}))
        congress, number = int(found.group(1)), found.group(2)
        if found.group(3):
            return 200, body({"titles": []})
        if number:
            area = self.new_area if congress == 120 else "Armed Forces and National Security"
            return 200, body({"bill": {"policyArea": {"name": area}, "legislationUrl":
                                       "https://www.congress.gov/bill/%dth-congress/house-bill/%s" % (congress, number)}})
        return 200, body({"bills": self.lists[congress]})

    def congresses(self):
        return {int(n) for url, _ in self.asked for n in re.findall(r"/v3/bill/(\d+)\?", url)}


class NewCongress(Folder):
    ENV = {"CONGRESS_API_KEY": "y"}

    def shown(self, internet, now):
        data = run(self.folder, internet, now, env=self.ENV)
        self.source = next(s for s in data["sources"] if s["name"] == "congress")
        return {e["bill"]["title"]: (e["bill"]["status"], e["link"].split("/bill/")[1])
                for e in data["events"] if e["kind"] == "congress"}

    def test_last_signatures_and_first_bills_both_show_with_their_own_links(self):
        old = [bill(100, "Old Defense Act", "2027-01-08", "Became Public Law No: 119-900.", 119),
               bill(102, "Vetoed Defense Act", "2027-01-07", "Vetoed by President.", 119),
               bill(103, "Unfinished Defense Act", "2027-01-02", "Received in the Senate.", 119)]
        new = [bill(100, "New Defense Act", "2027-01-08", "Presented to President.", 120)]
        shown = self.shown(TwoCongresses(old, new), "2027-01-09T17:00:00Z")
        self.assertEqual(shown, {"Old Defense Act": ("law", "119th-congress/house-bill/100"),
                                 "Vetoed Defense Act": ("vetoed", "119th-congress/house-bill/102"),
                                 "New Defense Act": ("sent", "120th-congress/house-bill/100")})

    def test_a_law_read_before_january_3_keeps_its_link_and_subject(self):
        old = [bill(100, "Old Defense Act", "2026-12-31", "Became Public Law No: 119-900.", 119)]
        self.shown(TwoCongresses(old), "2027-01-02T17:00:00Z")
        new = [bill(5, "Some New Act", "2027-01-05", "Introduced in House", 120)]
        shown = self.shown(TwoCongresses((), new, "Taxation"), "2027-01-06T17:00:00Z")
        self.assertEqual(shown, {"Old Defense Act": ("law", "119th-congress/house-bill/100")})

    def test_which_congress_is_asked_when(self):
        one = lambda n: [bill(1, "An Act", "2027-01-01", "Introduced in House", n)]
        for now, asked in (("2027-01-02T23:59:00Z", {119}), ("2027-01-03T00:00:00Z", {119, 120}),
                           ("2027-01-17T23:59:00Z", {119, 120}), ("2027-01-18T00:00:00Z", {120}),
                           ("2028-01-05T00:00:00Z", {120})):
            with self.subTest(now):
                internet = TwoCongresses(one(119), one(120))
                self.shown(internet, now)
                self.assertEqual(internet.congresses(), asked)

    def test_an_empty_new_list_is_no_failure_while_the_old_one_is_read(self):
        old = [bill(100, "Old Defense Act", "2027-01-04", "Presented to President.", 119)]
        self.assertEqual(len(self.shown(TwoCongresses(old), "2027-01-05T17:00:00Z")), 1)
        self.assertIsNone(self.source["error"])
        self.assertFalse(self.source["partial"])

    def test_a_link_to_another_congress_is_not_used(self):
        from world_events.sources import congress
        link = "https://www.congress.gov/bill/%s-congress/house-bill/1"
        self.assertEqual(congress._address(120, link % "120th"), link % "120th")
        self.assertEqual(congress._address(120, link % "119th"), congress.HOME)


class OddMarkup(unittest.TestCase):
    """Text full of "<" once took four times as long when twice as long, outside every time limit."""

    def test_reading_time(self):
        from world_events.facts import bills, holes
        from world_events.sources import netblocks, said
        post = lambda t: netblocks.normalize("1", "https://mastodon.social/@netblocks/1", NOW, t)
        for name, read_, piece in (("statement", lambda t: said.plain(t, 200000), "<script "), ("post", post, "<script "),
                                   ("maker's page", holes._plain, "<script "), ("maker's page", holes._plain, "<!--"),
                                   ("maker's page", holes._plain, "<p "), ("bill file", bills._sentence, "<p>"),
                                   ("bill file", bills._sentence, "<p ")):
            with self.subTest(name, piece=piece):
                started = time.process_time()
                read_((piece * 60000)[:120000])
                self.assertLess(time.process_time() - started, 1)

    def test_ordinary_markup_reads_as_before(self):
        from world_events.facts import bills, holes
        from world_events.sources import said
        page = "<style>a{}</style><!-- no --><p class='x'>One <b>word</b>.</p><script>bad()</script><p>Two.</p>"
        self.assertEqual(said.plain("<script>bad()</script><p>One <b>word</b></p>"), "One word.")
        self.assertEqual([line.strip() for line in holes._plain(page).split("\n") if line.strip()], ["One word.", "Two."])
        self.assertEqual(bills._sentence("<p><b>An Act</b></p><p>This bill asks for a yearly report. More.</p>"),
                         "This bill asks for a yearly report.")


class HalfCharacters(Folder):
    def test_the_page_is_still_written(self):
        internet = Internet()
        reading = alert("region", "2951", "2026-12-23T04:00:00Z", 28, 176)
        internet.ioda.append(dict(reading, datasource="bgp\ud800"))
        found = json.loads(internet.said["ukgov"])
        found["results"].append(dict(found["results"][0], public_timestamp="2026-12-14T10:00:00Z\ud800"))
        internet.said["ukgov"] = body(found)
        run(self.folder, internet)
        for name in ("index.html", "data.json", "state.json"):
            self.assertTrue(read(self.folder, name))
        self.assertIsNotNone(memory.parse(read(self.folder, "state.json").encode()))
        saved = memory.empty()
        saved.update(saved_at=NOW, news={"a": "\ud800"})
        pipeline._write(os.path.join(self.folder, "x"), pipeline._pack(saved))


class EmptyText(Folder):
    def test_the_whole_day_stays(self):
        apple = dict(vendorProject="Apple", product="iOS", shortDescription="Apple iOS and iPadOS contain a flaw.",
                     notes="https://support.apple.com/en-us/1")
        for change in ({"shortDescription": ""}, dict(apple, requiredAction="")):
            with self.subTest(change):
                internet = Internet()
                day = [v for v in internet.cisa["vulnerabilities"] if v["dateAdded"] == "2026-12-22"]
                day[0].update(change)
                internet.cisa["vulnerabilities"] = day
                data = run(self.folder, internet)
                self.assertEqual([len(e["flaws"]) for e in data["events"] if e["kind"] == "exploited_flaw"], [2])


def warned(title="Russian State Actors Target Routers", day="Thu, 09 Jul 2026 12:00:00 GMT", words="They used %s."):
    """One hole on today's list that a government advisory names."""
    internet = Internet()
    cve = max(internet.cisa["vulnerabilities"], key=lambda v: v["dateAdded"])["cveID"]
    internet.said["cisaadv"] = feed((title, "https://www.cisa.gov/news-events/example", day,
                                     "Russian state-sponsored actors exploit routers. " + words % cve))
    return internet


class Warnings(Folder):
    def test_the_topic_does_not_contradict_the_box(self):
        run(self.folder, warned())
        page = text(read(self.folder, "index.html"))
        self.assertIn("A US advisory about Russian hackers also names", page)
        self.assertIn("We know of no government or court that has blamed", page)


class OnlyNamed(Folder):
    def test_a_mention_is_told_as_a_mention(self):
        run(self.folder, warned(words="Separately, patch %s, which other criminals use."))
        page = text(read(self.folder, "index.html"))
        self.assertRegex(page, r"A US advisory about Russian hackers also names (this hole|one of these holes, CVE-)")
        self.assertNotIn("as used by a Russian state group:", page)

    def test_a_statement_about_a_hole(self):
        said = {"who": "CISA", "date": "2026-07-09", "quote": "x", "link": "https://www.cisa.gov/x"}
        line, _ = render.Page(state("index")).statement_line(said, "CVE-2026-1")
        self.assertIn("named this hole in a statement", line)
        self.assertNotIn("who uses this hole", line)


class SwollenMemory(Folder):
    def test_made_up_feed_names_do_not_fill_it(self):
        from world_events.places import REGIONS
        run(self.folder, Internet(), "2026-12-23T16:00:00Z")
        internet, codes = Internet(), list(REGIONS)
        internet.ioda = [alert("region", codes[i % len(codes)], "2026-12-23T16:30:00Z", 1, 1, "f%d" % i + "x" * 900)
                         for i in range(9000)]
        run(self.folder, internet)
        self.assertLess(len(read(self.folder, "state.json")), memory.MAX_STATE // 4)
        logged = []
        run(self.folder, Internet(), "2026-12-23T17:30:00Z", log=logged.append)
        self.assertFalse([line for line in logged if "damaged" in line or "starting again" in line])


class FutureDates(Folder):
    def test_none_is_shown(self):
        internet = Internet()
        internet.cisa["vulnerabilities"][0].update(dateAdded="2099-01-01")
        internet.fedreg["results"][0].update(publication_date="2098-01-01", signing_date="2097-05-05",
                                             title="National Security Memorandum")
        internet.cloudflare.append(dict(fixture_cloudflare(), id="9", startDate="2060-01-01T00:00:00Z", endDate=None))
        internet.netblocks.append(dict(internet.netblocks[0], id="99", created_at="2050-02-02T00:00:00Z"))
        internet.congress["bills"][0]["latestAction"]["actionDate"] = "2090-01-01"
        data = run(self.folder, internet, env=KEYS)
        self.assertEqual([e["id"] for e in data["events"] if e["started"] > "2026-12-25"], [])
        self.assertTrue([e for e in data["events"] if e["kind"] == "outage"])


class OneItemWithoutDate(Folder):
    def test_the_others_are_read(self):
        internet = Internet()
        item = json.loads(internet.said["ukgov"])["results"][0]
        internet.said["ukgov"] = body({"results": [item, dict(item, public_timestamp=None)]})
        data = run(self.folder, internet)
        self.assertIsNone(next(s for s in data["sources"] if s["name"] == "ukgov")["error"])
        self.assertEqual(len([s for s in data["usru"]["statements"] if s["who"] == "UK government"]), 1)


def notice():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import notify
    return notify


class Issues:
    """A stand-in for the gh command. `runs` is how the latest finished runs ended."""

    def __init__(self, runs=()):
        self.open, self.calls, self.runs = {}, [], list(runs)

    def __call__(self, *args):
        if args[0] == "api":
            if any("/runs" in a for a in args):
                return "".join(r + "\n" for r in self.runs)
            return "".join(json.dumps({"number": n, "title": t, "user": "github-actions[bot]"}) + "\n"
                           for n, t in self.open.items())
        self.calls.append(args[1])
        if args[1] == "create":
            self.open[len(self.calls)] = args[3]
        else:
            self.open.pop(int(args[2]))
        return ""


class ComesAndGoes(unittest.TestCase):
    def day(self, answers):
        gh, start = Issues(), at("2026-12-23T00:00:00Z")
        good = start
        for step in range(60):
            now = start + dt.timedelta(minutes=30 * step)
            ok = answers(step)
            good = now if ok else good
            source = {"label": "NetBlocks", "enabled": True, "error": None if ok else "timed out",
                      "last_success": iso(good), "stale": not ok and now - good > dt.timedelta(hours=3)}
            notice().notify([source], gh, now=now)
        return gh.calls

    def test_a_source_that_comes_and_goes_opens_none(self):
        self.assertEqual(self.day(lambda step: step % 8 == 0), [])

    def test_a_silent_one_opens_one(self):
        self.assertEqual(self.day(lambda step: step == 0), ["create"])


class PushedOut(Folder):
    def test_the_outage_stays_for_its_week(self):
        def outages(internet, now):
            internet.ioda = []
            return [e["id"] for e in run(self.folder, internet, now)["events"] if e["kind"] == "outage"]
        first = outages(Internet(), NOW)
        self.assertEqual(len(first), 1)
        internet = Internet()
        internet.netblocks = [dict(internet.netblocks[0], id=str(900 + i), tags=[], media_attachments=[],
                                   url="https://mastodon.social/@netblocks/%d" % (900 + i),
                                   content="<p>Our weekly report on digital rights is out.</p>",
                                   created_at="2026-12-23T16:%02d:00Z" % i) for i in range(40)]
        self.assertEqual(outages(internet, "2026-12-23T17:30:00Z"), first)
        self.assertEqual(outages(internet, "2027-01-02T17:30:00Z"), [])


class DaysAndYears(Folder):
    def test_an_answer_of_the_day_before(self):
        run(self.folder, Internet())
        internet = Internet()
        internet.broken["ukgov"] = "timeout"
        run(self.folder, internet, "2026-12-25T09:00:00Z")
        self.assertIn("Last answered on Dec 23 at 12:00 PM Eastern.",
                      part(read(self.folder, "index.html"), "about"))

    def test_a_warning_of_last_year(self):
        said = {"who": "CISA", "date": "2025-07-09", "quote": "x", "link": "https://www.cisa.gov/x", "used": True}
        line, _ = render.Page(state("index")).statement_line(said, "CVE-2026-1")
        self.assertIn("on Jul 9, 2025", line)


class CheckMark(Folder):
    ROWS = {"outages": "netblocks", "cyber": "cisa", "travel": "advisories", "washington": "fedreg"}

    def calm(self, ident):
        page = read(self.folder, "index.html")
        start = page.index('<a class="row" href="#%s"' % ident)
        return 'class="n calm"' in page[start:page.index("</a>", start)], row(page, ident)

    def test_each_row_after_one_failed_try(self):
        internet = Internet()
        internet.netblocks = [dict(internet.netblocks[0], created_at="2026-12-01T00:00:00Z")]
        internet.ioda = []
        for flaw in internet.cisa["vulnerabilities"]:
            flaw["dateAdded"] = "2026-12-01"
        for order in internet.fedreg["results"]:
            order["publication_date"] = "2026-12-01"
        run(self.folder, internet)
        for ident in self.ROWS:
            self.assertTrue(self.calm(ident)[0], ident)
        self.assertNotIn("has not answered", strip(read(self.folder, "index.html")))
        internet.broken = {name: "timeout" for name in (*self.ROWS.values(), "ioda")}
        run(self.folder, internet, "2026-12-23T19:00:00Z")
        since = "did not answer on our last try. We last read it on Dec 23 at 12:00 PM Eastern."
        for ident in self.ROWS:
            with self.subTest(ident):
                calm, line = self.calm(ident)
                self.assertFalse(calm)
                self.assertIn(since, line)
                self.assertIn(since, part(read(self.folder, "index.html"), ident).split("Everything on")[0])
        self.assertIn(since, strip(read(self.folder, "index.html")))


class UnreadableEnd(Folder):
    def test_it_is_not_said_to_be_going_on(self):
        internet = Internet()
        internet.netblocks, internet.ioda = [], []
        internet.cloudflare = [dict(fixture_cloudflare(), id=str(i), startDate="2026-12-22T10:00:00Z", endDate=end)
                               for i, end in enumerate(("22 Dec 2026 14:00", "2026-12-22T14:00:00Z"))]
        data = run(self.folder, internet, env=KEYS)
        self.assertEqual([e["open"] for e in data["events"] if e["kind"] == "outage"], [False])


class SmallWordings(Folder):
    def test_a_short_drop_is_not_denied(self):
        internet = Internet()
        internet.ioda = [alert("region", "2951", "2026-12-23T04:00:00Z", 28, 176),
                         alert("region", "2951", "2026-12-23T04:50:00Z", 176, 176)]
        run(self.folder, internet)
        self.assertIn("None big and long enough to list in the last few days.", strip(read(self.folder, "index.html")))

    def test_a_routing_drop_and_the_kept_statements(self):
        run(self.folder, Internet())
        page = text(read(self.folder, "index.html"))
        self.assertIn("in 10 networks there could not be reached.", page)
        self.assertIn("We keep the newest 40 from each publisher, for up to four months.", page)


class UnreadNewest(Folder):
    def test_the_page_does_not_say_there_are_none(self):
        internet = Internet()
        for flaw in internet.cisa["vulnerabilities"]:
            flaw["dateAdded"] = "2026-12-01"
        newest = internet.cisa["vulnerabilities"][0]
        for place in (0, len(internet.cisa["vulnerabilities"])):
            with self.subTest(place):
                other = Internet()
                other.cisa = copy.deepcopy(internet.cisa)
                other.cisa["vulnerabilities"][place:place] = [
                    dict(newest, cveID="CVE-2026-9000%d" % i, dateAdded="12/23/2026") for i in range(5)]
                folder = os.path.join(self.folder, str(place))
                run(folder, other)
                self.assertIn("Could not check", row(read(folder, "index.html"), "cyber"))


def workflow(name):
    with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as f:
        return f.read()


class Keepalive(unittest.TestCase):
    def test_one_missed_run_stays_under_sixty_days(self):
        days = re.search(r'cron: "\d+ \d+ ([\d,]+) \* \*"', workflow("keepalive.yml")).group(1).split(",")
        runs = sorted(dt.date(year, month, int(day)) for year in (2027, 2028) for month in range(1, 13) for day in days)
        self.assertLess(max((b - a).days for a, b in zip(runs, runs[2:])), 60)


class CongressNow(Folder):
    def test_after_an_answer_and_a_failed_try(self):
        internet = Internet()
        run(self.folder, internet, env=KEYS)
        internet.broken["congress"] = "timeout"
        run(self.folder, internet, "2026-12-23T18:00:00Z", env=KEYS)
        self.assertIn("We cannot check Congress right now.", row(read(self.folder, "index.html"), "washington"))
        self.assertNotIn("We cannot check Congress yet", text(read(self.folder, "index.html")))


def web(name):
    with open(os.path.join(ROOT, "web", name), encoding="utf-8") as f:
        return f.read()


class Styles(unittest.TestCase):
    def test_the_two_columns_are_placed_only_when_there_are_two(self):
        for column in (".mapcol{grid-column:1;", ".rail{grid-column:2;"):
            for before in web("style.css").split(column)[:-1]:
                self.assertTrue(before.endswith('html:not([data-size="3"]) '), column)


class Printing(unittest.TestCase):
    def test_an_opened_answer_is_set_in_the_page_while_printing(self):
        self.assertIn("addEventListener('beforeprint'", web("app.js"))
        self.assertIn("addEventListener('afterprint'", web("app.js"))
        paper = web("style.css").split("/* paper:")[1]
        self.assertIn(".board.on .slot{display:block;overflow:visible}", paper)
        self.assertIn("color-scheme:light", paper)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class OlderSafari(unittest.TestCase):
    PROGRAM = """
const gone = [];
const stub = {querySelector: () => stub, addEventListener: () => {}, open: false, dataset: {},
              classList: {add: () => {}, remove: () => {}}};
if (process.argv[2] === 'new') stub.showModal = () => {};
global.location = {search: '', hash: '', pathname: ''};
global.localStorage = {getItem: () => null, setItem: () => {}};
global.document = {readyState: 'complete', querySelectorAll: () => [], querySelector: () => stub,
                   documentElement: {dataset: {}, classList: {add: () => {}, remove: c => gone.push(c)}},
                   getElementById: () => null, addEventListener: () => {}};
global.getComputedStyle = () => ({getPropertyValue: () => ''});
global.addEventListener = () => {};
global.setInterval = () => {};
eval(require('fs').readFileSync(process.argv[1], 'utf8'));
console.log(JSON.stringify(gone));
"""

    def test_without_a_window_to_open_the_page_stays_as_without_script(self):
        for safari, unfolded in (("old", True), ("new", False)):
            done = subprocess.run(["node", "-e", self.PROGRAM, os.path.join(ROOT, "web", "app.js"), safari],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual("js" in json.loads(done.stdout), unfolded, safari)
        self.assertIn("dialog:not([open]){display:none}", web("style.css"))


class LongNumber(unittest.TestCase):
    def test_it_may_break_when_the_screen_is_very_narrow(self):
        self.assertIn("@media(max-width:14em){.nb{white-space:normal}}", web("style.css").split(".nb{white-space:nowrap}")[1])


class OpenedAnswer(unittest.TestCase):
    def test_its_heading_is_part_of_its_name(self):
        self.assertRegex(web("app.js"), r"setAttribute\('aria-label','Full answer'\+\(hd\?': '\+hd\.textContent")


class PastCases(Folder):
    def test_newest_first(self):
        run(self.folder, Internet())
        page = render.Page(json.loads(read(self.folder, "data.json")))
        listed = [c["name"] for c in sorted(page.usru["cases"], key=lambda c: -int(c["year"]))]
        found = str(page.score())
        places = [found.index(str(render.e(name))) for name in listed]
        self.assertGreater(len(places), 20)
        self.assertEqual(found.count("Answered with our first rules."), len(listed))
        self.assertEqual(places, sorted(places))


class MemoryAddress(unittest.TestCase):
    """Runs the build step's own script, with a stand-in for python3 that prints the address."""

    def address(self, public):
        step = workflow("publish.yml").split("- name: Fetch and build")[1].split("- name:")[0]
        self.assertNotIn("github.event.repository.name", step)
        script = "python3() { echo \"[$WORLD_EVENTS_STATE_URL]\"; }\n" + step.split("run: |\n")[1]
        done = subprocess.run(["bash", "-e", "-c", script], capture_output=True, text=True, env={
            "PATH": os.environ["PATH"], "PUBLIC": public, "GITHUB_OUTPUT": os.devnull,
            "GITHUB_REPOSITORY_OWNER": "someone", "GITHUB_REPOSITORY": "someone/a-page"})
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_a_public_page_reads_its_own_memory_and_a_private_one_none(self):
        self.assertEqual(self.address("true"), "[https://someone.github.io/a-page/state.json]")
        self.assertEqual(self.address("false"), "[]")


class NotPublished(unittest.TestCase):
    def test_one_issue_after_three_failed_runs_closed_when_published(self):
        gh, calls = Issues(), []
        for earlier, published in ((("success", "success"), False), (("failure", "success"), False),
                                   (("failure", "failure"), False), (("failure", "failure"), False),
                                   (("failure", "failure"), True), (("success", "failure"), True)):
            gh.runs = list(earlier)
            notice().notify_page(published, gh)
            calls.append(list(gh.calls))
        self.assertEqual(calls, [[], [], ["create"], ["create"], ["create", "close"], ["create", "close"]])

    def test_the_job_runs_when_the_build_fails(self):
        job = workflow("publish.yml").split("\n  notice:\n")[1]
        self.assertIn("needs: [build, deploy]", job)
        self.assertIn("if: ${{ always() && ", job)
        self.assertIn("actions: read", job)


class WhoUsedTheHole(Folder):
    """An advisory replaces our guess on a hole, and counts in the score, only when a person recorded its sentence."""
    LINK = "https://www.cisa.gov/news-events/example"
    DAY = "2026-12-24"

    def go(self, records, named=True, now="2026-12-24T17:00:00Z"):
        """A first run with no advisory, then one with the advisory and the records. (guess, kept line, page, log)"""
        internet = warned(day="Thu, 24 Dec 2026 12:00:00 GMT") if named else Internet()
        self.cve = max(internet.cisa["vulnerabilities"], key=lambda v: v["dateAdded"])["cveID"]
        path, log = os.path.join(self.folder, "confirmed.json"), []
        with open(path, "w", encoding="utf-8") as f:
            json.dump(records(self.cve), f)
        real = guess.confirmed
        with mock.patch.object(guess, "confirmed", lambda log: real(log, path)):
            first = Internet()
            first.said["cisaadv"] = feed(("Russian State Actors Phish", self.LINK + "2", "Thu, 09 Jul 2026 12:00:00 GMT",
                                          "Russian state-sponsored actors send phishing mail."))
            with mock.patch.object(guess, "confirmed", lambda log: {}):
                self.before = run(self.folder, first)["guesses"]["cve:" + self.cve]
            data = run(self.folder, internet, now, log=log.append)
        kept = json.loads(read(self.folder, "state.json"))["guesses"]["cve:" + self.cve]
        return data["guesses"]["cve:" + self.cve], kept, text(read(self.folder, "index.html")), "\n".join(log)

    def record(self, cve, **change):
        return dict({"hole": cve, "link": self.LINK, "sentence": "Russian actors exploit %s." % cve,
                     "who": "CISA and partners", "date": self.DAY, "read": self.DAY}, **change)

    def unchanged(self, got, kept):
        self.assertEqual((got["step"], got["rule"]), (self.before["step"], self.before["rule"]))
        self.assertNotIn("statement", got)
        self.assertNotIn("o", kept)
        self.assertNotIn("l", kept)

    def test_a_mention_leaves_the_guess_and_the_score(self):
        got, kept, page, _ = self.go(lambda cve: [])
        self.unchanged(got, kept)
        self.assertIn("A US advisory about Russian hackers also names one of these holes, %s." % self.cve, page)
        self.assertIn(self.LINK + '"', read(self.folder, "index.html"))
        self.assertIn("None of our guesses has an answer that we know of yet.", page)

    def test_a_record_replaces_the_guess_and_counts(self):
        got, kept, page, _ = self.go(lambda cve: [self.record(cve)])
        self.assertEqual(got["statement"]["link"], self.LINK)
        self.assertEqual((kept["o"]["says"], kept["o"]["date"]), ("russia", self.DAY))
        self.assertIn("%s: no guess. CISA and partners said on Dec 24, 2026 that Russian hackers used this hole: "
                      "“Russian actors exploit %s.”" % (self.cve, self.cve), page)
        self.assertNotIn("also names", page)
        self.assertNotIn("None of our guesses has an answer", page)

    def test_an_advisory_older_than_the_guess_replaces_it_and_is_no_score(self):
        got, kept, _, _ = self.go(lambda cve: [self.record(cve, date="2026-07-23")])
        self.assertIn("statement", got)
        self.assertNotIn("o", kept)

    def test_a_record_with_a_missing_field_is_left_out_and_told(self):
        for field in ("hole", "link", "sentence", "who", "date", "read"):
            with self.subTest(field):
                shutil.rmtree(self.folder)
                os.makedirs(self.folder)
                got, kept, page, log = self.go(lambda cve: ["odd", {k: v for k, v in self.record(cve).items() if k != field}])
                self.unchanged(got, kept)
                self.assertIn("confirmed holes: record 2 ignored, missing or not readable: %s\n" % field, log)
                self.assertIn("also names one of these holes", page)

    def test_a_damaged_file_does_not_stop_the_run(self):
        got, kept, _, log = self.go(lambda cve: {"hole": cve})
        self.unchanged(got, kept)
        self.assertIn("confirmed holes: the file cannot be read", log)

    def test_no_advisory(self):
        got, kept, page, _ = self.go(lambda cve: [], named=False)
        self.unchanged(got, kept)
        self.assertNotIn("mention", got)
        self.assertNotIn("A US advisory about Russian hackers", page)

    def test_the_records_kept_here_are_whole(self):
        log = []
        found = guess.confirmed(log.append)
        self.assertEqual((sorted(found), log), (["CVE-2008-4128", "CVE-2018-0171", "CVE-2025-66376"], []))
        self.assertTrue(all(cve in s["quote"] for cve, s in found.items()))

if __name__ == "__main__":
    unittest.main()
