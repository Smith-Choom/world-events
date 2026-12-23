"""A pretend internet made from saved, trimmed real records."""
import datetime as dt
import io
import json
import os
import zipfile

from world_events import match, pipeline
from world_events.net import FetchError
from world_events.sources import cloudflare, gdelt, ioda, netblocks
from world_events.util import UTC, parse_time

HERE = os.path.dirname(os.path.abspath(__file__))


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


class Internet:
    """Answers every address the pipeline asks for. Set .broken[name] to fail a source."""

    def __init__(self, stamp="20261223163000"):
        self.broken = {}
        self.asked = []
        self.stamp = stamp
        self.netblocks = posts("2026-12-21T16:22")
        self.ioda = [alert("region", "2951", "2026-12-23T04:00:00Z", 28, 176)]
        self.gkg = fixture("gdelt_rows.json")
        self.cloudflare = [fixture_cloudflare()]

    def __call__(self, url, headers=None, **kw):
        self.asked.append((url, headers or {}))
        name = ("netblocks" if "mastodon" in url else "ioda" if "ioda" in url else
                "gdelt" if "gdelt" in url else "cloudflare" if "cloudflare" in url else "state")
        mode = self.broken.get(name)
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
        if name == "netblocks":
            return 200, body(self.netblocks)
        if name == "ioda":
            kind = "country" if "entityType=country" in url else "region"
            return 200, body({"data": [a for a in self.ioda if a["entity"]["type"] == kind]})
        if name == "gdelt":
            if url.endswith("lastupdate.txt"):
                return 200, ("1 x http://data.gdeltproject.org/gdeltv2/%s.gkg.csv.zip\n" % self.stamp).encode()
            return 200, gkg_zip(self.gkg)
        if name == "cloudflare":
            return 200, body({"success": True, "result": {"annotations": self.cloudflare}})
        raise FetchError("state answered 404", 404)


def fixture_cloudflare():
    """The record from Cloudflare's documentation, not a live one."""
    path = os.path.join(HERE, "..", "docs", "samples", "cloudflare-outage-from-docs.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)["record"]


def run(folder, net, now=NOW, env=None, url=None, log=None):
    return pipeline.run(os.path.join(folder, "out"), os.path.join(folder, "state.json"), url,
                        env=env or {}, now=at(now), fetch=net, log=log or (lambda *a: None))


def read(folder, name):
    with open(os.path.join(folder, "out", name), encoding="utf-8") as f:
        return f.read()
