"""One large event as the page's own kind of event. Fixed sentences only; every other word is an outlet's headline.

What the headlines cannot show is said to be unknown. The cause is always empty: a headline is not a named source
giving a reason. "Claimed", "confirmed" and "denied" are three separate lists, each with the headline it rests on.
"""
import datetime as dt
import hashlib
import re

from ..places import find_places, spellings
from ..sources.policy import midnight
from ..util import iso

LIST_DAYS = 7       # listed this long after its newest headline, as elsewhere on the page
MOST = 30           # headlines carried by one entry
AREAS = {"cyber": "Large cyber attack", "military": "Large military event"}

NO_CAUSE = "No explanation found yet."
NO_PLACE = "The headlines do not say where in words this page can place on the map."
NOT_CONFIRMED = "No headline here shows the one attacked confirming it."
ONLY_CLAIMED = "So far these headlines show a claim by the hackers, not a confirmation by the one attacked."
NOT_CONFIRMED_LISTED = "No quote here shows the one attacked confirming it."
CONFIRMED_BY_OTHER = "A headline speaks of a confirmation, but does not show that it came from the one attacked."
NOT_WHO = "The headlines do not settle who did it."
HEADLINES_ONLY = "Only the headlines were read, not the articles."

I = re.I
_CLAIM = re.compile(
    r"\b(hackers?|gang|group|crew|cartel|collective|cybercriminals|attackers|extortionists|ransomware|hacktivists?)\b"
    r"(?:\W+[\w’'.-]+){0,5}?\W+(claims?|claimed|claiming|boasts?|says? (?:it|they)|takes? (?:credit|responsibility))\b"
    r"|\bclaim(?:s|ed)? (?:responsibility|credit)\b|\bclaimed by\b|\b(?:alleged|claimed|purported)(?:ly)?\b"
    r"(?=.*\b(?:hack\w*|breach\w*|attack\w*|theft|stolen|stole|leak\w*)\b)", I)
_SAY = r"(?:confirms?|confirmed|discloses?|disclosed|admits?|admitted|acknowledges?|acknowledged)"
_CONFIRM = re.compile(r"^(?P<who>.{0,120}?)\b(?<!not )(?<!yet to )(?<!un)%s\b(?P<what>.*)$" % _SAY, I)
_UNSURE = re.compile(r"\b(?:not|never|cannot|can['’]?t|has ?n['’]?t|have ?n['’]?t|did ?n['’]?t|declines? to|refuses? to|"
                     r"yet to|unable to|won['’]?t|wont|if|whether)\b[^,;:]{0,20}$", I)
HARM = re.compile(r"\b(cyber\w*|hack\w*|breach\w*|ransomware|data (?:theft|leak)|stolen|stole|intrusion|incident|attack\w*|"
                  r"outage|unauthorized)\b", I)
# Someone who reports on another's trouble. They count as the one attacked only when the harm is said to be their own.
_OTHERS = re.compile(r"\b(police|fbi|cisa|nsa|ncsc|interpol|europol|researchers?|experts?|analysts?|officials?|sources?|"
                     r"reports?|minister|ministry|government|white house|president|prime minister|court|hackers?|gang|group|"
                     r"microsoft|google|mandiant|crowdstrike|states?|authorities|agency|lawmakers?|senators?)\b", I)
_OWN = re.compile(r"^\W*(?:(?:that|it|they|a|an|the|some|recent|major|massive|new|being|was|were|been|data|cyber\w*|"
                  r"security)\W+){0,5}?(?:its|their|our|own|it was|it had|being hacked|hacked|breached)\b", I)
_DENY = re.compile(r"\b(?:den(?:y|ies|ied)|disputes?|disputed|refutes?|refuted|rejects? claims?|no evidence of)\b", I)

# A country is where it happened only when a headline puts it there: "in Iran", "strikes on Iran".
_WHERE = re.compile(r"\b(?:in|at|near|across|inside|off|outside|over|throughout)\W+(?:the\W+)?(?:\w+\W+){0,2}?$"
                    r"|\b(?:strikes?|attacks?|raids?|assault|bombing|shelling|hits?|struck|cyberattacks?)\W+(?:on|against)?"
                    r"\W*(?:the\W+)?$", I)


def standing(heads):
    """Which headlines show a claim, a confirmation by the one attacked, one by somebody else, or a denial."""
    out = {"claimed": [], "confirmed": [], "confirmed_by_other": [], "denied": []}
    for r in heads:
        h = r["headline"]
        if _CLAIM.search(h):
            out["claimed"].append(r["link"])
        if _DENY.search(h) and HARM.search(h):
            out["denied"].append(r["link"])
        m = _CONFIRM.match(h)
        if m and HARM.search(m["what"]) and not _UNSURE.search(m["who"]):
            own = m["who"].strip(" ,:;-") and (not _OTHERS.search(m["who"]) or _OWN.search(m["what"]))
            out["confirmed" if own else "confirmed_by_other"].append(r["link"])
    return out


def _places(heads):
    """(where it happened, every place named)."""
    named, where = {}, {}
    for h in (r["headline"] for r in heads):
        for p in find_places(h):
            named.setdefault(p["name"], p)
            spots = [h.replace("’", "'").find(words) for words in spellings(h, p)]
            if any(spot > 0 and _WHERE.search(h[max(0, spot - 60):spot]) for spot in spots):
                where[p["name"]] = where.get(p["name"], 0) + 1
    most = max(where.values(), default=0)
    return [named[n] for n, c in where.items() if c * 2 > most], list(named.values())


def _title(heads, area, stand):
    """The headline that shares most words with the other outlets' headlines; for an attack a confirmation goes first."""
    real = heads
    if area == "cyber" and stand["confirmed"]:
        real = [r for r in real if r["link"] in stand["confirmed"]] or real
    words = {r["link"]: set(re.findall(r"\w{4,}", r["headline"].lower())) for r in heads}

    def shared(r):
        return sum(len(words[r["link"]] & words[q["link"]]) for q in heads if q["outlet"] != r["outlet"])
    return max(real, key=lambda r: (shared(r), r["time"], r["link"]))


def _name(area, link):
    return "big:%s:%s" % (area, hashlib.sha256(link.encode("utf-8")).hexdigest()[:12])


def _identity(store, area, rows):
    """The same name in every run, also after an older headline has turned up or the first one was dropped."""
    links = [r["u"] for r in rows]
    known = [(v["first"], k) for k, v in store.shown.items()
             if k.startswith("big:%s:" % area) and set(v["links"]) & set(links)]
    return min(known)[1] if known else _name(area, links[0])


def _one(e, store, used):
    """One entry of the rule as the page's event."""
    now, area = store.now, e["area"]
    rows = sorted(e["m"], key=lambda r: (r["d"], r["t"] or r["d"], r["u"]))
    heads = [{"headline": r["h"], "outlet": r["o"], "link": r["u"], "time": r["t"] or midnight(r["d"]),
              "time_precision": "minute" if r["t"] else "date"} for r in rows]
    eid = _identity(store, area, rows)
    if eid in used:
        eid = _name(area, rows[0]["u"])
    used.add(eid)
    saved = store.shown.setdefault(eid, {"first": iso(now), "last": iso(now), "links": []})
    saved.update(last=iso(now), links=[r["u"] for r in rows][:60])

    outlets = list(dict.fromkeys(r["outlet"] for r in heads))
    stand = standing(heads) if area == "cyber" else None
    places, named = _places(heads)
    title = _title(heads, area, stand)
    first = min(heads, key=lambda r: r["time"])
    unknown = [NO_CAUSE]
    if stand:
        if not stand["confirmed"]:
            unknown.append(CONFIRMED_BY_OTHER if stand["confirmed_by_other"] else
                           ONLY_CLAIMED if stand["claimed"] else NOT_CONFIRMED)
        unknown.append(NOT_WHO)
    if not places:
        unknown.append(NO_PLACE)
    unknown.append(HEADLINES_ONLY)
    shown = heads if len(heads) <= MOST else heads[:1] + heads[1 - MOST:]
    return {
        "id": eid, "kind": "big_event", "area": area, "area_label": AREAS[area],
        "title": title["headline"], "link": title["link"],
        "publisher": title["outlet"], "time": first["time"], "places": places, "named_places": named,
        "started": first["time"], "start_kind": "reported", "ended": None, "open": False,
        "updated": max(r["time"] for r in heads), "time_precision": first["time_precision"],
        "first_listed": saved["first"], "rule_day": e["day"],
        "found_by": ["rule"], "found_labels": ["Found by our fixed rule"], "quotes": [],
        "cause": None, "cause_label": "", "more_causes": [], "facts": [],
        "confidence": "multiple_sources" if len(outlets) > 1 else "single_source",
        "reports": [{"id": r["link"], "source": "headline", "origin": r["outlet"], "publisher": r["outlet"],
                     "link": r["link"], "start": r["time"], "time": r["time"], "end": None, "time_kind": "reported",
                     "time_precision": r["time_precision"], "title": r["headline"],
                     "values": {}, "places": [], "network": None} for r in shown],
        "headlines": len(heads), "outlets": len(outlets), "reported_by": outlets, "standing": stand,
        "unknown": unknown, "networks": [], "related_news": [], "possibly_same": [], "long_running": False,
        "score": {"total": 0},  # no points were agreed for this kind
    }


def build(found, store, log=print):
    """The page's events for the rule's entries that are still recent, newest first."""
    now, out, used = store.now, [], set()
    oldest = (now.date() - dt.timedelta(days=LIST_DAYS)).isoformat()
    for e in sorted(found, key=lambda e: (e["m"][0]["d"], e["m"][0]["u"])):
        if e["area"] not in AREAS or max(r["d"] for r in e["m"]) < oldest:
            continue
        try:
            out.append(_one(e, store, used))
        except Exception as exc:  # one entry must not cost the others
            log("big: one %s entry left out (%s)" % (e["area"], type(exc).__name__))
    out.sort(key=lambda e: (e["updated"], e["id"]), reverse=True)
    return out


