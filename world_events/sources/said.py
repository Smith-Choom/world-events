"""What governments, courts and security companies have said about Russian state hackers and sabotage.

Fixed word rules pick the items; a headline, at most one sentence in the publisher's own words and a link
are kept. Russia's own government is not read. Shared by the six statement sources.
"""
import datetime as dt
import html
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat

from . import SourceError
from ..util import clean, iso, parse_time, safe_url

KEEP_DAYS = 120
KEEP = 40          # newest items kept for each source
QUOTE = 240
CVES = 40

I = re.I
STATE = re.compile(
    r"\b(GRU|FSB|SVR|Kremlin|Main Intelligence Directorate|Federal Security Service|Foreign Intelligence Service|"
    r"Russia(?:n|['’]s)? (?:\w+[- ]){0,2}?(?:government|state|military|intelligence|spies|special services)\b|"
    r"Russian? (?:government|state)[- ](?:sponsored|supported|backed|linked))", I)
CYBER = re.compile(r"\b(cyber[- ]?\w*|hack\w*|malware|botnet|routers?|DNS|phishing|ransomware)\b", I)
RUSSIA = re.compile(r"\b(Russia(?:n|['’]s)?|Kremlin|GRU|FSB|SVR)\b")
WIDE = re.compile(r"\b(sabotage\w*|undersea|subsea|cables?|GPS|jamming|spoofing|arson|disinformation|"
                  r"propagandists?|information manipulation|hybrid|summons|summoned)\b", I)
UKRAINE = re.compile(r"\b(Ukrain\w*|Kyiv|Chornobyl)\b")
# Names that security companies use for Russian state groups. A short list kept by hand.
GROUPS = re.compile(r"\b(Secret Blizzard|Turla|Sandworm|APT ?28|APT ?29|(?:Midnight|Seashell|Forest|Star) Blizzard|"
                    r"Fancy Bear|Cozy Bear|COLDRIVER|COLD RELIC|Gamaredon|Russia[- ](?:aligned|linked|backed|nexus))", I)
# What MITRE's public list says, for a company item that names a group and gives no sentence about it.
MITRE = {"turla": ("G0010", "has been attributed to Russia’s Federal Security Service (FSB)"),
         "sandworm": ("G0034", "has been attributed to Russia’s General Staff Main Intelligence Directorate (GRU)")}
CVE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b")


def plain(text, cap=4000):
    """Feed text with its markup taken off."""
    if not isinstance(text, str):
        return ""
    text = html.unescape(text[:cap * 5])
    text = re.sub(r"<(script|style)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"</(?:p|li|h\d|div)>|<br\s*/?>", ". ", text)
    return clean(html.unescape(re.sub(r"<[^>]*>", " ", text)).replace(" .", "."), cap)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z“\"])", text) if s.strip(" .")]


def government(title, lead):
    """(topic, sentence) when a government or court item is about Russian state hacking or the wider gray zone."""
    parts = [title] + sentences(lead)
    for s in parts:
        if STATE.search(s) and CYBER.search(s):
            return "cyber", s
    if not UKRAINE.search(lead):  # the fighting in Ukraine is not this topic
        for s in parts:
            if RUSSIA.search(s) and WIDE.search(s) and not UKRAINE.search(s):
                return "wide", s
    return None


def company(title, lead):
    """(topic, sentence, group name) when a security company names a Russian state group or state."""
    for s in [title] + sentences(lead):
        found = GROUPS.search(s)
        if found or (STATE.search(s) and CYBER.search(s)):
            return "cyber", s, found.group(1) if found else ""
    return None


def item(title, link, stamp, sentence, topic, **more):
    title, link, stamp = clean(title, 200), safe_url(link), parse_time(stamp)
    if not (title and link and stamp):
        return None
    quote = clean(sentence, QUOTE).strip(" .") if sentence and clean(sentence, 200) != title else ""
    return dict(more, headline=title, link=link, time=iso(stamp), quote=quote, topic=topic)


def rss(ctx, url):
    """The items of a feed as (title, link, time, description). Document types are refused."""
    raw = ctx.fetch(url)[1]

    def refuse(*args):
        raise SourceError("feed declares a document type")
    try:
        probe = expat.ParserCreate()
        probe.StartDoctypeDeclHandler = refuse
        probe.Parse(raw, True)
        root = ET.fromstring(raw)
    except (expat.ExpatError, ET.ParseError, ValueError, LookupError):
        raise SourceError("feed is not readable XML")
    found = []
    for node in root.findall("./channel/item"):
        stamp = _stamp(node.findtext("pubDate"))
        title = clean(node.findtext("title"), 200)
        if stamp and title:
            found.append((title, (node.findtext("link") or "").strip(), stamp, node.findtext("description") or ""))
    nodes = len(root.findall("./channel/item"))
    if not found or len(found) * 2 < nodes:
        raise SourceError("feed is empty or not the expected shape")
    return found


def _stamp(text):
    import email.utils
    try:
        t = email.utils.parsedate_to_datetime((text or "").strip())
        return iso(t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc))
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def keep(ctx, previous, found, newest, days=KEEP_DAYS):
    """This reading added to what was read before: feeds drop old items long before we should."""
    by_link = {r["link"]: r for r in clean_data(previous)["records"]}
    by_link.update((r["link"], r) for r in found if r)
    latest = iso(ctx.now + dt.timedelta(hours=1))
    cutoff = iso(ctx.now - dt.timedelta(days=days))
    rows = sorted((r for r in by_link.values() if cutoff <= r["time"] <= latest),
                  key=lambda r: (r["time"], r["link"]), reverse=True)[:KEEP]
    return {"records": rows, "newest": newest}


def clean_data(data):
    out = []
    rows = data.get("records") if isinstance(data, dict) else None
    for r in rows if isinstance(rows, list) else []:
        try:
            more = {}
            if r.get("cves"):
                more["cves"] = [c for c in r["cves"] if isinstance(c, str) and CVE.fullmatch(c)][:CVES]
            if r.get("group") in MITRE:
                more["group"] = r["group"]
            got = item(r["headline"], r["link"], r["time"], r["quote"],
                       "wide" if r["topic"] == "wide" else "cyber", **more)
            if got:
                out.append(got)
        except (KeyError, TypeError, AttributeError):
            continue
    return {"records": out}
