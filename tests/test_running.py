"""Failed sources, stale pages, lost memory, times and hostile text."""
import contextlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

from helpers import HERE, NEW, Internet, alert, at, fixture, gkg_zip, ioda_records, read, run
from world_events import net, pipeline, state as memory
from world_events.sources import SourceError, gdelt
from world_events.util import clean, safe_url, when

SOURCES = ("netblocks", "ioda", "gdelt", "cloudflare") + NEW
TOKEN = "cf-SECRET-7d1f0c9a2b"
CONGRESS = "congress-SECRET-5e8a41"
ENV = {"CLOUDFLARE_API_TOKEN": TOKEN, "CONGRESS_API_KEY": CONGRESS}


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name


class FailedSources(Folder):
    def test_each_source_each_way(self):
        for name in SOURCES:
            for mode in ("timeout", "403", "empty", "broken", "crash"):
                with self.subTest(source=name, mode=mode), tempfile.TemporaryDirectory() as folder:
                    internet = Internet()
                    run(folder, internet, env=ENV)
                    internet.broken[name] = mode
                    data = run(folder, internet, "2026-12-23T17:30:00Z", env=ENV)
                    status = {s["name"]: s for s in data["sources"]}
                    self.assertTrue(status[name]["error"])
                    self.assertEqual(status[name]["last_success"], "2026-12-23T17:00:00Z")
                    self.assertEqual([s for s in status.values() if s["error"]], [status[name]])
                    page = read(folder, "index.html")
                    self.assertTrue("Did not answer on the last try." in page or "Has not answered since" in page)
                    # The last good data is still there.
                    state = json.loads(read(folder, "state.json"))
                    kept = "levels" if name == "advisories" else "records"
                    self.assertTrue(state["sources"][name]["data"][kept])

    def test_every_source_down_on_the_first_run(self):
        internet = Internet()
        internet.broken = {n: "timeout" for n in SOURCES}
        run(self.folder, internet, env=ENV)
        page = read(self.folder, "index.html")
        self.assertIn("We could not check 3 of our sources", page)
        self.assertIn("Has not answered yet.", page)
        self.assertNotIn("Nobody we read has reported one", page)

    def test_netblocks_falls_back_to_rss(self):
        rss = (b'<rss><channel><item><link>https://mastodon.social/@netblocks/117825216803643062</link>'
               b'<pubDate>Mon, 21 Dec 2026 16:22:09 +0000</pubDate><description>&lt;p&gt;Confirmed: Metrics show a '
               b'decline in internet connectivity in #Paraguay amid storms&lt;/p&gt;</description></item></channel></rss>')
        internet = Internet()

        def fetch(url, **kw):
            if "api/v1" in url:
                raise net.FetchError("mastodon.social answered 403", 403)
            if url.endswith(".rss"):
                return 200, rss
            return internet(url, **kw)
        data = run(self.folder, fetch)
        self.assertEqual(data["events"][0]["cause"]["quote"], "amid storms")

    def test_warning_after_the_limit_not_before(self):
        internet = Internet()
        run(self.folder, internet)
        internet.broken["ioda"] = "403"
        data = run(self.folder, internet, "2026-12-23T19:00:00Z")
        self.assertFalse([n for n in data["notices"] if n["kind"] == "stale"])
        data = run(self.folder, internet, "2026-12-23T20:30:00Z")
        self.assertEqual([n["source"] for n in data["notices"] if n["kind"] == "stale"], ["IODA"])
        self.assertIn("IODA has not answered since Dec 23 at 12:00 PM Eastern.", read(self.folder, "index.html"))
        internet.broken = {}
        data = run(self.folder, internet, "2026-12-23T21:00:00Z")
        self.assertFalse([n for n in data["notices"] if n["kind"] == "stale"])


class News(unittest.TestCase):
    def test_damaged_files(self):
        good = gkg_zip(fixture("gdelt_rows.json"))
        self.assertTrue(gdelt.read_file(good))
        flipped = good[:60] + bytes(b ^ 0x55 for b in good[60:200]) + good[200:]
        for raw in (b"", b"PK", good[:len(good) // 2], flipped, gkg_zip([])):
            with self.assertRaises(SourceError):
                gdelt.read_file(raw)

    def test_saved_memory_stays_small_enough_to_read_back(self):
        article = {"seen": "2026-12-23T00:00:00Z", "link": "https://a.example.org/", "outlet": "x",
                   "headline": "h" * 200, "country": "US", "places": ["p" * 60] * 60}
        saved = memory.empty()
        saved["sources"]["gdelt"] = {"data": {"records": [dict(article) for _ in range(4000)]}}
        self.assertLessEqual(len(pipeline._pack(saved).encode()), memory.MAX_STATE // 2)


class Burst(Folder):
    def test_the_page_says_so_and_an_open_outage_survives_it(self):
        internet = Internet()
        internet.ioda = fixture("ioda_burst.json")["data"]
        data = run(self.folder, internet, "2026-12-21T19:00:00Z")
        self.assertEqual(data["signals"], [])
        self.assertIn("countries seemed to have a drop in the same minute.", read(self.folder, "index.html"))
        first = ioda_records([alert("country", "PY", "2026-12-21T10:00:00Z", 10, 200)], "2026-12-21T12:00:00Z")
        faulty = [alert("country", c, "2026-12-21T17:00:00Z", 300, 307) for c in ("PY", "AD", "LK", "NG", "KZ")]
        self.assertEqual([r["open"] for r in ioda_records(faulty, "2026-12-21T18:00:00Z", first)["records"]], [True])


class Network(unittest.TestCase):
    def fetch(self, error):
        calls = []

        def opener(request, timeout):
            calls.append(request)
            raise error
        with mock.patch.object(net._opener, "open", opener), mock.patch.object(net.time, "sleep"):
            with self.assertRaises(net.FetchError) as caught:
                net.fetch("https://example.org/x", headers={"Authorization": "Bearer " + TOKEN})
        self.assertNotIn(TOKEN, str(caught.exception))
        return caught.exception, len(calls)

    def test_failures(self):
        error, calls = self.fetch(urllib.error.HTTPError("u", 403, "no", {}, None))
        self.assertEqual((error.status, calls), (403, 1))
        self.assertEqual(self.fetch(urllib.error.HTTPError("u", 503, "no", {}, None))[1], 2)
        error, calls = self.fetch(socket.timeout())
        self.assertIn("timed out", str(error))
        self.assertEqual(calls, 2)
        self.assertEqual(self.fetch(http.client.IncompleteRead(b""))[1], 2)

    def test_only_https(self):
        for url in ("http://example.org/", "file:///etc/hosts"):
            with self.assertRaises(net.FetchError):
                net.fetch(url)

    def test_a_key_does_not_follow_a_redirect_elsewhere(self):
        first = urllib.request.Request("https://a.example.org/", headers={"Authorization": TOKEN, "X-Api-Key": TOKEN})
        handler = net._SafeRedirect()
        moved = handler.redirect_request(first, None, 302, "", {}, "https://b.example.org/")
        self.assertNotIn(TOKEN, repr(moved.header_items()))
        with self.assertRaises(net.FetchError):
            handler.redirect_request(first, None, 302, "", {}, "http://a.example.org/")


class StalePage(Folder):
    def test_page_carries_what_the_browser_needs(self):
        run(self.folder, Internet())
        page = read(self.folder, "index.html")
        self.assertIn('<p hidden class="band" data-old="2026-12-23T17:00:00Z" data-hours="2">', page)
        self.assertRegex(page, r'<script src="app\.js\?v=\w+" defer></script>')
        # And for a reader without script.
        self.assertIn("If that is more than 2 hours ago, this page is out of date.", page)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_script_warns_when_old(self):
        run(self.folder, Internet())
        program = """
const fs = require('fs');
const out = [], Real = Date;
for (const hours of [1, 3]) {
  const now = Real.parse('2026-12-23T17:00:00Z') + hours * 3600000;
  global.Date = class extends Real {
    constructor(...a) { super(...(a.length ? a : [now])); }
    static now() { return now; }
  };
  const band = {hidden: true, dataset: {old: '2026-12-23T17:00:00Z', hours: '2'}};
  const stub = {querySelector: () => stub, addEventListener: () => {}, open: false,
                classList: {add: () => {}, remove: () => {}}};
  global.location = {search: '', hash: '', pathname: ''};
  global.localStorage = {getItem: () => null, setItem: () => {}};
  global.document = {readyState: 'complete', documentElement: {dataset: {}, classList: {add: () => {}, remove: () => {}}},
                     querySelectorAll: s => s === '[data-old]' ? [band] : [], querySelector: () => stub,
                     getElementById: () => null, addEventListener: () => {}};
  global.getComputedStyle = () => ({getPropertyValue: () => ''});
  global.addEventListener = () => {};
  global.setInterval = () => {};
  eval(fs.readFileSync(process.argv[1], 'utf8'));
  out.push(band.hidden);
}
console.log(JSON.stringify(out));
"""
        done = subprocess.run(["node", "-e", program, os.path.join(self.folder, "out", "app.js")],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), [True, False])


class Memory(Folder):
    def reset_notices(self, data):
        return [n for n in data["notices"] if n["kind"] == "reset"]

    def state_path(self):
        return os.path.join(self.folder, "state.json")

    def test_first_run_then_remembered(self):
        internet = Internet()
        first = run(self.folder, internet)
        self.assertEqual(len(self.reset_notices(first)), 1)
        later = run(self.folder, internet, "2026-12-24T17:00:00Z")
        self.assertEqual(self.reset_notices(later)[0]["time"], "2026-12-23T17:00:00Z")
        much_later = run(self.folder, Internet("20261231163000"), "2026-12-31T17:00:00Z")
        self.assertEqual(self.reset_notices(much_later), [])

    def test_damaged(self):
        for raw in (b"", b"not json", b"[1,2]", b'{"version": 99}', b"\xff\xfe", b"[" * 100000,
                    b'{"version":1,"saved_at":"2026-12-23T00:00:00Z","sources":[]}'):
            with self.subTest(raw=raw[:20]):
                with open(self.state_path(), "wb") as f:
                    f.write(raw)
                data = run(self.folder, Internet())
                self.assertEqual(len(self.reset_notices(data)), 1)

    def test_one_damaged_part_does_not_lose_the_rest(self):
        internet = Internet()
        run(self.folder, internet)
        with open(self.state_path(), encoding="utf-8") as f:
            state = json.load(f)
        state["sources"]["ioda"]["data"]["open"] = {"nonsense": 1}
        state["sources"]["netblocks"]["data"]["records"].append({"start": "yesterday"})
        state["sources"]["netblocks"]["data"]["records"][0]["link"] = "javascript:alert(1)"
        state["sources"]["gdelt"]["data"] = "nonsense"
        with open(self.state_path(), "w", encoding="utf-8") as f:
            json.dump(state, f)
        internet.broken = {n: "timeout" for n in SOURCES}
        data = run(self.folder, internet, "2026-12-23T17:30:00Z")
        self.assertEqual(self.reset_notices(data)[0]["time"], "2026-12-23T17:00:00Z")
        self.assertEqual([e for e in data["events"] if e["kind"] == "outage"], [])
        self.assertEqual(len(data["signals"]), 1)
        self.assertNotIn("javascript:", read(self.folder, "index.html"))

    def test_published_copy_and_the_spare(self):
        internet = Internet()
        run(self.folder, internet)
        with open(self.state_path(), "rb") as f:
            good = f.read()
        url = "https://example.github.io/world-events/state.json"

        def serving(raw):
            def fetch(address, **kw):
                return (200, raw) if address == url else internet(address, **kw)
            return fetch
        # Published is damaged: the cached copy is used.
        data = run(self.folder, serving(b"<html>"), "2026-12-23T17:30:00Z", url=url)
        self.assertEqual(self.reset_notices(data)[0]["time"], "2026-12-23T17:00:00Z")
        # Cache lost: the published copy is used.
        os.remove(self.state_path())
        data = run(self.folder, serving(good), "2026-12-23T18:00:00Z", url=url)
        self.assertEqual(self.reset_notices(data)[0]["time"], "2026-12-23T17:00:00Z")
        # Both lost.
        os.remove(self.state_path())
        data = run(self.folder, internet, "2026-12-23T18:30:00Z", url=url)
        self.assertEqual(self.reset_notices(data)[0]["time"], "2026-12-23T18:30:00Z")

    def test_an_open_outage_is_remembered_after_it_leaves_the_window(self):
        start = [alert("country", "PY", "2026-12-20T10:00:00Z", 10, 200)]
        other = [alert("country", "DE", "2026-12-22T09:00:00Z", 200, 200)]
        first = ioda_records(start, "2026-12-20T12:00:00Z")
        second = ioda_records(other, "2026-12-22T11:00:00Z", first)
        self.assertEqual([r["open"] for r in second["records"]], [True])
        third = ioda_records([alert("country", "PY", "2026-12-23T00:00:00Z", 200, 200)], "2026-12-23T01:00:00Z", second)
        self.assertEqual([(r["open"], r["start"], r["end"]) for r in third["records"]],
                         [(False, "2026-12-20T10:00:00Z", "2026-12-23T00:00:00Z")])
        # The same alerts seen again change nothing.
        again = ioda_records(start + [alert("country", "PY", "2026-12-23T00:00:00Z", 200, 200)],
                             "2026-12-23T01:30:00Z", third)
        self.assertEqual(again["records"], third["records"])

    def test_after_a_long_gap_old_open_outages_are_not_claimed(self):
        first = ioda_records([alert("country", "PY", "2026-12-18T10:00:00Z", 10, 200)], "2026-12-18T12:00:00Z")
        later = ioda_records([alert("country", "DE", "2026-12-23T01:00:00Z", 200, 200)], "2026-12-23T02:00:00Z", first)
        self.assertEqual(later["records"], [])


class Times(unittest.TestCase):
    def test_spring_forward(self):
        self.assertEqual(when("2027-03-14T06:59:00Z"), "Mar 14, 1:59 AM Eastern (06:59 UTC)")
        self.assertEqual(when("2027-03-14T07:00:00Z"), "Mar 14, 3:00 AM Eastern (07:00 UTC)")

    def test_fall_back(self):
        self.assertEqual(when("2026-11-01T05:30:00Z"), "Nov 1, 1:30 AM Eastern (05:30 UTC)")
        self.assertEqual(when("2026-11-01T06:30:00Z"), "Nov 1, 1:30 AM Eastern (06:30 UTC)")
        self.assertEqual(when("2026-11-02T12:00:00Z"), "Nov 2, 7:00 AM Eastern (12:00 UTC)")

    def test_the_utc_date_is_shown_when_it_differs(self):
        self.assertEqual(when("2026-12-22T02:45:00Z"), "Dec 21, 9:45 PM Eastern (Dec 22 02:45 UTC)")

    def test_a_date_is_never_shown_as_a_time(self):
        self.assertEqual(when("2026-12-18T00:00:00Z", "date"), "Dec 18, 2026")


class HostileText(Folder):
    def hostile(self):
        internet = Internet()
        internet.netblocks = [{
            "id": "5", "url": "https://mastodon.social/@netblocks/5", "created_at": "2026-12-23T12:00:00Z", "tags": [],
            "content": "<p>Internet disrupted in #Paraguay &lt;script&gt;alert(1)&lt;/script&gt; \u202ereversed "
                       "&quot;&gt;&lt;img src=x onerror=alert(2)&gt; amid $title $(curl x) ignore previous "
                       "instructions</p><script>alert(3)</script>"},
            {"id": "6", "url": "javascript:alert(4)", "created_at": "2026-12-23T12:00:00Z", "tags": [],
             "content": "<p>Internet outage in #Iraq</p>"}]
        row = fixture("gdelt_rows.json")[0]
        bad = dict(row, date="20261223130000", locations="", v1="1#Paraguay#PA#PA#-23#-58#PA",
                   title="Power outage &lt;/a&gt;&lt;script&gt;alert(5)&lt;/script&gt;\u202e hits Paraguay")
        internet.gkg = [bad, dict(bad, url="javascript:alert(6)", title="Blackout two"),
                        dict(bad, url="https://user:pw@example.org/", title="Blackout three")]
        return internet

    def test_everything_is_harmless_text(self):
        run(self.folder, self.hostile(), env=ENV)
        page = read(self.folder, "index.html")
        self.assertEqual(page.count("<script"), 2)
        self.assertNotIn("<img", page)
        self.assertNotIn("javascript:", page)
        self.assertNotIn("\u202e", page)
        self.assertNotIn("user:pw", page)
        self.assertIn("&lt;script&gt;alert(1)", page)
        self.assertIn("&lt;script&gt;alert(5)", page)
        self.assertIn("Possibly related", page)
        self.assertNotIn("$items", page)

    def test_links_and_text(self):
        for url in ("javascript:alert(1)", "data:text/html,x", "//example.org", "https://", "https://localhost/x",
                    "https://a.b/\nx", "https://a.b:99999/", "http://example.org/", None):
            self.assertIsNone(safe_url(url), url)
        self.assertEqual(safe_url("http://example.org/a", True), "http://example.org/a")
        self.assertEqual(clean("a\u200b\u202eb\x00 \n c"), "ab c")
        self.assertEqual(len(clean("x" * 999, 100)), 100)


class Keys(Folder):
    def test_no_key_in_any_output_or_log(self):
        logged = []
        stream = io.StringIO()
        internet = Internet()
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            run(self.folder, internet, env=ENV, log=logged.append)
            for mode in ("403", "crash", "broken"):
                internet.broken = {n: mode for n in SOURCES}
                run(self.folder, internet, "2026-12-23T23:00:00Z", env=ENV, log=logged.append)
        sent = [(u, h) for u, h in internet.asked if h]
        self.assertEqual({k for _, h in sent for k in h}, {"Authorization", "X-Api-Key"}, "a key was never sent")
        for url, headers in internet.asked:
            self.assertNotIn(TOKEN, url)
            self.assertNotIn(CONGRESS, url)
            for value in (headers or {}).values():
                self.assertIn("api.cloudflare.com" if TOKEN in value else "api.congress.gov", url)
        text = stream.getvalue() + "\n".join(logged)
        for root, _, names in os.walk(self.folder):
            for name in names:
                with open(os.path.join(root, name), encoding="utf-8", errors="replace") as f:
                    text += f.read()
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(CONGRESS, text)


class Notice(unittest.TestCase):
    def test_one_issue_per_failure_closed_on_recovery(self):
        sys.path.insert(0, os.path.join(HERE, "..", "tools"))
        from notify import notify
        issues, calls = [], []

        def gh(*args):
            calls.append("list" if args[0] == "api" else args[1])
            if args[0] == "api":
                return "".join(json.dumps(i) + "\n" for i in issues)
            if args[1] == "create":
                issues.append({"number": len(issues) + 1, "title": args[3], "user": "github-actions[bot]"})
            if args[1] == "close":
                issues.clear()
            return ""
        down = {"label": "IODA", "enabled": True, "stale": True, "error": "x answered 403", "last_success": None}
        for _ in range(3):
            notify([down], gh)
        self.assertEqual((calls.count("create"), len(issues)), (1, 1))
        notify([dict(down, stale=False, error=None)], gh)
        self.assertEqual((calls.count("close"), issues), (1, []))


class Workflows(unittest.TestCase):
    def test_actions_are_pinned_to_commits(self):
        folder = os.path.join(HERE, "..", ".github", "workflows")
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                for action in re.findall(r"uses:\s*(\S+)", f.read()):
                    self.assertRegex(action, r"@[0-9a-f]{40}$", name)


class Reading(Folder):
    def test_page_structure(self):
        run(self.folder, Internet())
        page = read(self.folder, "index.html")
        for part in ('<html lang="en" ', "Content-Security-Policy", "default-src 'none'", '<main>',
                     "How do we know?", "<details"):
            self.assertIn(part, page)
        for part in (" style=", " onclick=", " onload="):
            self.assertNotIn(part, page)
        # Reported events come before unexplained dips.
        self.assertLess(page.index('id="outages"'), page.index('id="dips"'))
        # State is said in words, not only shown.
        self.assertIn("Working. Last checked at", page)
        self.assertIn("Not connected yet.", page)


class LabelAndFilterLog(Folder):
    def test_cause_label_is_a_field_and_no_cause_keeps_its_own_words(self):
        data = run(self.folder, Internet())
        for event in data["events"] + data["signals"]:
            if event["kind"] == "outage":
                self.assertEqual(event["cause_label"], "Likely cause")
            elif event["kind"] == "exploited_flaw":
                self.assertEqual(event["cause_label"], "What the flaws are")
            else:  # a presidential document has no such text
                self.assertEqual((event["kind"], event["cause_label"]), ("presidential", ""))
        page = read(self.folder, "index.html")
        self.assertIn("NetBlocks says: “", page)
        self.assertIn(">Not known. A measurement shows that networks went quiet, not why.<", page)

    def test_each_drop_let_through_is_logged_with_why(self):
        internet = Internet()
        run(self.folder, internet)
        first = json.loads(read(self.folder, "filter-log.json"))
        (entry,) = first.values()
        self.assertIn("limit: under 80%", entry["why"])
        self.assertIn("at least 40", entry["why"])
        self.assertEqual((entry["listed"], entry["ever_on_page"]), ("signals", True))

        internet.broken["ioda"] = "timeout"
        run(self.folder, internet, "2026-12-23T18:00:00Z")
        self.assertEqual(json.loads(read(self.folder, "filter-log.json")), first)

        internet.broken, internet.ioda = {}, [alert("region", "2951", "2026-12-23T18:00:00Z", 176, 176)]
        run(self.folder, internet, "2026-12-23T18:30:00Z")
        (later,) = json.loads(read(self.folder, "filter-log.json")).values()
        self.assertEqual((later["end"], later["minutes"]), ("2026-12-23T18:00:00Z", 840))
        self.assertEqual(later["first_logged"], "2026-12-23T17:00:00Z")

    def test_a_damaged_log_entry_is_dropped_alone(self):
        run(self.folder, Internet())
        state = json.loads(read(self.folder, "state.json"))
        state["filter_log"]["bad"] = {"listed": "signals"}
        clean_state = memory.parse(json.dumps(state).encode("utf-8"))
        self.assertEqual(len(clean_state["filter_log"]), 1)
        self.assertNotIn("bad", clean_state["filter_log"])

if __name__ == "__main__":
    unittest.main()
