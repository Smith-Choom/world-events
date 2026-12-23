"""Military news feeds. Headline, outlet, time and link only: news, never alerts."""
import datetime as dt
import email.utils
import xml.etree.ElementTree as ET

from . import SourceError
from ..util import clean, iso, parse_time, safe_url

KEEP_DAYS = 7


def _item(node, outlet):
    title, link = clean(node.findtext("title"), 200), safe_url((node.findtext("link") or "").strip())
    try:
        stamp = email.utils.parsedate_to_datetime((node.findtext("pubDate") or "").strip())
        stamp = stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)
        stamp = iso(stamp)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    return {"headline": title, "outlet": outlet, "link": link, "time": stamp} if title and link else None


def read(ctx, url, outlet):
    try:
        text = ctx.fetch(url)[1].decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SourceError("feed is not readable text")
    # No document types or entities: they are how hostile XML blows up.
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise SourceError("feed declares a document type")
    try:
        root = ET.fromstring(text)
    except (ET.ParseError, ValueError):
        raise SourceError("feed is not readable XML")
    nodes = root.findall("./channel/item")
    found = [x for x in (_item(n, outlet) for n in nodes) if x]
    if not found or len(found) * 2 < len(nodes):
        raise SourceError("feed is empty or not the expected shape")
    latest = iso(ctx.now + dt.timedelta(hours=1))
    found = [x for x in found if x["time"] <= latest]
    cutoff = iso(ctx.now - dt.timedelta(days=KEEP_DAYS))
    return {"records": [x for x in found if x["time"] >= cutoff],
            "newest": max((x["time"] for x in found), default=None)}


def clean_data(data):
    out = []
    rows = data.get("records") if isinstance(data, dict) else None
    for r in rows if isinstance(rows, list) else []:
        try:
            link, stamp = safe_url(r["link"]), parse_time(r["time"])
            if link and stamp:
                out.append({"headline": clean(r["headline"], 200), "outlet": clean(r["outlet"], 40),
                            "link": link, "time": iso(stamp)})
        except (KeyError, TypeError, AttributeError):
            continue
    return {"records": out}
