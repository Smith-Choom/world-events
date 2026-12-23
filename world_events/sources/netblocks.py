"""NetBlocks posts on Mastodon. Their own words, a short quote and a link."""
import datetime as dt
import email.utils
import html.parser
import re
import xml.etree.ElementTree as ET

from . import SourceError
from .common import clean_reports, load_json, report
from ..net import FetchError
from ..places import find_places, fold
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
# A clause that only says how long, or names the outage itself, gives no cause.
_NO_CAUSE = re.compile(
    r"(?:(?:a|an|the|its|this|that|more|than|nearly|almost|over|about|around|at|least|some|several|many|one|two|"
    r"three|four|five|six|seven|eight|nine|ten|\d[\d,.]*|\d+[- ](?:hour|day|week|month)(?:[- ]long)?|hours?|days?|"
    r"weeks?|months?|of|long|lengthy|prolonged|brief|nation-?wide|nation-scale|national|near-total|total|partial|"
    r"widespread|major|significant|previous|earlier|recent|internet|network|telecoms?|mobile|connectivity|digital)"
    r"[\s-]+)*(?:outages?|blackouts?|shutdowns?|disruptions?|restrictions?|downtime|offline|hours?|days?|weeks?|months?)"
    r"(?:\s+(?:in|on|across)\s+#?[\w'’-]+)?", re.I)
# Words that say service came back. "Partial recovery" mentioned beside an outage is not one of them.
_RESTORED = re.compile(
    r"\b(restored|resum(?:ed|es|ing)|returning|returns|returned|recover(?:ed|s|ing)|back online|coming back|"
    r"restoration of|recovery of|(?:blackout|shutdown|outage) (?:is over|has ended|has been lifted)|"
    r"(?:show|indicate|confirm)s? (?:a |an |the )?(?:\w+ )?(?:restoration|recovery|return))\b", re.I)
_NOT_YET = re.compile(r"\b(?:not|no|yet to(?: be)?|without|until|before|power|electricity|supply)(?:\s+\w+){0,2}\s*$", re.I)
_STILL_DOWN = re.compile(r"\bremains?(?: \w+)? (?:offline|down|disrupted|cut off|restricted|blocked)\b", re.I)
_HEDGED = re.compile(r"\b(partial\w*|partly|some|gradual\w*|begin\w*|limited|remain\w*|ongoing|still)\b", re.I)
# A part of a country that may not be in our list of places.
_PART = re.compile(r"\b(parts? of|regions?|provinces?|governorates?|districts?|city|oblasts?)\b", re.I)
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


def _strip_lead(text):
    """Without the leading signs and labels. ℹ counts as a letter, so it is named."""
    return re.sub(r"^(?:[^\w#]|ℹ|(?:Confirmed|Update|Note|ICYMI|Alert)\s*:)*", "", text)


def _whole(head, cap=220):
    """A title that ends where a clause ends."""
    head = head.split(";")[0].strip(" ,:.📉🔌🌀")
    if len(head) > cap:
        cut = max(head.rfind(", ", 0, cap), head.rfind(" as ", 0, cap))
        if cut > 40:
            head = head[:cut]
    while re.search(r"\b(?:is|are|was|were|comes|and|which|that|with|as)$", head) and "," in head:
        head = head.rsplit(",", 1)[0]
    return head


def _cause_at(sentence):
    """Where the words about why begin, or None. Skips "after a 12-hour outage" and the like."""
    found = list(_CONNECTOR.finditer(sentence))
    for number, match in enumerate(found):
        stop = found[number + 1].start() if number + 1 < len(found) else len(sentence)
        said = re.split(r"[;.,!?]", sentence[match.end():stop])[0]
        said = re.sub(r"[^\w\s#'’-]", "", said).strip()
        if not _NO_CAUSE.fullmatch(said):
            return match
    return None


def split_post(text):
    """(what happened, the words about why or None, text before those words).

    The second is an exact run of characters from the post.
    """
    parts = sentences(_strip_lead(text))
    head = parts[0] if parts else ""
    before = ""
    for sentence in parts:
        found = _cause_at(sentence)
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
    return head.strip(" ,;:"), None, _strip_lead(text)


def _main_words(text):
    """The first sentence, without a leading "After ..., " clause."""
    parts = sentences(_strip_lead(text))
    first = parts[0] if parts else ""
    return re.sub(r"^(?:after|following)\b[^,]*,\s*", "", first, flags=re.I)


def says_restored(text):
    """True when the post is about service coming back."""
    main = _main_words(text)
    if _STILL_DOWN.search(main):
        return False
    main = main[:_cause_start(main)]
    return any(not _NOT_YET.search(main[:m.start()]) and
               not re.match(r"\s+(?:of )?(?:power|electricity)\b", main[m.end():], re.I)
               for m in _RESTORED.finditer(main))


def _cause_start(sentence):
    found = _CONNECTOR.search(sentence)
    return found.start() if found else len(sentence)


def _read(post_id, link, created, markup):
    text, link, start = plain(markup), safe_url(link), parse_time(created)
    if not text or not link or start is None or not str(post_id).isdigit():
        return None
    return text, link, start


def _network(text, places):
    found = _NETWORK.search(text)
    name = found.group(1) if found else None
    return None if name and any(name in p["name"] for p in places) else name


def normalize(post_id, link, created, markup, tags=()):
    """One post to a report, or None when it is not about an outage."""
    read = _read(post_id, link, created, markup)
    if not read:
        return None
    text, link, start = read
    if _NOT_OUTAGE.search(text) or not (_SUBJECT.search(text) and _TROUBLE.search(text)) or says_restored(text):
        return None
    head, why, before = split_post(text)
    head = _whole(head)
    if not head:
        return None
    extent = None
    if re.search(r"nation-?wide|nation-scale|national (?:blackout|outage)|across the country", before, re.I):
        extent = "nationwide"
    elif re.search(r"multiple regions|much of", before, re.I):
        extent = "regions"
    places = find_places(before, tags)
    return report(NAME, NAME, "netblocks:%s" % post_id, link, iso(start), places, clean(head, 220),
                  network=_network(before, places), cause=make_cause(why, LABEL, link) if why else None,
                  time_kind="reported", mergeable=not _PLATFORM.search(head), extent=extent,
                  # A post written after the fact: the outage began earlier.
                  lookback=24 if re.search(r"\bearlier today\b", text, re.I) else 0)


def restoration(post_id, link, created, markup, tags=()):
    """A post saying service is fully coming back: where, which network, when and the link."""
    read = _read(post_id, link, created, markup)
    if not read:
        return None
    text, link, start = read
    if not (_SUBJECT.search(text) and says_restored(text)) or _HEDGED.search(text):
        return None
    first = sentences(_strip_lead(text))[0]
    places = find_places(first, tags)
    if _PART.search(first) and not any(p["region"] for p in places):
        return None
    return {"time": start, "link": link, "places": places, "network": _network(first, places),
            "platform": bool(_PLATFORM.search(first))}


def end_restored(records, restorations):
    """Ends the NetBlocks outage a later post clearly names: same place, same network."""
    def where(places):
        return {(p["country"], p["region"]) for p in places}

    for back in sorted(restorations, key=lambda x: x["time"]):
        if back["platform"] or not back["places"]:
            continue
        fits = [r for r in records
                if not r["end"] and r["mergeable"] and r["places"] and where(r["places"]) <= where(back["places"])
                and fold(r["network"] or "") == fold(back["network"] or "") and parse_time(r["start"]) < back["time"]]
        if not fits:
            continue
        latest = max(parse_time(r["start"]) for r in fits)
        for r in fits:
            # Earlier posts about the same outage end with it; an older, separate one does not.
            if latest - parse_time(r["start"]) <= dt.timedelta(hours=24):
                r["end"], r["restored"] = iso(back["time"]), back["link"]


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
        text = body.decode("utf-8-sig")
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            raise ValueError
        items = ET.fromstring(text.encode("utf-8")).iter("item")
        posts = []
        for item in items:
            link = item.findtext("link") or ""
            created = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
            tags = [c.text for c in item.findall("category") if c.text]
            posts.append((link.rstrip("/").rsplit("/", 1)[-1], link, created.isoformat(),
                          item.findtext("description"), tags))
    except (ET.ParseError, ValueError, TypeError, OverflowError):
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
    end_restored(records, [b for b in (restoration(*p) for p in posts) if b])
    return {"records": records, "newest": iso(max(times))}


def clean_data(data):
    return {"records": clean_reports(data)}
