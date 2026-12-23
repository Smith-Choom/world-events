"""Cloudflare Radar outage annotations.

Written from the record in Cloudflare's own documentation
(docs/samples/cloudflare-outage-from-docs.json). The first live read, on 2026-12-23,
succeeded; its records have not yet been checked by hand against this code. It stays
switched off while CLOUDFLARE_API_TOKEN is empty.

Data: Cloudflare Radar, CC BY-NC 4.0.
"""
import datetime as dt
import re

from . import SourceError
from .common import clean_reports, load_json, report
from ..places import COUNTRIES, REGIONS, country_name, fold
from ..util import clean, iso, make_cause, parse_time, safe_url

NAME, LABEL, KIND, STALE_HOURS = "cloudflare", "Cloudflare Radar", "outage", 3
HOME = "https://radar.cloudflare.com/"
API = "https://api.cloudflare.com/client/v4/radar/annotations/outages?dateRange=28d&format=json&limit=200"
FALLBACK_LINK = "https://radar.cloudflare.com/outage-center"
KEEP_DAYS = 8


def enabled(env):
    return bool(env.get("CLOUDFLARE_API_TOKEN", "").strip())


def _origin(link):
    """A Cloudflare entry that points at NetBlocks is not a second witness."""
    if link and re.match(r"https://(?:www\.)?(?:netblocks\.org|mastodon\.social/@netblocks)", link):
        return "netblocks"
    return NAME


def normalize(row):
    try:
        start = parse_time(row["startDate"])
        end = parse_time(row.get("endDate"))
        codes = [c for c in row.get("locations") or [] if c in COUNTRIES]
        if start is None or (row.get("endDate") and end is None):  # an end we cannot read is not "still going"
            return None
        outage = row.get("outage") or {}
        scope = clean(row.get("scope"), 120)
        places = []
        for cc in codes:
            regions = [name for iso_, name in REGIONS.values()
                       if iso_ == cc and len(name) >= 4 and re.search(r"\b%s\b" % re.escape(fold(name)), fold(scope))]
            for region in sorted(set(regions)) or [None]:
                places.append({"country": cc, "region": region,
                               "name": "%s, %s" % (region, country_name(cc)) if region else country_name(cc)})
        linked = safe_url(row.get("linkedUrl"))
        link = linked or FALLBACK_LINK
        code = str(outage.get("outageCause") or "")
        cause = make_cause(code, LABEL, link) if re.match(r"^[A-Z_]+$", code) and code != "UNKNOWN" else None
        networks = [clean(n.get("name"), 60) for n in row.get("asnsDetails") or [] if isinstance(n, dict)]
        if not networks:
            networks = ["AS%d" % int(n) for n in row.get("asns") or []]
        kind = str(outage.get("outageType") or "")
        where = scope or ", ".join(p["name"] for p in places)
        # No location given: it is listed with no place, and so gets no marker and merges with nothing.
        names = ", ".join(country_name(c) for c in codes) or "place not given"
        title = "Internet outage: %s%s" % (names, " (%s)" % where if where and where != names else "")
        return report(NAME, _origin(linked), "cloudflare:%s" % clean(str(row.get("id") or iso(start) + ",".join(codes)), 100),
                      link, iso(start), places, title, end=iso(end) if end else None, open_=end is None,
                      network=networks[0] if networks else None, cause=cause,
                      extent="nationwide" if kind == "NATIONWIDE" else "regions" if kind == "REGIONAL" and len(places) > 1 else None)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None


def collect(ctx, previous):
    token = ctx.env["CLOUDFLARE_API_TOKEN"].strip()
    data = load_json(ctx.fetch(API, headers={"Authorization": "Bearer " + token})[1])
    try:
        rows = data["result"]["annotations"]
        assert isinstance(rows, list)
    except (KeyError, TypeError, AssertionError):
        raise SourceError("unexpected shape")
    if not rows:
        raise SourceError("no outages listed in 28 days")
    latest = iso(ctx.now + dt.timedelta(hours=1))
    records = [r for r in map(normalize, rows) if r and r["start"] <= latest]
    if not records:
        raise SourceError("no record could be read")
    newest = max(r["start"] for r in records)
    records = [r for r in records
               if r["open"] or (ctx.now - parse_time(r["end"])).days < KEEP_DAYS]
    return {"records": records, "newest": newest}


def clean_data(data):
    return {"records": clean_reports(data)}
