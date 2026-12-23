"""NetBlocks posts on Mastodon. Their own words, a short quote and a link."""
import email.utils
import html.parser
import re
import xml.etree.ElementTree as ET

from . import SourceError
from .common import clean_reports, load_json, report
from ..net import FetchError
from ..places import find_places
from ..util import clean, iso, make_cause, parse_time, safe_url

NAME, LABEL, KIND, STALE_HOURS = "netblocks", "NetBlocks", "outage", 3
HOME = "https://netblocks.org/"
API = ("https://mastodon.social/api/v1/accounts/109301561821223073/statuses"
       "?limit=40&exclude_reblogs=true")
RSS = "https://mastodon.social/@netblocks.rss"
KEEP_DAYS = 8

_SUBJECT = re.compile(r"\b(internet|connectivity|networks?|telecoms?|platforms?|social media|online|offline)\b", re.I)
_TROUBLE = re.compile(r"\b(declin\w+|disrupt\w+|outages?|offline|loss\w*|lost|knocked|collapse\w*|restrict\w+|"
                      r"blackouts?|shutdowns?|cut\w*|down|interrupt\w+|block\w+)\b", re.I)
_NOT_OUTAGE = re.compile(r"not related to (?:country-level )?internet", re.I)
# Words that lead into what NetBlocks says was going on.
_CONNECTOR = re.compile(r"\b(amid|amidst|corresponding (?:to|with)|corresponds (?:to|with)|attributed to|due to|"
                        r"consistent with|following|after|as (?:a|the|an))\b", re.I)
_PLATFORM = re.compile(r"restrictions? to\b|web platforms?|services? (?:\w+ )?(?:are|is) experiencing", re.I)
_NETWORK = re.compile(r"(?:connectivity on|networks? of|disruption (?:on|to) the network of)\s+"
                      r"(?:(?:Russian|Ukrainian|internet|and|cloud|tech|giant|free|speech|hosting|provider)\s+)*"
                      r"([A-Z0-9][\w-]{2,})")


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p"):
            self.parts.append(" ")


def plain(markup):
    parser = _Text()
    parser.feed(markup or "")
    parser.close()
    return clean("".join(parser.parts), 1000)


def sentences(text):
    return [s for s in re.split(r"(?<=[.!?])(?<!\bSt\.)(?<!\bMt\.)(?<!\bDr\.)(?<!\bU\.S\.)\s+(?=[\"“A-Z#])", text) if s]


def split_post(text):
    """(what happened, the words about why or None, text before those words).

    The second is an exact run of characters from the post.
    """
    text = re.sub(r"^[^\w#]*(?:(?:Confirmed|Update|Note|ICYMI|Alert)\s*:\s*)?", "", text)
    parts = sentences(text)
    head = parts[0] if parts else ""
    before = ""
    for sentence in parts:
        found = _CONNECTOR.search(sentence)
        if not found:
            before += sentence + " "
            continue
        before += sentence[:found.start()]
        clause = sentence[found.start():]
        cut = re.search(r";|, (?:leaving|with) |\s*[\U0001F300-\U0001FAFF☀-➿]|\s#\w+\s*$", clause)
        if cut and not re.search(r"\b(per|according|reportedly|describ\w+|claims?)\b", clause[cut.start():]):
            clause = clause[:cut.start()]
        if sentence is parts[0]:
            head = sentence[:found.start()]
        return head.strip(" ,;:"), clause.rstrip(" .,;:") or None, before
    return head.strip(" ,;:"), None, text


def normalize(post_id, link, created, markup, tags=()):
    """One post to a report, or None when it is not about an outage."""
    text, link, start = plain(markup), safe_url(link), parse_time(created)
    if not text or not link or start is None or not str(post_id).isdigit():
        return None
    if _NOT_OUTAGE.search(text) or not (_SUBJECT.search(text) and _TROUBLE.search(text)):
        return None
    head, why, before = split_post(text)
    if not head:
        return None
    head = head.rstrip(" .📉🔌🌀")
    network = _NETWORK.search(before)
    extent = None
    if re.search(r"nation-?wide|nation-scale|national (?:blackout|outage)|across the country", before, re.I):
        extent = "nationwide"
    elif re.search(r"multiple regions|much of", before, re.I):
        extent = "regions"
    places = find_places(before, tags)
    name = network.group(1) if network else None
    if name and any(name in p["name"] for p in places):
        name = None
    return report(NAME, NAME, "netblocks:%s" % post_id, link, iso(start), places, clean(head, 220),
                  network=name, cause=make_cause(why, LABEL, link) if why else None,
                  time_kind="reported", mergeable=not _PLATFORM.search(head), extent=extent,
                  # A post written after the fact: the outage began earlier.
                  lookback=24 if re.search(r"\bearlier today\b", text, re.I) else 0)


def _from_api(body):
    rows = load_json(body)
    if not isinstance(rows, list) or not rows:
        raise SourceError("no posts in the answer")
    posts = []
    for r in rows:
        if isinstance(r, dict) and not r.get("reblog"):
            tags = [t["name"] for t in r.get("tags") or [] if isinstance(t, dict) and isinstance(t.get("name"), str)]
            posts.append((r.get("id"), r.get("url"), r.get("created_at"), r.get("content"), tags))
    return posts


def _from_rss(body):
    try:
        if b"<!DOCTYPE" in body or b"<!ENTITY" in body:
            raise ValueError
        items = ET.fromstring(body).iter("item")
        posts = []
        for item in items:
            link = item.findtext("link") or ""
            created = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            tags = [c.text for c in item.findall("category") if c.text]
            posts.append((link.rstrip("/").rsplit("/", 1)[-1], link, created.isoformat(),
                          item.findtext("description"), tags))
    except (ET.ParseError, ValueError, TypeError):
        raise SourceError("feed is not readable")
    if not posts:
        raise SourceError("no posts in the feed")
    return posts


def enabled(env):
    return True


def collect(ctx, previous):
    try:
        posts = _from_api(ctx.fetch(API)[1])
    except (FetchError, SourceError):
        posts = _from_rss(ctx.fetch(RSS)[1])
    times = [t for t in (parse_time(p[2]) for p in posts) if t]
    if not times:
        raise SourceError("posts have no readable times")
    records = [normalize(*p) for p in posts]
    records = [r for r in records if r and (ctx.now - parse_time(r["start"])).days < KEEP_DAYS]
    return {"records": records, "newest": iso(max(times))}


def clean_data(data):
    return {"records": clean_reports(data)}
