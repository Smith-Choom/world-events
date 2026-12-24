"""A pretend internet made from saved, trimmed real records."""
import datetime as dt
import io
import json
import os
import zipfile

from world_events import match, pipeline
from world_events.big import listed
from world_events.net import FetchError
from world_events.sources import cloudflare, gdelt, ioda, netblocks
from world_events.util import UTC, iso, parse_time

HERE = os.path.dirname(os.path.abspath(__file__))
listed.FILE = os.path.join(HERE, "fixtures", "no_entries.json")  # what is live today must not decide a test


def fixture(name):
    with open(os.path.join(HERE, "fixtures", name), encoding="utf-8") as f:
        return json.load(f)


def at(text):
    return parse_time(text)


def body(value):
    return json.dumps(value).encode("utf-8")


def posts(*created):
    """The saved NetBlocks posts, or those created at the given times."""
    rows = fixture("netblocks.json")
    if created:
        rows = [r for r in rows if r["created_at"][:16] in created]
        assert len(rows) == len(created), created
    return rows


def post_record(created):
    r = posts(created)[0]
    return netblocks.normalize(r["id"], r["url"], r["created_at"], r["content"], [t["name"] for t in r["tags"]])


def fake_post(text, created="2026-12-21T16:00:00Z", number="1"):
    return netblocks.normalize(number, "https://mastodon.social/@netblocks/" + number, created, "<p>%s</p>" % text)


def alert(kind, code, when, value, normal, feed="bgp", level=None):
    return {"datasource": feed, "entity": {"code": code, "name": code, "type": kind},
            "time": int(at(when).timestamp()), "value": value, "historyValue": normal,
            "level": level or ("normal" if value >= normal * 0.99 else "critical")}


class Ctx:
    def __init__(self, fetch, now, env=None, gdelt_files=None):
        self.fetch, self.now, self.env, self.gdelt_files = fetch, now, env or {}, gdelt_files


def ioda_records(alerts, now, previous=None):
    def fetch(url, **kw):
        kind = "country" if "entityType=country" in url else "region"
        return 200, body({"data": [a for a in alerts if a["entity"]["type"] == kind]})
    return ioda.collect(Ctx(fetch, at(now)), previous or {})


def build(reports, now, articles=()):
    return match.build(reports, list(articles), {}, at(now))


def gkg_row(a):
    row = [""] * 27
    row[1], row[2], row[3], row[4] = a["date"], "1", a["domain"], a["url"]
    row[8], row[9], row[10] = a["themes"], a.get("v1", ""), a.get("locations", "")
    row[26] = "<PAGE_TITLE>%s</PAGE_TITLE>" % a["title"]
    return "\t".join(row)


def gkg_zip(rows, stamp="20261223163000"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(stamp + ".gkg.csv", "".join(gkg_row(r) + "\n" for r in rows))
    return out.getvalue()


def articles(rows=None):
    return [x for x in (gdelt.article(gkg_row(r).split("\t")) for r in (rows or fixture("gdelt_rows.json"))) if x]


NOW = "2026-12-23T17:00:00Z"


FEEDS = ("usni", "navy", "airforce")
NEW = ("cisa", "advisories", "fedreg", "congress") + FEEDS
STATEMENTS = ("ukgov", "doj", "cisaadv", "microsoft", "google", "eset")
HOSTS = (("entityCode=", "iodapast"), ("support.apple.com", "makers"), ("govinfo.gov", "billfiles"),
         ("/full_text/", "ordertext"), ("mastodon", "netblocks"), ("ioda", "ioda"), ("gdelt", "gdelt"), ("cloudflare", "cloudflare"),
         ("gov.uk/api/search", "ukgov"), ("justice.gov/api", "doj"), ("cisa.gov/cybersecurity-advisories", "cisaadv"),
         ("microsoft.com", "microsoft"), ("cloudblog.withgoogle", "google"), ("welivesecurity", "eset"),
         ("cisa", "cisa"), ("cadataapi.state.gov", "advisories"), ("federalregister", "fedreg"),
         ("api.congress.gov", "congress"), ("usni.org", "usni"), ("navy.mil", "navy"), ("af.mil", "airforce"))


def feed(*items):
    """A made-up RSS feed of (title, link, date, description)."""
    rows = "".join("<item><title>%s</title><link>%s</link><pubDate>%s</pubDate><description>%s</description></item>"
                   % row for row in items)
    return ('<?xml version="1.0"?><rss version="2.0"><channel>%s</channel></rss>' % rows).encode("utf-8")


# Made-up statements, one for each source.
def statements():
    day = "Mon, 14 Dec 2026 12:00:00 GMT"
    return {
        "ukgov": body({"results": [{"title": "UK sanctions Russian state hackers", "link": "/government/news/example",
                                    "public_timestamp": "2026-12-14T10:00:00Z",
                                    "description": "The Russian government hacked routers, the UK said."}]}),
        "doj": body({"results": [{"title": "Russian National Sentenced", "date": "1797508800",
                                  "url": "https://www.justice.gov/opa/pr/example",
                                  "teaser": "A hacker working for the Russian government was sentenced."}]}),
        "cisaadv": feed(("Russian State Actors Target Routers", "https://www.cisa.gov/news-events/example", day,
                         "Russian state-sponsored actors exploit routers.")),
        "microsoft": feed(("Secret Blizzard tooling", "https://www.microsoft.com/security/example", day, "A study.")),
        "google": feed(("COLD RELIC phishing", "https://cloud.google.com/blog/example", day, "A study.")),
        "eset": feed(("Sandworm returns", "https://www.welivesecurity.com/en/example", day, "A study.")),
    }


def raw(name):
    with open(os.path.join(HERE, "fixtures", name), "rb") as f:
        return f.read()


# Made-up second places, made from the address that was asked for.
def bill_file(url, actions=None, summary=None, sponsor=None):
    name = url[:-4].rsplit("BILLSTATUS-119", 1)[1]
    kind = name.rstrip("0123456789")
    number = name[len(kind):]
    if actions is None:
        actions = [("2026-12-01", "Passed/agreed to in House: On motion to suspend the rules and pass the bill "
                                  "Agreed to by voice vote."),
                   ("2026-12-10", "Passed/agreed to in Senate: Passed Senate without amendment by Unanimous Consent.")]
    if summary is None:
        summary = ("<summaries><summary><actionDate>2026-11-01</actionDate><actionDesc>Introduced in House</actionDesc>"
                   "<text><![CDATA[<p><strong>Example Act</strong></p><p>This bill directs the Department of Defense "
                   "to report on U.S. readiness. It also does more.</p>]]></text></summary></summaries>")
    if sponsor is None:
        sponsor = "<sponsors><item><fullName>Rep. Doe, Jane Q. [D-NC-1]</fullName></item></sponsors>"
    rows = "".join("<item><actionDate>%s</actionDate><text>%s</text></item>" % a for a in actions)
    return ('<?xml version="1.0"?><billStatus><bill><number>%s</number><type>%s</type><actions>%s</actions>%s%s'
            "</bill></billStatus>" % (number, kind.upper(), rows, summary, sponsor)).encode("utf-8")


def order_text(url):
    number = url.rsplit("/", 1)[1][:-4]
    return ("<html><body><pre>\n[FR Doc No: %s]\n[[Page 1]]\n Section 1. Purpose and Policy. Text.\n"
            " Sec. 2. Definitions. Text.\n Sec. 3. General Provisions. Text.\n</pre></body></html>"
            % number).encode("utf-8")


class Internet:
    """Answers every address the pipeline asks for. Set .broken[name] to fail a source."""

    def __init__(self, stamp=None):
        self.broken = {}
        self.asked = []
        self.stamp = stamp  # None: a news file half an hour old, whatever the time of the run
        self.now = at(NOW)
        self.netblocks = posts("2026-12-21T16:22")
        self.ioda = [alert("region", "2951", "2026-12-23T04:00:00Z", 28, 176)]
        self.gkg = fixture("gdelt_rows.json")
        self.cloudflare = [fixture_cloudflare()]
        self.cisa = fixture("cisa.json")
        self.advisories = fixture("advisories.json")
        self.fedreg = fixture("fedreg.json")
        self.congress = fixture("congress.json")
        self.feeds = {n: raw(n + ".xml") for n in FEEDS}
        self.said = statements()
        self.maker_page = b"<p>Nothing about attacks.</p>"
        self.titles = {}  # "hr_2625" to the official title

    def latest(self):
        t = self.now - dt.timedelta(minutes=30)
        return t.replace(minute=t.minute // 15 * 15, second=0).strftime("%Y%m%d%H%M%S")

    def __call__(self, url, headers=None, **kw):
        self.asked.append((url, headers or {}))
        name = next((n for part, n in HOSTS if part in url), "published")
        mode = self.broken.get(name)
        if name == "cisa" and "github" not in url:
            mode = mode or self.broken.get("cisa_primary")
        if mode == "timeout":
            raise FetchError("%s timed out" % name)
        if mode == "403":
            raise FetchError("%s answered 403" % name, 403)
        if mode == "empty":
            return 200, b""
        if mode == "broken":
            return 200, b'{"data": [{"truncated'
        if mode == "crash":
            raise RuntimeError("something nobody expected " + repr(headers))
        if name == "iodapast":
            return 200, body({"data": [a for a in self.ioda if "entityType=%s" % a["entity"]["type"] in url
                                       and "entityCode=%s" % a["entity"]["code"] in url]})
        if name == "billfiles":
            return 200, bill_file(url)
        if name == "ordertext":
            return 200, order_text(url)
        if name == "makers":
            return 200, self.maker_page
        if name == "netblocks":
            return 200, body(self.netblocks)
        if name == "ioda":
            kind = "country" if "entityType=country" in url else "region"
            # IODA always has something recent: here a country reading that is normal.
            quiet = alert("country", "ZW", iso(self.now - dt.timedelta(minutes=10)), 100, 100)
            return 200, body({"data": [a for a in self.ioda + [quiet] if a["entity"]["type"] == kind]})
        if name == "gdelt":
            if url.endswith("lastupdate.txt"):
                return 200, ("1 x http://data.gdeltproject.org/gdeltv2/%s.gkg.csv.zip\n" % (self.stamp or self.latest())).encode()
            return 200, gkg_zip(self.gkg)
        if name == "cloudflare":
            return 200, body({"success": True, "result": {"annotations": self.cloudflare}})
        if name in ("cisa", "advisories", "fedreg"):
            return 200, body(getattr(self, name))
        if name in self.said:
            return 200, self.said[name]
        if name == "congress":
            if url.split("?")[0].endswith("/titles"):
                kind, number = url.split("?")[0].split("/")[-3:-1]
                title = self.titles.get("%s_%s" % (kind, number))
                return 200, body({"titles": [{"titleType": "Official Title as Introduced", "title": title}]
                                  if title else []})
            if "offset=" in url:
                return 200, body({"bills": self.congress["bills"]})
            kind, number = url.split("?")[0].split("/")[-2:]
            detail = self.congress["details"].get("%s_%s" % (kind, number))
            if detail is None:
                if self.congress.get("no_more_details"):
                    raise FetchError("api.congress.gov answered 404", 404)
                detail = {"policyArea": {"name": "Energy"}}
            return 200, body({"bill": detail})
        if name in self.feeds:
            return 200, self.feeds[name]
        raise FetchError("state answered 404", 404)


def fixture_cloudflare():
    """The record from Cloudflare's documentation, not a live one."""
    path = os.path.join(HERE, "..", "docs", "samples", "cloudflare-outage-from-docs.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)["record"]


def _told(net, now):
    if isinstance(net, Internet):
        net.now = at(now)
    return net


def run(folder, net, now=NOW, env=None, url=None, log=None):
    return pipeline.run(os.path.join(folder, "out"), os.path.join(folder, "state.json"), url,
                        env=env or {}, now=at(now), fetch=_told(net, now), log=log or (lambda *a: None))


def read(folder, name):
    with open(os.path.join(folder, "out", name), encoding="utf-8") as f:
        return f.read()
