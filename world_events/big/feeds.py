"""The live feeds: headline, link, outlet and time. Never article text, and only from outlets whose terms allow it."""
import datetime as dt
import email.utils
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET
from xml.parsers import expat

from ..sources import SourceError
from ..util import UTC, clean, iso, parse_time, safe_url

MAX_BYTES = 1024 * 1024
MOST = 400          # items taken from one feed
SHORTEST = 15       # letters; shorter is a section name, not a headline (the study's own limit)
LONGEST = 220

class Outlet:
    def __init__(self, name, urls, hosts, keep="", drop=""):
        self.name, self.urls, self.hosts = name, tuple(urls), tuple(hosts)
        self.keep, self.drop = re.compile(keep), re.compile(drop) if drop else None

    def link(self, value):
        """The address without its tracking tail, if it is this outlet's own and a section that counts."""
        link = safe_url(html.unescape(value or "").strip().split("?")[0].split("#")[0])
        if not link:
            return None
        parts = urllib.parse.urlsplit(link)
        if not any(parts.hostname == h or parts.hostname.endswith("." + h) for h in self.hosts):
            return None
        if not self.keep.search(parts.path) or (self.drop and self.drop.search(parts.path)):
            return None
        return link


# Only outlets whose own published terms clearly allow a headline and a link on a public, non-commercial page.
# docs/BIG-OUTLETS.md holds the reading of every outlet looked at. To add one, change its row there first: a test
# compares the two. An outlet the rule was not tuned on counts as general press unless the rule lists it as cyber press.
_CBC = "https://www.cbc.ca/webfeed/rss/rss-"
ALL = (
    Outlet("CBC News", [_CBC + n for n in ("topstories", "world", "politics", "technology")], ["cbc.ca"], r"^/news/"),
    Outlet("TechCrunch", ["https://techcrunch.com/feed/", "https://techcrunch.com/category/security/feed/"],
           ["techcrunch.com"], r"^/\d{4}/\d\d/\d\d/"),
    Outlet("Ukrinform", ["https://www.ukrinform.net/rss/block-lastnews"], ["ukrinform.net"], r"^/rubric-"),
)
BY_NAME = {o.name: o for o in ALL}

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_DAY = re.compile(r"/(20\d\d)/(\d{1,2}|[a-z]{3})/(\d{1,2})/|/(20\d\d)(\d\d)(\d\d)-")


def day_in(link):
    """The day an address carries, as '2026-12-23', or None."""
    m = _DAY.search(link)
    if not m:
        return None
    year, month, day = m.group(1, 2, 3) if m.group(1) else m.group(4, 5, 6)
    month = _MONTHS.index(month) + 1 if month in _MONTHS else int(month) if month.isdigit() else 0
    try:
        return dt.date(int(year), month, int(day)).isoformat()
    except ValueError:
        return None


def headline(value):
    text = clean(html.unescape(re.sub(r"<[^<>]{0,300}>", "", (value or "")[:2000])), LONGEST)
    return text if len(text) >= SHORTEST else None


def row(outlet, title, link, stamp=None, day=None):
    """One headline as it is kept, or None. The day in the address comes first, as in the study the rule was tuned on."""
    link = outlet.link(link)
    title = headline(title)
    day = (day_in(link) if link else None) or day or (stamp.date().isoformat() if stamp else None)
    if not (link and title and day):
        return None
    return {"o": outlet.name, "d": day, "t": iso(stamp) if stamp else "", "h": title, "u": link}


def moment(text):
    """A feed's time in the feed's own time zone, or None."""
    text = (text or "").strip()[:60]
    try:
        t = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError, OverflowError):
        try:
            t = dt.datetime.fromisoformat(re.sub(r"\.\d+", "", text).replace("Z", "+00:00"))
        except ValueError:
            return None
    try:
        t = t if t.tzinfo else t.replace(tzinfo=UTC)
        return t if parse_time(t.isoformat()) else None
    except (ValueError, OverflowError):
        return None


def tree(raw):
    """Readable XML with no document type or entities of its own: they are how hostile XML blows up."""
    def refuse(*args):
        raise SourceError("feed declares a document type")
    try:
        probe = expat.ParserCreate()
        probe.StartDoctypeDeclHandler = refuse
        probe.EntityDeclHandler = refuse
        probe.Parse(raw, True)
        return ET.fromstring(raw)
    except (expat.ExpatError, ET.ParseError, ValueError, LookupError, RecursionError):
        raise SourceError("feed is not readable XML")


def _fields(node):
    """The first text of each tag inside an item, whatever its namespace."""
    out = {}
    for child in node.iter():
        if child is not node and isinstance(child.tag, str) and child.text and child.text.strip():
            out.setdefault(child.tag.rpartition("}")[2], child.text)
    return out


def parse(outlet, raw, now):
    """(rows, reach) of one feed. reach: a time since when the feed surely holds everything it was given."""
    rows, times, seen = [], [], 0
    for node in tree(raw).iter():
        if not isinstance(node.tag, str) or node.tag.rpartition("}")[2] not in ("item", "url"):
            continue
        seen += 1
        if seen > MOST:
            break
        f = _fields(node)
        stamp = moment(f.get("pubDate") or f.get("publication_date") or f.get("date"))
        if stamp is None or stamp > now + dt.timedelta(hours=1):
            continue
        times.append(stamp)
        got = row(outlet, f.get("title"), f.get("link") or f.get("loc"), stamp)
        if got and got["d"] <= (now + dt.timedelta(hours=14)).date().isoformat():
            rows.append(got)
    if not times or len(times) * 2 < min(seen, MOST):
        raise SourceError("feed is empty or not the expected shape")
    # Some feeds hold a few old items on purpose, so the oldest one proves nothing. Three in four are newer than this.
    times.sort()
    return rows, times[len(times) // 4]
