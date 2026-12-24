"""Large events: feeds, the store of days, the rule, the listed entries, and that nothing changes while it is off."""
import copy
import datetime as dt
import glob
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from helpers import NOW, Internet, at, read, run
from world_events import big, refusing
from world_events.big import entries, feeds, listed, rule_v1, rule_v2, run as rounds, store as memory
from world_events.net import FetchError
from world_events.sources import SourceError

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
STUDY = os.environ.get("BIG_EVENTS_STUDY")  # the study's work folder; its headlines are not ours to publish
EXAMPLE = os.path.join(ROOT, "docs", "big-entries-example.json")
EXAMPLE_HOSTS = {"example.com"}


def only(hosts):
    def may_cite(link):
        host = listed.urllib.parse.urlsplit(link).hostname
        return any(host == h or host.endswith("." + h) for h in hosts)
    return may_cite


T = at(NOW)
QUIET = lambda *a: None
FOLDER = tempfile.TemporaryDirectory()
EMPTY = os.path.join(FOLDER.name, "empty.json")
with open(EMPTY, "w") as f:
    json.dump({"version": 1, "searched_at": None, "entries": []}, f)
CBC, TC, UKR = feeds.ALL


def ago(**kw):
    return T - dt.timedelta(**kw)


def rss(rows, head=""):
    items = "".join("<item><title>%s</title><link>%s</link><pubDate>%s</pubDate></item>" % (
        t, u, w if isinstance(w, str) else w.strftime("%a, %d %b %Y %H:%M:%S +0000")) for t, u, w in rows)
    return ('<?xml version="1.0"?>%s<rss><channel>%s</channel></rss>' % (head, items)).encode()


LINKS = {"CBC News": "https://www.cbc.ca/news/world/a-%s", "TechCrunch": "https://techcrunch.com/2026/12/23/a-%s/",
         "Ukrinform": "https://www.ukrinform.net/rubric-world/a-%s.html"}


def link(name, n):
    return LINKS[name] % n


def head(o, d, h, n, t="12:00"):
    return {"o": o, "d": d, "t": "%sT%s:00Z" % (d, t) if t else "", "h": h, "u": "https://news.example.com/%s/%s" % (o.replace(" ", ""), n)}


class Net:
    """Answers the outlets' feeds. .extra: more items for one outlet; .broken: outlet -> exception or bytes."""

    def __init__(self, now=T):
        self.now, self.extra, self.broken, self.asked = now, {}, {}, []

    def __call__(self, url, **kw):
        self.asked.append((url, kw))
        name = next(o.name for o in feeds.ALL if url in o.urls)
        bad = self.broken.get(name)
        if isinstance(bad, Exception):
            raise bad
        if bad is not None:
            return 200, bad
        rows = [("Ordinary headline number %d of the day" % n, link(name, "%s-%d" % (self.now.strftime("%d%H"), n)),
                 self.now - dt.timedelta(hours=n)) for n in range(20)]
        return 200, rss(rows + self.extra.get(name, []))


def go(net, folder=None, now=None, file=EMPTY, log=QUIET):
    return rounds.update(folder, now or net.now, net, log, file)


class Rule(unittest.TestCase):
    @unittest.skipUnless(STUDY, "set BIG_EVENTS_STUDY to the study's work folder")
    def test_same_as_the_study(self):
        def load(name):
            with open(os.path.join(STUDY, name), encoding="utf-8") as f:
                return json.load(f)

        def plain(found, lo, hi):
            return [{"day": e["day"], "heads": [{k: r[k] for k in "odhu"} for r in e["m"]]}
                    for e in found if lo <= e["day"] <= hi]
        heads = load("heads.json")
        for name, lo, hi in (("res_tune.json", "2026-09-24", "2026-11-07"), ("res_score.json", "2026-11-08", "2026-12-23")):
            rows = [{k: r[k] for k in "odhu"} for r in heads if "2026-09-23" <= r["d"] <= hi]
            want = load(name)
            for area in rule_v1.AREAS:
                got = plain(rule_v1.find(copy.deepcopy(rows), areas=(area,)), lo, hi)
                self.assertEqual(got, [{"day": e["day"], "heads": e["heads"]} for e in want[area]["entries"]], (name, area))
        want = load("res_v2.json")
        rows = [{k: r[k] for k in "odhu"} for r in heads if "2026-09-23" <= r["d"] <= "2026-12-23"]
        for key, drop in (("all2", ()), ("nocnn2", ("CNN",))):
            got = plain(rule_v2.find([dict(r) for r in rows if r["o"] not in drop], areas=("cyber",)), "2026-09-24", "2026-12-23")
            self.assertEqual(got, [{"day": e["day"], "heads": e["heads"]} for e in want[key]], key)

    def sample(self):
        rows = [head(o, (T.date() - dt.timedelta(days=d)).isoformat(), "Ordinary story %s about gardens %d" % (o, d), "%d" % d)
                for d in range(1, 46) for o in ("CBC News", "Ukrinform", "BBC", "TechCrunch")]
        for n, o in enumerate(("CBC News", "Ukrinform", "BBC", "TechCrunch", "The Record")):
            rows.append(head(o, "2026-12-22", "Hackers breach Zanzibank systems, millions of customers affected", "zan%d" % n))
        return rows

    def test_both_versions_find_an_attack_in_many_outlets(self):
        for rule in (rule_v1, rule_v2):
            found = [e for e in rule.find(self.sample()) if e["area"] == "cyber"]
            self.assertEqual(len(found), 1, rule.NAME)
            self.assertEqual(len(found[0]["m"]), 5)
            self.assertTrue(rule.NAME and rule.NEEDS and rule.OUTLETS)

    def test_version_2_puts_version_1_back(self):
        before = rule_v1.CYB, rule_v1.passes
        rule_v2.find(self.sample())
        self.assertEqual((rule_v1.CYB, rule_v1.passes), before)

    def test_areas_not_asked_for_do_not_come(self):
        self.assertEqual(rule_v2.find(self.sample(), areas=("military",)), [])
        self.assertEqual(rounds.areas(), ("cyber", "military"))
        with mock.patch.object(rounds, "MILITARY", False):
            self.assertEqual(rounds.areas(), ("cyber",))

    def test_long_hostile_headlines_are_quick(self):
        words = ["hackers " * 27, "usps " * 44, "a " * 110, "breach of " * 22, "hackers breach the a b c d e " * 7, "’" * 220]
        rows = [head("CBC News", "2026-12-22", (w * 3)[:220], "x%d" % n) for n, w in enumerate(words * 40)]
        began = time.monotonic()
        rule_v2.find(rows, areas=("cyber", "military"))
        for r in rows[:6]:
            entries.standing([{"headline": r["h"], "link": r["u"]}] * 40)
        self.assertLess(time.monotonic() - began, 5)


class Feeds(unittest.TestCase):
    def test_headline_link_outlet_time_only(self):
        raw = rss([("Tanks &amp;amp; &lt;b&gt;talks&lt;/b&gt; in the capital today", link("CBC News", 1) + "?cmp=rss#x", ago(hours=1))])
        rows, reach = feeds.parse(CBC, raw.replace(b"</item>", b"<description>ARTICLE TEXT</description></item>"), T)
        self.assertEqual(rows, [{"o": "CBC News", "d": "2026-12-23", "t": "2026-12-23T16:00:00Z",
                                 "h": "Tanks & talks in the capital today", "u": link("CBC News", 1)}])

    def test_refuses_document_types_and_entities(self):
        bomb = '<!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
        outside = '<!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
        for text in (bomb, outside, "<!DOCTYPE rss>"):
            with self.assertRaises(SourceError):
                feeds.parse(CBC, rss([("A headline long enough", link("CBC News", 1), ago(hours=1))], text), T)
        for raw in (b"", b"<html>", b"\xff\xfe\x00", b"<a>" * 100000, b"{}"):
            with self.assertRaises(SourceError):
                feeds.parse(CBC, raw, T)

    def test_foreign_and_unsafe_links_are_left_out(self):
        good = ("A headline that is long enough", link("CBC News", "good"), ago(hours=1))
        bad = ["http://www.cbc.ca/news/a", "https://evil.example/news/a", "https://cbc.ca.evil.example/news/a",
               "javascript:alert(1)", "https://user:pw@www.cbc.ca/news/a", "https://www.cbc.ca/sports/a", ""]
        rows, _ = feeds.parse(CBC, rss([good] + [("Another long enough headline", u, ago(hours=2)) for u in bad]), T)
        self.assertEqual([r["u"] for r in rows], [good[1]])

    def test_times(self):
        self.assertIsNone(feeds.moment("yesterday"))
        self.assertIsNone(feeds.moment(None))
        rows, _ = feeds.parse(CBC, rss([("A headline from the far future", link("CBC News", 1), T + dt.timedelta(days=2)),
                                        ("A headline that is on time today", link("CBC News", 2), ago(hours=1)),
                                        ("A second headline on time today", link("CBC News", 3), ago(hours=1))]), T)
        self.assertEqual(len(rows), 2)
        with self.assertRaises(SourceError):  # most dates unreadable: the format has changed
            feeds.parse(CBC, rss([("A headline with a bad date", link("CBC News", n), "soon") for n in range(5)]), T)

    def test_many_and_long(self):
        rows, _ = feeds.parse(CBC, rss([("Headline " + "word " * 200, link("CBC News", n), ago(hours=1)) for n in range(900)]), T)
        self.assertLessEqual(len(rows), feeds.MOST)
        self.assertLessEqual(max(len(r["h"]) for r in rows), feeds.LONGEST)

    def test_requests_are_bounded(self):
        net = Net()
        go(net)
        self.assertEqual(len(net.asked), sum(len(o.urls) for o in feeds.ALL))
        for url, kw in net.asked:
            self.assertTrue(url.startswith("https://"))
            self.assertLessEqual(kw["max_bytes"], 1024 * 1024)
            self.assertTrue(kw["timeout"] <= 6 and kw["deadline"])


class Store(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = temporary.name
        self.path = os.path.join(self.folder, rounds.FILE)

    def test_a_steady_day_is_known_and_a_gap_is_not(self):
        s = memory.Store(T)
        for h in range(72, -1, -2):
            s.now = ago(hours=h)
            if not 20 < h < 40:
                s.read_ok("CBC News", s.now - dt.timedelta(hours=4))
        s.now = T
        self.assertTrue(s.knows("CBC News", "2026-12-21"))      # read all day
        self.assertFalse(s.knows("CBC News", "2026-12-22"))     # the gap
        self.assertFalse(s.knows("CBC News", "2026-12-10"))     # never read
        self.assertEqual(s.well_read(["CBC News"]), ["2026-12-21"])

    def test_a_missing_day_is_never_quiet(self):
        net = Net()
        out = go(net, self.folder)["status"]
        self.assertEqual(out["days_known"], 0)
        self.assertEqual(len(out["days_not_read"]), out["days_needed"])
        self.assertFalse(out["nothing_large_allowed"])
        self.assertTrue(out["reset_on"])

    def test_silence_needs_enough_outlets(self):
        s = memory.Store(T)
        names = [o.name for o in feeds.ALL]
        for n in names:
            s.read_ok(n, ago(days=5))
        few = rounds.status(rule_v2, s, names, s.well_read(names), None)
        self.assertEqual((few["outlets_not_read"], few["enough_outlets"], few["nothing_large_allowed"]), ({}, False, False))
        with mock.patch.object(rule_v2, "OUTLETS", names):
            self.assertTrue(rounds.status(rule_v2, s, names, s.well_read(names), None)["nothing_large_allowed"])
            self.assertFalse(rounds.status(rule_v2, s, names, [], "rule failed")["nothing_large_allowed"])
            s.now = T + dt.timedelta(days=1)
            self.assertFalse(rounds.status(rule_v2, s, names, [], None)["nothing_large_allowed"])

    def test_kept_between_runs(self):
        go(Net(), self.folder)
        first = memory.load(self.path, T, QUIET)
        later = Net(T + dt.timedelta(hours=1))
        go(later, self.folder)
        second = memory.load(self.path, later.now, QUIET)
        self.assertGreater(len(second.rows), len(first.rows))
        self.assertEqual(len(second.spans["CBC News"]), 1)      # the readings touch: no hole
        self.assertEqual(second.reset_on, first.reset_on)

    def test_a_lost_damaged_or_future_file_starts_over(self):
        go(Net(), self.folder)
        with open(self.path, "rb") as f:
            good = f.read()
        future = gzip.compress(gzip.decompress(good).replace(b'"saved_at":"2026', b'"saved_at":"2036'))
        for raw in (b"", b"junk", good[:-40], future, gzip.compress(b"[]"), gzip.compress(b"[" * 200000),
                    gzip.compress(b"0" * (memory.MAX_TEXT + 1)), b"x" * (memory.MAX_FILE + 1)):
            with open(self.path, "wb") as f:
                f.write(raw)
            s = memory.load(self.path, T, QUIET)
            self.assertEqual((s.rows, s.reset_on), ({}, "2026-12-23T17:00:00Z"))
        os.remove(self.path)
        self.assertEqual(memory.load(self.path, T, QUIET).spans, {})

    def test_bad_lines_in_the_file(self):
        go(Net(), self.folder)
        with open(self.path, "rb") as f:
            data = json.loads(gzip.decompress(f.read()))
        n = len(data["heads"]["CBC News"])
        data["heads"]["CBC News"] += [["2026-12-23", "", "<script>alert(1)</script> long enough", "https://evil.example/news/"],
                                      [1], None, ["2026-12-23", "", 7, link("CBC News", 1)]]
        data["heads"]["Unknown"] = [["2026-12-23", "", "A headline long enough", "https://evil.example/"]]
        s = memory.parse(gzip.compress(json.dumps(data).encode()), T)
        self.assertEqual(sum(o == "CBC News" for o, _ in s.rows), n)
        self.assertEqual({o for o, _ in s.rows}, {o.name for o in feeds.ALL})

    def test_a_failed_feed_costs_only_itself(self):
        for bad in (FetchError("cbc timed out"), RuntimeError("x"), b"<html>", b""):
            net, log = Net(), []
            net.broken["CBC News"] = bad
            out = go(net, log=log.append)["status"]
            state = {o["name"]: o for o in out["outlets"]}
            self.assertTrue(state["CBC News"]["error"])
            self.assertIsNone(state["TechCrunch"]["error"])
            self.assertIn("CBC News", out["outlets_not_read"]["2026-12-23"])
            self.assertTrue(any("FAILED" in line for line in log))

    def test_a_hanging_feed_is_left_behind(self):
        net = Net()

        def slow(url, **kw):
            if "ukrinform" in url:
                time.sleep(3)
            return net(url, **kw)
        with mock.patch.object(rounds, "FEED_SECONDS", 1):
            began = time.monotonic()
            out = rounds.update(None, T, slow, QUIET, EMPTY)
        self.assertLess(time.monotonic() - began, 2.5)
        self.assertIn("no answer", {o["name"]: o["error"] for o in out["status"]["outlets"]}["Ukrinform"])

    def test_old_days_leave_and_size_is_bounded(self):
        s = memory.Store(T)
        s.add([dict(head("CBC News", (T.date() - dt.timedelta(days=d)).isoformat(), "Some headline %d" % n, "%d-%d" % (d, n)))
               for d in range(70) for n in range(200)])
        self.assertLessEqual(len(s.rows), memory.KEEP * memory.PER_DAY)
        self.assertGreaterEqual(min(r["d"] for r in s.rows.values()), s.first_day())

    def test_a_full_disk_does_not_cost_the_round(self):
        with mock.patch.object(memory.Store, "save", side_effect=OSError("full")):
            self.assertIn("events", go(Net(), self.folder))


def found(*heads, area="cyber"):
    rows = [head(o, d, h, n) for n, (o, d, h) in enumerate(heads)]
    s = memory.Store(T)
    return entries.build([{"area": area, "day": rows[0]["d"], "first": rows[0]["d"], "m": rows}], s, QUIET)[0], s, rows


class Entries(unittest.TestCase):
    CLAIM = ("BBC", "2026-12-21", "Ransomware gang claims it stole Acme customer data")
    CONFIRM = ("CBC News", "2026-12-22", "Acme confirms data breach affecting millions")
    PLAIN = ("Ukrinform", "2026-12-22", "Acme systems offline after cyberattack")

    def test_claimed_and_confirmed_stay_apart(self):
        e, _, rows = found(self.CLAIM, self.PLAIN)
        self.assertEqual((e["standing"]["claimed"], e["standing"]["confirmed"]), ([rows[0]["u"]], []))
        self.assertIn(entries.ONLY_CLAIMED, e["unknown"])
        e, _, rows = found(self.CLAIM, self.CONFIRM)
        self.assertEqual((e["standing"]["claimed"], e["standing"]["confirmed"]), ([rows[0]["u"]], [rows[1]["u"]]))
        self.assertNotIn(entries.ONLY_CLAIMED, e["unknown"])
        self.assertEqual(e["title"], self.CONFIRM[2])

    def test_wordings(self):
        def side(h):
            return sorted(k for k, v in entries.standing([{"headline": h, "link": "x"}]).items() if v)
        for h, want in ((("Acme has not confirmed the breach"), []), ("Acme yet to confirm data breach", []),
                        ("Police confirm cyberattack on Acme", ["confirmed_by_other"]),
                        ("Acme denies data breach", ["denied"]), ("Acme declines to confirm hack", []),
                        ("Hackers claim responsibility for Acme attack", ["claimed"]),
                        ("Acme admits hackers stole records", ["confirmed"])):
            self.assertEqual(side(h), want, h)

    def test_fields(self):
        e, _, _ = found(self.CLAIM, self.PLAIN)
        self.assertEqual((e["kind"], e["area_label"], e["outlets"], e["headlines"]), ("big_event", "Large cyber attack", 2, 2))
        self.assertEqual((e["cause"], e["found_by"], e["found_labels"]), (None, ["rule"], ["Found by our fixed rule"]))
        self.assertIn(entries.NO_CAUSE, e["unknown"])
        self.assertIn(entries.NO_PLACE, e["unknown"])
        self.assertEqual([r["title"] for r in e["reports"]], [self.CLAIM[2], self.PLAIN[2]])

    def test_a_place_only_where_a_headline_puts_it(self):
        e, _, _ = found(("BBC", "2026-12-22", "Strikes on Iran kill dozens"), ("CBC News", "2026-12-22", "Russia condemns strikes on Iran"),
                        area="military")
        self.assertEqual([p["name"] for p in e["places"]], ["Iran"])
        self.assertIn("Russia", [p["name"] for p in e["named_places"]])
        self.assertIsNone(e["standing"])

    def test_same_name_in_later_runs(self):
        e, s, rows = found(self.CLAIM, self.PLAIN)
        early = head("CBC News", "2026-12-20", "Acme hit by hackers and breach", "early")
        again = entries.build([{"area": "cyber", "day": "2026-12-20", "first": "2026-12-20", "m": [early] + rows}], s, QUIET)
        self.assertEqual(again[0]["id"], e["id"])

    def test_old_and_politics_are_not_listed(self):
        rows = [head("BBC", "2026-12-10", "Acme hit by hackers", "a")]
        s = memory.Store(T)
        self.assertEqual(entries.build([{"area": "cyber", "day": "2026-12-10", "first": "2026-12-10", "m": rows}], s, QUIET), [])
        rows = [head("BBC", "2026-12-22", "President resigns at once", "a")]
        self.assertEqual(entries.build([{"area": "politics", "day": "2026-12-22", "first": "2026-12-22", "m": rows}], s, QUIET), [])


def example():
    with open(EXAMPLE, encoding="utf-8") as f:
        return json.load(f)


class Listed(unittest.TestCase):
    def load(self, data, hosts=EXAMPLE_HOSTS, raw=None):
        path, self.log = os.path.join(FOLDER.name, "try.json"), []
        with open(path, "wb") as f:
            f.write(json.dumps(data).encode() if raw is None else raw)
        return listed.load(path, T + dt.timedelta(hours=2), self.log.append, only(hosts))

    def test_example_is_good_and_marked_as_made_up(self):
        good, count = self.load(example())
        self.assertEqual((len(good), count["bad"], count["sources_dropped"], count["error"]), (2, 0, 0, None))
        self.assertEqual(count["searched_at"], "2026-12-23T18:00:00Z")
        for e in example()["entries"]:
            self.assertTrue(all("MADE UP" in s["headline"] for s in e["sources"]))

    def test_the_real_file_has_no_broken_line(self):
        with open(listed.FILE, encoding="utf-8") as f:
            data = json.load(f)
        good, count = listed.load(listed.FILE, max(T, dt.datetime.now(dt.timezone.utc)), QUIET)
        self.assertEqual((len(good), count["bad"], count["sources_dropped"], count["error"]), (len(data["entries"]), 0, 0, None))

    def test_the_drafts_would_pass(self):
        good, count = listed.load(os.path.join(ROOT, "docs", "big-entries-drafts.json"), max(T, dt.datetime.now(dt.timezone.utc)), QUIET)
        self.assertEqual((len(good) > 0, count["bad"], count["sources_dropped"], count["error"]), (True, 0, 0, None))

    def test_every_rule(self):
        def change(*path, to=None, remove=False):
            data = example()
            spot = data["entries"][0]
            for step in path[:-1]:
                spot = spot[step]
            if remove:
                del spot[path[-1]]
            else:
                spot[path[-1]] = to
            return data
        s, q = ("sources", 0), ("quotes", 0)
        bad = [change("summary", to="free text"), change("cause", to=None), change("place", remove=True),
               change("found", to="rule"), change("found", to="rule, hand"), change("area", to="politics"),
               change("id", to="Bad Id"), change("id", to="a--b"), change("id", to="a" * 61), change("id", to="ok\n"), change("id", to=5),
               change("date", to="2026-12-25"), change("date", to="2026-02-30"), change("date", to="20261220"),
               change("date", to="２０２６-12-20"), change("date", to=None),
               change("place", to="x" * 81), change("place", to=""), change("place", to="a\nb"),
               change("names", to=[]), change("names", to=["ab"]), change("names", to="Example"), change("names", to=["abc"] * 9),
               change("sources", to=[]), change(*s, "note", to="x"), change(*s, "headline", to="<b>x</b>"),
               change(*s, "headline", to="x" * 221), change(*s, "headline", to=" x"), change(*s, "headline", to="a\u202eb"),
               change(*s, "headline", to=None), change(*s, "outlet", to="x" * 81), change(*s, "date", to=None),
               change(*s, "link", to="http://news.example.com/a"), change(*s, "link", to="javascript:alert(1)"),
               change(*s, "link", to="https://u:p@news.example.com/"), change(*s, "link", to="https://news.example.com/" + "a" * 1001),
               change(*s, "link", to=example()["entries"][0]["sources"][1]["link"]), change(*s, "link", to=["x"]),
               change(*q, "text", to="x" * 401), change(*q, "side", to="unknown"), change(*q, "side", to=["victim"]),
               change(*q, "link", to="https://elsewhere.example.com/"), change(*q, "who", to=""),
               change("not_known", to=["why"]), change("not_known", to="who"), change("not_known", to=[["who"]])]
        for data in bad:
            good, count = self.load(data)
            self.assertEqual((len(good), count["bad"]), (1, 1), data["entries"][0])
            self.assertEqual(len(self.log), 1)
        for junk in (None, 5, "x", [], {}):
            data = example()
            data["entries"][0] = junk
            self.assertEqual(self.load(data)[1]["bad"], 1)

    def test_same_id_twice(self):
        data = example()
        data["entries"][1]["id"] = data["entries"][0]["id"]
        good, count = self.load(data)
        self.assertEqual(([e["area"] for e in good], count["bad"]), (["cyber"], 1))

    def test_unusable_file(self):
        extra, future, version, many = example(), example(), example(), example()
        extra["note"], future["searched_at"], version["version"] = "x", "2027-01-01T00:00:00Z", True
        many["entries"] = many["entries"] * 60
        for data in (extra, future, version, many, [], None):
            good, count = self.load(data)
            self.assertTrue(good == [] and count["error"], data)
        for raw in (b"", b"{", b"\xff", b"[" * 200000, b" " * (listed.MAX_BYTES + 1), b'{"version": NaN}'):
            self.assertTrue(self.load(None, raw=raw)[1]["error"])
        out = go(Net(), file=os.path.join(FOLDER.name, "not-there.json"))
        self.assertTrue(out["status"]["listed"]["error"])
        self.assertFalse(out["status"]["nothing_large_allowed"])

    def test_only_outlets_whose_terms_allow_it(self):
        good, count = self.load(example(), {"water.example.com"})
        self.assertEqual((good, count["not_allowed"], count["sources_dropped"]), ([], 2, 3))  # the one left has no date
        good, count = self.load(example(), {"news.example.com"})
        self.assertEqual((len(good), count["sources_dropped"]), (2, 1))
        self.assertEqual([q["side"] for q in good[0]["quotes"]], ["attacker"])
        self.assertEqual(self.load(example(), {"ample.com"})[0], [])

    def joined(self, *heads, data=None):
        events = [found(*heads)[0]] if heads else []
        given, _ = self.load(data or example())
        return listed.join(events, given, T, ("cyber", "military"))

    def test_an_entry_of_its_own(self):
        out = {e["area"]: e for e in self.joined()}
        e = out["cyber"]
        self.assertEqual((e["found_by"], e["found_labels"]), (["search"], ["Found by our search, approved by us"]))
        self.assertEqual(e["title"], example()["entries"][0]["sources"][0]["headline"])
        self.assertEqual((e["cause"], e["kind"], e["place_text"]), (None, "big_event", "Springfield, Illinois"))
        self.assertEqual((len(e["standing"]["claimed"]), len(e["standing"]["confirmed"])), (1, 1))
        self.assertNotIn(entries.NOT_CONFIRMED_LISTED, e["unknown"])
        self.assertIn(listed.NOT_KNOWN["back"], e["unknown"])
        self.assertEqual(out["military"]["found_labels"], ["Added by hand"])
        self.assertIsNone(out["military"]["standing"])
        self.assertIn(entries.NO_PLACE, out["military"]["unknown"])

    def test_a_claim_alone_is_not_a_confirmation(self):
        data = example()
        del data["entries"][0]["quotes"][0]
        e = next(e for e in self.joined(data=data) if e["area"] == "cyber")
        self.assertEqual(e["standing"]["confirmed"], [])
        self.assertIn(entries.NOT_CONFIRMED_LISTED, e["unknown"])

    HEADS = (("BBC", "2026-12-21", "Hackers breach Example Water systems"), ("CBC News", "2026-12-21", "Example Water hit by cyberattack"))

    def test_joined_with_the_rules_entry(self):
        out = self.joined(*self.HEADS)
        self.assertEqual(len(out), 2)
        e = next(e for e in out if e["area"] == "cyber")
        self.assertEqual(e["found_labels"], ["Found by our fixed rule", "Found by our search, approved by us"])
        self.assertTrue(e["id"].startswith("big:cyber:"))
        self.assertEqual((len(e["quotes"]), len(e["reports"]), e["outlets"]), (2, 4, 2))
        self.assertNotIn(entries.NOT_CONFIRMED, e["unknown"])

    def test_not_joined_when_it_is_something_else(self):
        for heads in ((("BBC", "2026-12-21", "Hackers breach Other Bank systems"),),
                      (("BBC", "2026-12-16", "Hackers breach Example Water systems"),),
                      (("BBC", "2026-12-21", "Example Water opens new plant"),)):
            self.assertEqual(len(self.joined(*heads)), 3, heads)

    def test_search_is_never_called_by_hand(self):
        for heads in ((), self.HEADS):
            for e in self.joined(*heads):
                self.assertEqual("Added by hand" in e["found_labels"], "hand" in e["found_by"])
                if "search" in e["found_by"]:
                    self.assertNotIn("Added by hand", e["found_labels"])

    def test_old_and_switched_off_entries(self):
        given, _ = self.load(example())
        self.assertEqual(listed.join([], given, T + dt.timedelta(days=20), ("cyber", "military")), [])
        self.assertEqual([e["area"] for e in listed.join([], given, T, ("cyber",))], ["cyber"])

    def test_command(self):
        def code(path):
            return subprocess.run([sys.executable, "-m", "world_events.big.listed", path], cwd=ROOT, capture_output=True).returncode
        half = example()
        half["entries"][0]["sources"][0]["link"] = "http://news.example.com/"
        bad = os.path.join(FOLDER.name, "half.json")
        with open(bad, "w") as f:
            json.dump(half, f)
        self.assertEqual((code(EMPTY), code(EXAMPLE), code(bad), code(os.path.join(ROOT, "README.md"))), (0, 0, 1, 2))


class Terms(unittest.TestCase):
    def test_table_list_and_feeds_agree(self):
        with open(listed.OUTLETS, encoding="utf-8") as f:
            outlets = {o["name"]: o for o in json.load(f)["outlets"]}
        with open(os.path.join(ROOT, "docs", "BIG-OUTLETS.md"), encoding="utf-8") as f:
            table = re.findall(r"^\| ([^|]+) \| ([^|]+) \| \*\*(\w+)\*\* \| (yes|no) \|", f.read(), re.M)
        self.assertEqual({(n, h, t, y == "yes") for n, h, t, y in table},
                         {(o["name"], ", ".join(o["hosts"]), o["terms"], o["feed"]) for o in outlets.values()})
        self.assertEqual({n for n, o in outlets.items() if o["feed"]}, {o.name for o in feeds.ALL})
        for o in feeds.ALL:
            self.assertEqual((outlets[o.name]["terms"], set(o.hosts) <= set(outlets[o.name]["hosts"])), ("allowed", True))

    def test_whom_an_entry_may_cite(self):
        with open(listed.OUTLETS, encoding="utf-8") as f:
            data = json.load(f)
        may_cite = listed.citer()
        for o in data["outlets"]:
            for h in o["hosts"]:
                for link in ("https://%s/a" % h, "https://www.%s/a" % h):
                    self.assertEqual(may_cite(link), o["terms"] != "refused", link)
        self.assertTrue(may_cite("https://unlisted.example/a"))  # nobody has checked it: it may show

    def test_the_refusing_are_the_same_in_both_lists(self):
        with open(listed.OUTLETS, encoding="utf-8") as f:
            closed = {h for o in json.load(f)["outlets"] if o["terms"] == "refused" for h in o["hosts"]}
        self.assertEqual(closed - refusing.DOMAINS, {"darkreading.com"})  # its site turned us away; its terms were not read
        with open(refusing.FILE, encoding="utf-8") as f:
            for row in json.load(f):
                self.assertEqual(set(row), {"outlet", "domains", "terms", "read", "reason"})
                self.assertTrue(row["terms"].startswith("https://") and row["reason"] and dt.date.fromisoformat(row["read"]))

    def test_our_wording(self):
        paths = glob.glob(os.path.join(ROOT, "world_events", "big", "*.py")) + glob.glob(os.path.join(ROOT, "docs", "[bB][iI][gG]*"))
        self.assertGreater(len(paths), 8)
        for path in paths:
            with open(path, encoding="utf-8") as f:
                self.assertNotIn("the " + "owner", f.read().lower(), path)


class Switch(unittest.TestCase):
    def page(self, on):
        class Both(Internet):
            def __call__(s, url, headers=None, **kw):
                if any(url in o.urls for o in feeds.ALL):
                    s.big = getattr(s, "big", 0) + 1
                    return Net()(url, **kw)
                return super().__call__(url, headers, **kw)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(big, "ON", on), \
                mock.patch.object(listed, "FILE", EMPTY):
            net = Both()
            data = run(folder, net)
            return data, {n: read(folder, n) for n in sorted(os.listdir(os.path.join(folder, "out")))
                          if n.endswith((".html", ".json"))}, getattr(net, "big", 0), os.listdir(folder)

    def test_off_by_default_and_nothing_is_asked(self):
        self.assertIs(big.ON, False)
        data, _, asked, files = self.page(False)
        self.assertNotIn("big", data)
        self.assertEqual(asked, 0)
        self.assertNotIn(rounds.FILE, files)

    def test_on_changes_only_its_own_part_of_the_data(self):
        off, files_off, _, _ = self.page(False)
        on, files_on, asked, files = self.page(True)
        self.assertGreater(asked, 0)
        self.assertIn(rounds.FILE, files)
        self.assertLessEqual(set(on) - set(off), {"big"})
        if not on.get("big", {}).get("events"):
            self.assertEqual(files_on["index.html"], files_off["index.html"])

    def test_a_crash_leaves_the_page(self):
        with mock.patch.object(rounds, "update", side_effect=RuntimeError("x")):
            data, files, _, _ = self.page(True)
        self.assertNotIn("big", data)
        self.assertIn("index.html", files)


if __name__ == "__main__":
    unittest.main()
