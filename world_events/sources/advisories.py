"""State Department travel advisories. An alert only when a level changes.

One download cannot show a change: the record does not say what the level was.
So the levels are remembered, and the first reading only stores them.
"""
import datetime as dt
import html
import re

from . import SourceError, policy
from .common import load_json
from .netblocks import sentences
from ..places import COUNTRIES, fold
from ..util import clean, iso, parse_time, safe_url, when

NAME, LABEL, KIND, STALE_HOURS = "advisories", "State Department", "policy", 24
DATE_ONLY = True
HOME = "https://travel.state.gov/content/travel/en/traveladvisories/traveladvisories.html"
URL = "https://cadataapi.state.gov/api/TravelAdvisories"
FORGET_DAYS = 30
POINTS = {4: 30, 3: 25, 2: 10, 1: 5}
WORDS = {1: "Exercise Normal Precautions", 2: "Exercise Increased Caution", 3: "Reconsider Travel",
         4: "Do Not Travel"}
_TITLE = re.compile(r"^(.+?)(?: Travel Advisory)?\s*-\s*Level ([1-4]):")
# Names State uses that the country list spells differently.
_ALIASES = {"gaza": "PS", "the west bank": "PS", "the bahamas": "BS", "burma": "MM", "cote d'ivoire": "CI",
            "the kyrgyz republic": "KG", "the gambia": "GM", "cabo verde": "CV", "republic of congo": "CG",
            "naoero": "NR", "bonaire": "BQ", "saba and sint eustatius": "BQ", "french saint martin": "MF"}


def enabled(env):
    return True


def _code(name):
    key = fold(name.replace("’", "'"))
    for code, country in COUNTRIES.items():
        if any(key == fold(n.replace("’", "'")) for n in [country["name"]] + country.get("aka", [])):
            return code
    return _ALIASES.get(key)


def reason(summary):
    """The advisory's own opening sentence when it says "due to", else None."""
    if not isinstance(summary, str):
        return None
    opening = re.split(r"</p\s*>", summary[:4000], 1)[0]
    opening = re.sub(r"<(?:p|br)\b[^>]*>", " ", opening)
    text = clean(html.unescape(re.sub(r"<[^>]*>", "", opening)), 2000)
    first = (sentences(text) or [""])[0]
    first = re.sub(r" +([.,])", r"\1", first)
    if re.match(r"(do not travel|reconsider travel|exercise|there is)\b", first, re.I) and \
            re.search(r"\bdue to\b", first, re.I):
        return first
    return None


def _row(r):
    found = _TITLE.match(clean(r["Title"], 200))
    updated = parse_time(r["Updated"])
    link = safe_url(r["Link"])
    if not (found and updated and link):
        return None
    return {"name": clean(found.group(1), 80), "level": int(found.group(2)), "day": updated.strftime("%Y-%m-%d"),
            "link": link, "reason": reason(r.get("Summary"))}


def collect(ctx, previous):
    found = policy.rows(load_json(ctx.fetch(URL)[1]), "list of advisories")
    parsed = policy.most(policy.cleaned({"records": found}, _row), len(found))
    now = {}
    for r in parsed:
        now.setdefault(r["name"], []).append(r)
    levels = dict(previous.get("levels", {}))
    if levels and len(set(levels) & set(now)) * 2 < len(levels):
        raise SourceError("most countries are missing from the list")

    since = previous.get("since") if levels else iso(ctx.now)
    checked = previous.get("checked")
    changes = [c for c in previous.get("records", []) if policy.recent(c["noticed"][:10], ctx.now)]
    for name, same in now.items():
        if len({r["level"] for r in same}) > 1:
            continue  # two levels for one name: nothing can be said
        r, old = same[0], levels.get(name)
        if old and old["level"] != r["level"] and checked:
            day, after = r["day"], old["seen"]  # a country can be off the list for a while
            # A level that moved without a new date is dated when it was noticed.
            if day < (parse_time(after) - dt.timedelta(days=2)).strftime("%Y-%m-%d"):
                day = ctx.now.strftime("%Y-%m-%d")
            changes.append(dict(r, day=day, old=old["level"], noticed=iso(ctx.now), after=after))
        levels[name] = {"level": r["level"], "seen": iso(ctx.now)}
    # A country that leaves the list says nothing. Its level is remembered for a month.
    cutoff = iso(ctx.now - dt.timedelta(days=FORGET_DAYS))
    levels = {n: v for n, v in levels.items() if v["seen"] >= cutoff}
    return {"records": changes, "levels": levels, "since": since, "checked": iso(ctx.now),
            "newest": policy.midnight(max(r["day"] for r in parsed))}


def clean_data(data):
    out = {"records": [], "levels": {}, "since": None, "checked": None}

    def change(c):
        link = safe_url(c["link"])
        noticed, after = parse_time(c["noticed"]), parse_time(c["after"])
        if not (link and noticed and after and policy.date(c["day"])) or \
                c["level"] not in POINTS or c["old"] not in POINTS:
            return None
        return {"name": clean(c["name"], 80), "level": c["level"], "old": c["old"], "day": c["day"], "link": link,
                "noticed": iso(noticed), "after": iso(after),
                "reason": clean(c["reason"], 400) if c["reason"] else None}
    try:
        for name, v in data["levels"].items():
            if v["level"] in POINTS and parse_time(v["seen"]):
                out["levels"][clean(name, 80)] = {"level": v["level"], "seen": iso(parse_time(v["seen"]))}
        out["since"] = iso(parse_time(data["since"]))
        out["checked"] = iso(parse_time(data["checked"]))
        out["records"] = policy.cleaned(data, change)
    except (KeyError, TypeError, ValueError, AttributeError):
        # Damaged memory: a fresh first reading, never a change worked out from part of it.
        out.update(records=[], levels={}, since=None, checked=None)
    return out


def note(data, now):
    if not data.get("levels"):
        return ""
    if data["since"] == data["checked"]:
        return ("First reading: %d levels stored %s. A change can only be shown after a later check finds a "
                "different level." % (len(data["levels"]), when(data["since"])))
    return ("Comparing %d levels with those first read %s. An alert appears only when a level changes." %
            (len(data["levels"]), when(data["since"])))


def events(data, now):
    out, seen = [], {}
    for c in data["records"]:
        code = _code(c["name"])
        places = [{"country": code, "region": None, "name": c["name"]}] if code else []
        title = "%s travel advisory %s to Level %d: %s" % (
            c["name"], "raised" if c["level"] > c["old"] else "lowered", c["level"], WORDS[c["level"]])
        facts = ["It was Level %d: %s." % (c["old"], WORDS[c["old"]]),
                 "The level changed between our checks of %s and %s." % (when(c["after"]), when(c["noticed"]))]
        rid = "advisory:%s:%s:%d" % (re.sub(r"\W+", "-", fold(c["name"])), c["day"], c["level"])
        seen[rid] = seen.get(rid, 0) + 1
        if seen[rid] > 1:  # the same step a second time on one day
            rid += ":%d" % seen[rid]
        out.append(policy.event(
            "advisory", rid, NAME, title, c["day"], c["noticed"][:10], POINTS[c["level"]], c["link"],
            "State Department advisory", causes=[policy.cause(c["reason"], "State Department", c["link"])]
            if c["reason"] else [], facts=facts, places=places,
            detail={"country": c["name"], "level": c["level"], "level_words": WORDS[c["level"]], "previous_level": c["old"],
                    "advisory_date": c["day"], "previous_check": c["after"], "noticed": c["noticed"]}))
    return out
