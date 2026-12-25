"""Large events that our search found or one of us added: data/big_entries.json, checked, and joined with the rule's.

The file and its rules are described in docs/BIG-EVENTS-ENTRIES.md. The search is a program that reads the open web,
so its file is treated like any feed: a bad entry is left out and counted, and the page is built without it.

    python3 -m world_events.big.listed FILE      says what is wrong with a file; exit code 0, 1 or 2
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.parse

from . import entries
from ..places import find_places
from ..refusing import refuses
from ..sources.common import parse_json
from ..sources.policy import midnight
from ..util import UTC, clean, iso, parse_time, safe_url

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
FILE = os.path.join(DATA, "big_entries.json")
OUTLETS = os.path.join(DATA, "big_outlets.json")
VERSION = 1
MAX_BYTES = 256 * 1024
MOST = {"entries": 100, "sources": 10, "quotes": 6, "names": 8}
LABELS = {"rule": "Found by our fixed rule", "search": "Found by our search, approved by us", "hand": "Added by hand"}
NOT_KNOWN = {"who": "It is not known who did it.", "when": "It is not known when it happened.",
             "taken": "It is not known what was taken.", "claim": "It is not known whether the attackers' claim is true.",
             "back": "It is not known when service returns."}
SIDES = ("victim", "attacker", "other")
FIELDS = {"id", "found", "area", "date", "place", "names", "sources", "quotes", "not_known"}
SOURCE = {"outlet", "headline", "link", "date"}
QUOTE = {"text", "who", "side", "link"}
TONGUE = {"language", "english"}  # may be missing: the original's language, and our own translation beside it
LANGUAGES = {
    "ar": "Arabic", "bg": "Bulgarian", "bn": "Bengali", "cs": "Czech", "da": "Danish", "de": "German", "el": "Greek",
    "es": "Spanish", "et": "Estonian", "fa": "Persian", "fi": "Finnish", "fr": "French", "he": "Hebrew", "hi": "Hindi",
    "hr": "Croatian", "hu": "Hungarian", "id": "Indonesian", "it": "Italian", "ja": "Japanese", "ko": "Korean",
    "lt": "Lithuanian", "lv": "Latvian", "nl": "Dutch", "no": "Norwegian", "pl": "Polish", "pt": "Portuguese",
    "ro": "Romanian", "ru": "Russian", "sk": "Slovak", "sl": "Slovenian", "sr": "Serbian", "sv": "Swedish", "th": "Thai",
    "tr": "Turkish", "uk": "Ukrainian", "ur": "Urdu", "vi": "Vietnamese", "zh": "Chinese"}
RIGHT_TO_LEFT = ("ar", "fa", "he", "ur")
BEFORE, AFTER = 3, 14     # days between the date in the list and the first headline of the rule's entry
TWICE = 7                 # two listed entries with a name in common and at most this many days apart are one event


class Bad(ValueError):
    """What is wrong, in words for the log. Never holds the bad value itself: logs are public."""


def _need(ok, what):
    if not ok:
        raise Bad(what)


def _fields(value, names, what, may=frozenset()):
    _need(isinstance(value, dict), "%s is not an object" % what)
    _need(names <= set(value) <= names | may, "%s has a missing or unknown field" % what)


def _text(value, most, what, least=1):
    _need(isinstance(value, str) and least <= len(value) <= most, "%s is missing or too long" % what)
    _need(clean(value, most) == value and not set(value) & set("<>"), "%s is not plain one-line text" % what)


def _tongue(value, original, most, what):
    """The language of an original and our English beside it. "en" says: we looked, it is English."""
    code = value.get("language", "en")
    _need(isinstance(code, str) and (code == "en" or code in LANGUAGES), "the language of %s is not on the list" % what)
    if "english" in value:
        ours = "the translation of %s" % what
        _need(code != "en", "%s has no other language beside it" % ours)
        _text(value["english"], most, ours)
        _need(len(value["english"]) <= 40 + 4 * len(original), "%s is far longer than the original" % ours)
        _need(value["english"].casefold() != original.casefold(), "%s is the original again" % ours)


def tongue(row):
    """{"language", "english"} of a headline or quote, as far as it has them. Nothing for an English one."""
    if row.get("language", "en") == "en":
        return {}
    return {k: row[k] for k in ("language", "english") if row.get(k)}


def _day(value, now, what):
    _need(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), "%s is not a date" % what)
    t = parse_time(value)
    _need(t is not None, "%s is not a date" % what)
    _need(value <= now.date().isoformat(), "%s is in the future" % what)


def _list(value, most, what, least=0):
    _need(isinstance(value, list) and least <= len(value) <= most, "%s is not a list of %d to %d" % (what, least, most))


def _link(value, what):
    _need(safe_url(value) is not None, "%s is not a plain https link" % what)


def check(entry, now):
    """Raises Bad at the first thing that breaks a rule of docs/BIG-EVENTS-ENTRIES.md."""
    _fields(entry, FIELDS, "the entry")
    _need(isinstance(entry["id"], str) and len(entry["id"]) <= 60
          and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", entry["id"]), "id is not small letters, digits and dashes")
    _need(entry["found"] in ("search", "hand"), "found is not search or hand")
    _need(entry["area"] in ("cyber", "military"), "area is not cyber or military")
    _day(entry["date"], now, "date")
    if entry["place"] is not None:
        _text(entry["place"], 80, "place")
    _list(entry["names"], MOST["names"], "names", 1)
    for name in entry["names"]:
        _text(name, 60, "a name", 3)
    _list(entry["sources"], MOST["sources"], "sources", 1)
    for n, s in enumerate(entry["sources"]):
        _fields(s, SOURCE, "a source", TONGUE)
        _text(s["outlet"], 80, "outlet")
        _text(s["headline"], 220, "headline")
        _tongue(s, s["headline"], 300, "a headline")
        _link(s["link"], "a source link")
        if n == 0 or s["date"] is not None:
            _day(s["date"], now, "a source date")
    links = [s["link"] for s in entry["sources"]]
    _need(len(set(links)) == len(links), "a source link is there twice")
    _list(entry["quotes"], MOST["quotes"], "quotes")
    for q in entry["quotes"]:
        _fields(q, QUOTE, "a quote", TONGUE)
        _text(q["text"], 400, "a quote")
        _tongue(q, q["text"], 600, "a quote")
        _text(q["who"], 80, "who")
        _need(q["side"] in SIDES, "side is not victim, attacker or other")
        _need(isinstance(q["link"], str) and q["link"] in links, "a quote's link is not among the sources")
    _list(entry["not_known"], len(NOT_KNOWN), "not_known")
    _need(all(isinstance(k, str) and k in NOT_KNOWN for k in entry["not_known"]), "not_known has a word that is not on the list")


def citer(path=OUTLETS):
    """Whom one entry may cite: everyone but the refusing. An outlet nobody has checked may show and comes off if it asks.

    Feeds are held to more: feeds.py reads only outlets whose terms allow it.
    """
    with open(path, encoding="utf-8") as f:
        closed = {h for o in json.load(f)["outlets"] if o["terms"] == "refused" for h in o["hosts"]}

    def may_cite(link):
        host = urllib.parse.urlsplit(link).hostname
        return not refuses(link) and not any(host == h or host.endswith("." + h) for h in closed)
    return may_cite


def _permitted(entry, may_cite):
    """The entry with only the sources that may be cited, or None. The first dated source leads."""
    sources = [s for s in entry["sources"] if may_cite(s["link"])]
    if not any(s["date"] for s in sources):
        return None
    sources.sort(key=lambda s: s["date"] is None)
    links = {s["link"] for s in sources}
    return dict(entry, sources=sources, quotes=[q for q in entry["quotes"] if q["link"] in links])


def load(path, now, log=print, may_cite=None):
    """(entries that may be shown, a count of what was left out). Never raises: the page is built without them."""
    out = {"error": None, "searched_at": None, "given": 0, "bad": 0, "not_allowed": 0, "sources_dropped": 0}
    try:
        may_cite = may_cite or citer()
        with open(path, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
        _need(len(raw) <= MAX_BYTES, "the file is too large")
        data = parse_json(raw)
        _fields(data, {"version", "searched_at", "entries"}, "the file")
        _need(type(data["version"]) is int and data["version"] == VERSION, "unknown version")
        if data["searched_at"] is not None:
            t = parse_time(data["searched_at"])
            _need(t is not None and t <= now + dt.timedelta(hours=1), "searched_at is not a time, or in the future")
            out["searched_at"] = iso(t)
        _list(data["entries"], MOST["entries"], "entries")
    except Exception as exc:
        out["error"] = str(exc) if isinstance(exc, Bad) else type(exc).__name__
        log("big: the list of entries could not be read: %s" % out["error"])
        return [], out
    good, seen = [], set()
    for n, entry in enumerate(data["entries"], 1):
        out["given"] += 1
        try:
            check(entry, now)
            _need(entry["id"] not in seen, "its id is used twice")
        except Exception as exc:
            out["bad"] += 1
            log("big: entry %d left out: %s" % (n, exc if isinstance(exc, Bad) else type(exc).__name__))
            continue
        seen.add(entry["id"])
        usable = _permitted(entry, may_cite)
        out["sources_dropped"] += len(entry["sources"]) - len(usable["sources"] if usable else [])
        if usable is None:
            out["not_allowed"] += 1
            log("big: entry %d left out: no dated source that may be cited" % n)
        else:
            good.append(usable)
    return good, out


def same_event(entry, event):
    """The name is in at least half of the rule's headlines, for an attack one of them speaks of it, the days fit."""
    if event["area"] != entry["area"]:
        return False
    first = dt.date.fromisoformat(event["started"][:10])
    if not -BEFORE <= (first - dt.date.fromisoformat(entry["date"])).days <= AFTER:
        return False
    name = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(re.escape(n) for n in entry["names"]), re.I)
    named = [r for r in event["reports"] if name.search(r["title"])]
    return len(named) * 2 >= len(event["reports"]) and any(
        entry["area"] != "cyber" or entries.HARM.search(r["title"]) for r in named)


def once(listed):
    """An event that is in the list twice, say from the search and by hand, only once. The one added by hand stays, else
    the first; it gains the other's sources."""
    out = []
    for entry in sorted(listed, key=lambda e: e["found"] != "hand"):
        names, day = {n.casefold() for n in entry["names"]}, dt.date.fromisoformat(entry["date"])
        same = next((e for e in out if e["area"] == entry["area"] and names & {n.casefold() for n in e["names"]}
                     and abs((dt.date.fromisoformat(e["date"]) - day).days) <= TWICE), None)
        if same is None:
            out.append(dict(entry))
        else:
            have = {s["link"] for s in same["sources"]}
            same["sources"] = (same["sources"] + [s for s in entry["sources"] if s["link"] not in have])[:MOST["sources"]]
    return out


def _reports(entry):
    out = []
    for s in entry["sources"]:
        t = midnight(s["date"] or entry["date"])
        out.append({"id": s["link"], "source": "listed", "origin": s["outlet"], "publisher": s["outlet"],
                    "link": s["link"], "start": t, "time": t, "end": None, "time_kind": "reported",
                    "time_precision": "date" if s["date"] else "unknown", "title": s["headline"], "values": {},
                    "places": [], "network": None, **tongue(s)})
    return out


def _add(event, entry):
    """What the list knows, added to an event: how it was found, its quotes with their links, what is not known."""
    event["found_by"].append(entry["found"])
    event["found_labels"].append(LABELS[entry["found"]])
    event["quotes"] = [dict(q) for q in entry["quotes"]]
    event["listed_id"] = entry["id"]
    have = {r["link"] for r in event["reports"]}
    event["reports"] = event["reports"] + [r for r in _reports(entry) if r["link"] not in have]
    if event["area"] == "cyber":
        stand = {k: list(v) for k, v in event["standing"].items()}
        for key, side in (("confirmed", "victim"), ("claimed", "attacker")):
            stand[key] += [q["link"] for q in entry["quotes"] if q["side"] == side and q["link"] not in stand[key]]
        event["standing"] = stand
        drop = (entries.NOT_CONFIRMED, entries.ONLY_CLAIMED, entries.CONFIRMED_BY_OTHER, entries.NOT_CONFIRMED_LISTED)
        if stand["confirmed"]:
            event["unknown"] = [u for u in event["unknown"] if u not in drop]
    if not event["places"] and entry["place"]:
        event["places"] = find_places(entry["place"])
        event["place_text"] = entry["place"]
        event["unknown"] = [u for u in event["unknown"] if u != entries.NO_PLACE]
    event["unknown"] = event["unknown"] + [NOT_KNOWN[k] for k in dict.fromkeys(entry["not_known"])]
    return event


def _event(entry):
    """An event of its own, for one the rule did not find."""
    first, time, area = entry["sources"][0], midnight(entry["date"]), entry["area"]
    outlets = list(dict.fromkeys(s["outlet"] for s in entry["sources"]))
    unknown = [entries.NO_CAUSE] + ([entries.NOT_CONFIRMED_LISTED] if area == "cyber" else [])
    if not entry["place"]:
        unknown.append(entries.NO_PLACE)
    return _add({
        "id": "big:listed:" + entry["id"], "kind": "big_event", "area": area, "area_label": entries.AREAS[area],
        "title": first["headline"], "link": first["link"], "publisher": first["outlet"], "time": time, "places": [],
        "named_places": [], "started": time, "start_kind": "reported", "ended": None, "open": False,
        "updated": max([time] + [midnight(s["date"]) for s in entry["sources"] if s["date"]]),
        "time_precision": "date", "first_listed": None, "rule_day": None, "found_by": [], "found_labels": [],
        "cause": None, "cause_label": "", "more_causes": [], "facts": [],
        "confidence": "multiple_sources" if len(outlets) > 1 else "single_source", "reports": [],
        "headlines": len(entry["sources"]), "outlets": len(outlets), "reported_by": outlets,
        "standing": {"claimed": [], "confirmed": [], "confirmed_by_other": [], "denied": []} if area == "cyber" else None,
        "unknown": unknown, "networks": [], "related_news": [], "possibly_same": [], "long_running": False,
        "score": {"total": 0}, **tongue(first)}, entry)


def join(events, listed, now, areas):
    """The rule's entries and the listed ones, an event that is in both only once. Newest first."""
    listed = once([e for e in listed if e["area"] in areas])
    out, joined = [], set()
    for event in events:
        day = dt.date.fromisoformat(event["started"][:10])
        near = sorted((e for e in listed if same_event(e, event)),
                      key=lambda e: abs((dt.date.fromisoformat(e["date"]) - day).days))
        for entry in near[:1]:
            joined.add(entry["id"])
            event = _add(dict(event, found_by=list(event["found_by"]), found_labels=list(event["found_labels"])), entry)
        out.append(event)
    oldest = midnight((now.date() - dt.timedelta(days=entries.LIST_DAYS)).isoformat())
    alone = [_event(e) for e in listed if e["id"] not in joined]
    out += [e for e in alone if e["updated"] >= oldest]
    return sorted(out, key=lambda e: (e["updated"], e["id"]), reverse=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 -m world_events.big.listed FILE")
    good, count = load(sys.argv[1], dt.datetime.now(UTC).replace(microsecond=0))
    print("%d of %d entries can be shown; %d broken, %d without a source that may be cited, %d sources dropped" % (
        len(good), count["given"], count["bad"], count["not_allowed"], count["sources_dropped"]))
    sys.exit(2 if count["error"] else 1 if len(good) < count["given"] else 0)
