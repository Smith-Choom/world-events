"""NetBlocks posts on Mastodon. Their own words, a short quote and a link."""
import datetime as dt
import email.utils
import functools
import html.parser
import re
import xml.etree.ElementTree as ET

from . import SourceError, chart
from .common import clean_reports, load_json, report
from ..net import FetchError
from .. import places as _places
from ..places import _NAMES, COUNTRIES, fold
from ..util import clean, iso, make_cause, parse_time, safe_url

find_places = functools.partial(_places.find_places, netblocks=True)

NAME, LABEL, KIND, STALE_HOURS = "netblocks", "NetBlocks", "outage", 3
HOME = "https://netblocks.org/"
API = ("https://mastodon.social/api/v1/accounts/109301561821223073/statuses"
       "?limit=40&exclude_reblogs=true")
RSS = "https://mastodon.social/@netblocks.rss"
KEEP_DAYS = 8

# Three kinds of post about internet service, so that doubt is harmless:
#   outage    the main clause positively says service is down or falling now
#   restored  service is clearly back
#   update    everything else: its own words, no cause, never merged, never counted, ends nothing
_APPS = r"(?:Telegram|TikTok|Facebook|WhatsApp|Instagram|YouTube|Twitter|Snapchat)"
_SUBJECT = re.compile(r"\b(telegram|tiktok|facebook|whatsapp|instagram|youtube|twitter|snapchat|internet|connectivity|networks?|telecoms?|platforms?|social media|online|offline)\b", re.I)
_NOT_OUTAGE = re.compile(r"not related to (?:country-level )?internet", re.I)

_NET = (r"(?:internet|connectivity|networks?|telecom\w*|broadband|mobile data|mobile services?|phone lines?|"
        r"web platforms?|platforms?|social media|%s)" % _APPS)
_BAD = r"(?:disruption|outage|blackout|shutdown|loss|decline|reduction|collapse|drop|restriction)s?"
_WORD = r"(?:[#\w'’./-]+,?\s+)"
_STATE = (r"(?:down|offline|disrupted|cut|restricted|blocked|knocked|collapsed|collapsing|falling|fallen|declining|"
          r"severed|shut down|degraded|diminished|flatlining)")
# Where the statement of what happened ends and its circumstances begin.
_CIRCUMSTANCE = re.compile(r"\b(?:amid|amidst|after|following|due to|corresponding|corresponds|consistent with|"
                           r"attributed to|as(?! well))\b", re.I)
_DOUBT = re.compile(r"\b(?:no|not|never|without|if|would|could|may|might|will|plans?|planned|threat\w*|fears?|"
                    r"rumou?rs?|deni\w+|anniversary|last (?:week|month|year)|in (?:19|20)\d\d)\b", re.I)
_NOT_BACK = re.compile(r"\b(?:has|have) not (?:yet )?(?:returned|recovered|been restored)\b", re.I)
# A phrase naming the trouble ("a disruption to connectivity", "internet blackout").
_NAMED = re.compile(r"\b%s\s+(?:identified\s+)?(?:to|in|of|on|at|across)\s+%s{0,7}?%s\b|\b%s\s+%s\b"
                    % (_BAD, _WORD, _NET, _NET, _BAD), re.I)
_SEEN = re.compile(r"\b(?:shows?|showing|indicates?|indicating|confirms?|reveals?|registered|identified|observed|"
                   r"detected)\b", re.I)
_AUXILIARY = re.compile(r"\b(?:has|have|had|is|are|was|were|will|would|may|might|could|can)\b"
                        r"(?! (?:(?:now|currently|still) )?(?:been (?:registered|observed)|ongoing|in effect|under way|affecting))", re.I)
_PLACES_ONLY = re.compile(r"(?:\s*,|\s+(?:in|across|on|at|to|of|and|the|affecting|hits?)\b|\s+#?[A-Z][\w'’-]*)*\s*[.!]?\s*")
# Statements that need nothing else: they say what service is doing.
_SAYS_DOWN = [re.compile(x, re.I) for x in (
    r"\b%s\s+(?:is|are|remains?)\s+(?:(?:now|currently|still)\s+)?(?:in effect|in place|ongoing|under way)\b" % _BAD,
    r"\b(?:%s|access|service)\b[^.;]{0,80}?\b(?:is|are|has|have|remains?)\s+"
    r"(?:(?:now|again|largely|mostly|almost|entirely|been|gone|being)\s+)*%s\b" % (_NET, _STATE),
    r"^(?:[\w-]+\s+){0,2}?%s\s+(?:now\s+)?(?:disrupted|down|offline|cut|restricted|blocked)\b" % _NET,
    r"\b(?:is|are|remains?|has been|have been)\s+(?:(?:largely|mostly|almost entirely|now|still)\s+)?offline\b",
    r"\b(?:knocked(?: out)?|knocks out|cuts?|severs?|severed|disrupts?|disrupted|blocks?|blocked|restricts?|"
    r"restricted|shuts down|shut down)\s+(?:off\s+)?%s{0,2}?%s\b(?!\s+%s\b)" % (_WORD, _NET, _BAD),
    r"\b(?:experiencing|suffers?|suffering|facing)\s+%s{0,4}?%s\b" % (_WORD, _BAD),
    r"^(?:(?:major|new|fresh|further)\s+)?(?:outage|disruption)\s+(?:on|at)\s+[A-Z0-9]")]


_BEFORE_HEADLINE = re.compile(
    r"(?:(?:a|an|the|new|fresh|further|another|major|massive|mass|total|near-total|complete|partial|widespread|"
    r"nation-?wide|nation-scale|country-?wide|internet|mobile)\s+)*", re.I)


# An outage that goes on. It must be named as one of the internet, so that a power blackout does not pass.
_NET_TROUBLE = (r"(?:internet|telecom\w*|digital|mobile|network|connectivity|communications?)\s+"
                r"(?:blackout|shutdown|outage|disruption)s?")
_WHERE = r"(?:\s+(?:in|across)\s+#?[\w'’-]+,?)?"
_STILL = (r"(?:remains?|continues? to be)\s+(?:(?:firmly|still|largely|heavily|severely)\s+)?")
_GOES_ON = [re.compile(x, re.I) for x in (
    r"\b%s\b[^.;]{0,70}?\b%s(?:in place|in effect|in force)\b" % (_NET_TROUBLE, _STILL),
    r"\b%s%s\s+(?:has\s+(?:now\s+)?passed|is\s+(?:now\s+)?(?:past|entering)|(?:now\s+)?exceeds|"
    r"continues\s+(?:through|into))\b" % (_NET_TROUBLE, _WHERE),
    r"\b(?:is|are|remains?)\s+(?:(?:now|currently|once again|still)\s+)?(?:in the midst of|in hour \d+ of)\s+"
    r"(?:an?\s+)?(?:[\w-]+,?\s+){0,3}?%s\b" % _NET_TROUBLE,
    r"\b(?:is|are)\s+(?:now\s+)?entering\s+a\s+(?:[\w-]+\s+){0,2}?(?:blackout|shutdown)\b",
    r"\b(?:internet|connectivity)\b[^.;]{0,60}?\b(?:%s(?:diminished|degraded|low)\b|"
    r"continues?\s+to\s+flatline)" % _STILL,
    r"\bhas\s+fallen\s+(?:(?:almost|nearly|largely)\s+)?(?:entirely\s+)?offline\b",
    r"\b(?:remains?|been)\s+cut\s+off\s+from\s+the\s+(?:outside\s+)?world\b")]
_OVER = re.compile(r"\b(?:ended|is over|lifted)\b", re.I)


def says_down(text):
    """True only when the first sentence positively says service is down or falling now."""
    main = re.sub(r"^no signs? of recovery as\s+", "", _main_words(text), flags=re.I)
    # "As Iran wakes up to a new day, ..." says when, not what.
    main = re.sub(r"^(?:as|despite)\b[^,]*,\s*", "", main, flags=re.I)
    main = _CIRCUMSTANCE.split(main, 1)[0].split(";")[0].strip()
    if _NOT_BACK.search(main):
        return True
    if _DOUBT.search(main):
        return False
    if any(form.search(main) for form in _SAYS_DOWN):
        return True
    if not _OVER.search(main) and any(form.search(main) for form in _GOES_ON):
        return True
    if re.search(r"\bearlier today\b", text, re.I) and re.search(r"\b(?:was|were) %s\b" % _STATE, main, re.I):
        return True
    for named in _NAMED.finditer(main):
        rest = main[named.end():]
        if _AUXILIARY.search(rest):
            continue
        # Either something is said to have seen it, or the sentence is only the trouble and where.
        headline = _BEFORE_HEADLINE.fullmatch(main[:named.start()]) and _PLACES_ONLY.fullmatch(rest)
        if _SEEN.search(main) or headline:
            return True
    return False


# A cause names something outside the internet service. Anything else is only quoted with the sentence.
_EXTERNAL = re.compile(
    r"\b(?:power|electricity|grid|earthquake|quake|storms?|hurricane|typhoon|cyclone|flood\w*|fire|wildfire|"
    r"landslide|eruption|tornado|snow\w*|weather|rain\w*|attacks?|strikes?|airstrikes?|shelling|drones?|missiles?|"
    r"bomb\w*|explosion|blast|cable|fib(?:re|er)|damage|fault|failure|sabotage|vandalism|cyber-?attacks?|exams?|"
    r"examinations?|protests?|demonstrations?|unrest|riots?|elections?|vot(?:e|ing)|coup|war|conflict|violence|"
    r"clashes|military|security|crackdown|curfew|emergency|assassination|regulation|struck|winds?|downed)\b", re.I)
_ABOUT_SERVICE = re.compile(
    r"\b(?:restor\w+|return\w*|recover\w*|resum\w+|reconnect\w*|lift(?:s|ed|ing)?|ended|ends|ending|began|begins?|"
    r"started|starts?)\b|(?<!power )(?<!electricity )\b(?:shutdowns?|blackouts?|outages?|disruptions?|restrictions?)\b",
    re.I)
# Words that lead into what NetBlocks says was going on.
_CONNECTOR = re.compile(r"\b(amid|amidst|corresponding (?:to|with)|corresponds (?:to|with)|attributed to|because of|due to|during|"
                        r"consistent with|following|after|as (?:a|the|an))\b", re.I)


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
_NETWORK = re.compile(r"(?:connectivity on|networks? of|disruption (?:on|to) the network of|(?:outage|disruption) (?:on|at))\s+"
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


# After the first sentence, only a sentence that goes back to the incident can say why. The rest is comment.
_ABOUT_IT = re.compile(r"(?:reports indicate\b|the (?:new )?(?:incident|disruption|outage|loss|decline|measure|"
                       r"restriction)s? (?:comes?|is|are|correspond\w*|follows?|coincides?|has been)\b)", re.I)


# "with near-total recovery now evident": it is mostly over, so it is not shown as happening now.
_MOSTLY_BACK = re.compile(r"(?<!no )\brecovery(?: is)? now evident\b", re.I)


def _cause_at(sentence):
    """Where the words about why begin, or None. In doubt, None."""
    # "Despite ... during the election, ..." is about something already over.
    lead = re.match(r"(?:despite|although|though)\b[^,]*,", sentence, re.I)
    for match in _CONNECTOR.finditer(sentence, lead.end() if lead else 0):
        if re.search(r"\b(?:claim\w*|alleg\w*|deni\w+)\b", sentence[:match.start()].split(";")[-1], re.I):
            continue
        # "the second longest registered after the January protests" compares; it does not explain.
        if re.search(r"\b(?:longest|largest)\b", sentence[:match.start()], re.I):
            continue
        # "amid reports of a buildup, network data show ..." belongs to what came before it.
        if re.match(r"[^,;.]*,\s*(?:network )?(?:data|metrics) show", sentence[match.end():], re.I):
            continue
        said = re.split(r"[;!?]|[.,](?!\d)", sentence[match.end():])[0]
        # "corresponding to footage of the struck premises" is how it was checked, not why it happened.
        if match.group(0).lower().startswith("correspond") and re.search(r"\b(?:footage|images|video)\b", said):
            continue
        if _EXTERNAL.search(said) and not _ABOUT_SERVICE.search(said):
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
        found = _cause_at(sentence) if sentence is parts[0] or _ABOUT_IT.match(sentence) else None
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
    text, link, start = plain(markup[:5000] if isinstance(markup, str) else markup), safe_url(link), parse_time(created)
    if not text or not link or start is None or not str(post_id).isdigit():
        return None
    return text, link, start


def _network(text, places):
    found = _NETWORK.search(text)
    name = found.group(1) if found else None
    return None if name and (name in _CALENDAR or any(name in p["name"] for p in places)) else name


# A part of a country, which our list of places may not have.
_PART = re.compile(r"\b(?:parts? of|regions?|provinces?|governorates?|districts?|city|town|village|oblasts?|capital|"
                   r"island|area|north\w*|south\w*|east\w*|west\w*)\b", re.I)
_PROPER = re.compile(r"#?\b[A-ZÀ-Þ][\w'’-]*")
_CALENDAR = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "January", "February",
             "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"}
_ORDINARY = _CALENDAR | {"Russian", "Ukrainian", "US", "Russian-occupied", "Internet", "Oblast", "Oblasts", "Province", "Region", "Governorate", "State", "UTC"}


_OPENING = re.compile(
    r"^(?:(?:internet|connectivity|metrics|network|live|real-time|data|mobile|nation-?wide|nation-scale|total|major|"
    r"new|fresh|further|a|an|the|in|authorities|outage|disruption|blackout|no signs? of recovery as)\b[\s,:]*)+", re.I)


def _unplaced(first, places, network):
    """True when the outage statement names something we do not know: maybe a town or an operator."""
    main = _CIRCUMSTANCE.split(first, 1)[0]
    # Also a name right after "in", "on" and the like, wherever it stands.
    after = " ".join(re.findall(r"\b(?:in|at|across|around|near|on)\s+(?:the\s+)?(#?[A-ZÀ-Þ][\w'’-]*(?:\s+[A-ZÀ-Þ][\w'’-]*)*)",
                                first))
    known = [network] if network else []
    known += [p["region"] for p in places if p["region"]]
    unknown = []
    for text in (_OPENING.sub("", main), after):
        text = text.replace("#", "")
        for name in known + [n for n, _ in _NAMES]:
            text = re.sub(r"(?<![\w-])%s(?![\w-])" % re.escape(name), " ", text)
        unknown += [w for w in _PROPER.findall(text) if w not in _ORDINARY]
    rest = main
    for name, _ in _NAMES:
        rest = rest.replace(name, " ")
    return bool(unknown) or (bool(_PART.search(rest)) and not any(p["region"] for p in places))


def _listed(names):
    return names[0] if len(names) == 1 else "%s and %s" % (", ".join(names[:-1]), names[-1])


# A lead-in of circumstances before the statement: "As Iran threatens ..., network data show ...".
_LEAD = re.compile(r"(?:as|while|after|following|despite|although|though|amid|with)\b.*?,\s*"
                   r"(?=(?:\w+ )?(?:network|metrics|data|live|real-time|internet|connectivity)\b)", re.I)


def _outage_places(first, places):
    """The places, without a country the outage clause does not name. None when that leaves no telling which."""
    lead = _LEAD.match(first)
    # A lead-in about the internet itself is part of what happened.
    skip = lead and re.match(r"(?:as|while)\b", first, re.I) and not re.search(r"\b(?:internet|connectivity|blackout|shutdown|outage)\b", lead.group(0), re.I)
    # With one country and no such lead-in there is no second country to be mistaken about.
    if not skip and len({p["country"] for p in places}) < 2:
        return places
    clause = first[lead.end():] if skip else first
    clause = re.sub(r"\bsuch as\b", "including", clause)
    clause = re.sub(r"^(?:after|following|amid|as)\b[^,]*,\s*", "", clause, flags=re.I)
    clause = _CIRCUMSTANCE.split(clause, 1)[0].split(";")[0]
    named = {p["country"] for p in find_places(clause)}
    if named:
        return [p for p in places if p["country"] in named]
    # The sentence names a country, but only around the statement. A country named in no part of it
    # (read from a hashtag or a later sentence) is left as it was.
    around = {p["country"] for p in find_places(first)}
    return None if around & {p["country"] for p in places} else places


def mention(post_id, link, created, markup, tags=()):
    """Any post about internet service somewhere: what an earlier outage is told it was followed by."""
    read = _read(post_id, link, created, markup)
    if not read:
        return None
    text, link, start = read
    first = (sentences(_strip_lead(text)) or [""])[0]
    if _NOT_OUTAGE.search(text) or not _SUBJECT.search(text) or not make_cause(first, LABEL, link):
        return None
    found = find_places(first, tags)
    places = _outage_places(first, found) or found or find_places(text)
    if not places:
        return None
    return {"time": iso(start), "quote": make_cause(first, LABEL, link)["quote"], "link": link,
            "places": places, "network": _network(first, places)}


def normalize(post_id, link, created, markup, tags=()):
    """One post to a report: an outage or an update. None when it is about something else or about recovery."""
    read = _read(post_id, link, created, markup)
    if not read:
        return None
    text, link, start = read
    if _NOT_OUTAGE.search(text) or not _SUBJECT.search(text) or says_restored(text):
        return None
    first = (sentences(_strip_lead(text)) or [""])[0]
    said = make_cause(first, LABEL, link)
    if not said:
        return None
    rid = "netblocks:%s" % post_id
    if not says_down(text) or _MOSTLY_BACK.search(text):
        places = find_places(first, tags)
        where = " in %s" % _listed([p["name"] for p in places]) if places else ""
        return report(NAME, NAME, rid, link, iso(start), places,
                      clean("NetBlocks posted an update about internet service" + where, 220),
                      time_kind="reported", mergeable=False, kind="update", said=said)
    head, why, before = split_post(text)
    head = _whole(head)
    if not head:
        return None
    extent = None
    if re.search(r"nation-?wide|nation-scale|national (?:blackout|outage)|across the country", before, re.I):
        extent = "nationwide"
    elif re.search(r"multiple regions|much of", before, re.I):
        extent = "regions"
    # The first sentence names where. Later ones are read only when it names no place.
    cut = lambda said: re.split(r";|\battribut\w+|\bas (?=#?[A-Z])", said)[0]
    places = find_places(cut((sentences(before) or [""])[0]), tags) or find_places(cut(before), tags)
    named = _outage_places((sentences(before) or [""])[0], places)
    if named is None:
        # Which country is out cannot be told, so it is not shown as an outage of any.
        return report(NAME, NAME, rid, link, iso(start), [], "NetBlocks posted an update about internet service",
                      time_kind="reported", mergeable=False, kind="update", said=said)
    places = named
    network = _network(before, places)
    unplaced = _unplaced(first, places, network)
    return report(NAME, NAME, rid, link, iso(start), places, clean(head, 220), network=network,
                  cause=make_cause(why, LABEL, link) if why else None, said=said,
                  time_kind="reported", mergeable=not (_PLATFORM.search(head) or re.search(r"\b%s\b" % _APPS, head)), extent=extent,
                  # In doubt it stays its own entry: a name we cannot place, or more than one country.
                  doubt=unplaced or len({p["country"] for p in places}) > 1,
                  narrower=unplaced and not any(p["region"] for p in places),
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
    network = _network(first, places)
    if _unplaced(first, places, network) and not any(p["region"] for p in places):
        return None
    return {"time": start, "link": link, "places": places, "network": network,
            "platform": bool(_PLATFORM.search(first))}


def end_restored(records, restorations):
    """Ends the NetBlocks outage a later post clearly names: same place, same network."""
    def where(places):
        return {(p["country"], p["region"]) for p in places}

    for back in sorted(restorations, key=lambda x: x["time"]):
        if back["platform"] or not back["places"]:
            continue
        fits = [r for r in records
                if r["kind"] == "outage" and not r["end"] and r["mergeable"] and r["places"] and where(r["places"]) <= where(back["places"])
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
            media = [a.get("description") for a in r.get("media_attachments") or [] if isinstance(a, dict)]
            posts.append((r.get("id"), r.get("url"), r.get("created_at"), r.get("content"), tags,
                          " ".join(d for d in media if isinstance(d, str))))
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
                          item.findtext("description"), tags,
                          " ".join(d.text or "" for d in item.iter("{http://search.yahoo.com/mrss/}description"))))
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
    posts = [p for p in posts if (parse_time(p[2]) or ctx.now) <= ctx.now + dt.timedelta(hours=1)]
    times = [t for t in (parse_time(p[2]) for p in posts) if t]
    if not times:
        raise SourceError("posts have no readable times")
    records = []
    for *post, described in posts:
        r = normalize(*post)
        if r and (ctx.now - parse_time(r["start"])).days < KEEP_DAYS:
            if r["kind"] == "outage":
                r["chart"] = chart.read(described, parse_time(r["start"]))
            records.append(r)
    # Older ones stay when newer posts push them out of the answer.
    def pushed_out(time):
        return parse_time(time) < min(times) and (ctx.now - parse_time(time)).days < KEEP_DAYS

    records += [r for r in clean_reports(previous) if pushed_out(r["start"])]
    end_restored(records, [b for b in (restoration(*p[:5]) for p in posts) if b])
    mentions = [m for m in (mention(*p[:5]) for p in posts) if m and (ctx.now - parse_time(m["time"])).days < KEEP_DAYS]
    mentions += [m for m in clean_mentions(previous) if pushed_out(m["time"])]
    return {"records": records, "posts": mentions, "newest": iso(max(times))}


def clean_data(data):
    return {"records": clean_reports(data), "posts": clean_mentions(data)}


def clean_mentions(data):
    """The saved posts that are still well formed."""
    found = data.get("posts") if isinstance(data, dict) else None
    out = []
    for m in found if isinstance(found, list) else []:
        try:
            said = make_cause(m["quote"], LABEL, m["link"])
            places = [{"country": p["country"], "region": clean(p["region"], 80) if p["region"] else None,
                       "name": clean(p["name"], 120)} for p in m["places"] if p["country"] in COUNTRIES]
            if said and places and parse_time(m["time"]) and safe_url(m["link"]):
                out.append({"time": iso(parse_time(m["time"])), "quote": said["quote"], "link": said["link"],
                            "places": places, "network": clean(m["network"], 60) if m["network"] else None})
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out
