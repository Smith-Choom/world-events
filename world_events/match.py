"""Which reports are the same event, what is only possibly related, and the score."""
import datetime as dt
import re
import statistics

from .places import US_STATES, fold
from .util import iso, parse_time

SAME_EVENT_HOURS = 12
POST_REACH = dt.timedelta(hours=24)
LIST_DAYS = 7
SIGNAL_CAP = 45
MIN_SCORE = 20
NEWS_BEFORE = dt.timedelta(hours=6)
NEWS_AFTER = dt.timedelta(hours=24)
NEWS_MAX = 3
# Who reported it, by each report's source.
LABELS = {"netblocks": "NetBlocks", "ioda": "IODA", "cloudflare": "Cloudflare Radar", "cisa": "CISA",
          "advisories": "State Department", "fedreg": "Federal Register", "congress": "Congress.gov"}
# Military headlines that are base community life. Title only; when in doubt an item stays.
_COMMUNITY = re.compile(r"\b(toys for tots|school district|week in photos|holiday message)\b", re.I)
# What the page calls an event's "cause" text, by kind. A presidential document has none.
CAUSE_LABELS = {"outage": "Likely cause", "update": "What the post says", "exploited_flaw": "What the flaws are",
                "advisory": "Reason given", "congress": "Subject", "presidential": ""}


def _interval(r, now):
    start = parse_time(r["start"])
    if r["end"]:
        return start, parse_time(r["end"])
    return start, now if r["open"] else start


def _close(a, b, now):
    """Start times within 12 hours, or one starts inside the other."""
    (s1, e1), (s2, e2) = _interval(a, now), _interval(b, now)
    return abs(s1 - s2) <= dt.timedelta(hours=SAME_EVENT_HOURS) or s1 <= s2 <= e1 or s2 <= s1 <= e2


def _countries(r):
    return {p["country"] for p in r["places"]}


def _regions(r, country):
    return {fold(p["region"]) for p in r["places"] if p["country"] == country and p["region"]}


def _earlier_today(a, b):
    """A post about "earlier today" reaches back to a drop in the same named region."""
    for post, drop in ((a, b), (b, a)):
        if post["lookback"] and drop["source"] == "ioda":
            gap = parse_time(post["start"]) - parse_time(drop["start"])
            if dt.timedelta(0) <= gap <= dt.timedelta(hours=post["lookback"]):
                return any(_regions(post, cc) & _regions(drop, cc) for cc in _countries(post))
    return False


def _late_drop(a, b):
    """A drop that began more than 24 hours before a post is not what the post is about."""
    for post, drop in ((a, b), (b, a)):
        if post["time_kind"] == "reported" and drop["source"] == "ioda":
            return parse_time(post["start"]) - parse_time(drop["start"]) > POST_REACH
    return False


def near(a, b, now):
    """Might be the same event: country and time fit and nothing contradicts it."""
    shared = _countries(a) & _countries(b)
    if not shared or not (a["mergeable"] and b["mergeable"]) or _late_drop(a, b):
        return False
    if not (_close(a, b, now) or _earlier_today(a, b)):
        return False
    if a["network"] and b["network"] and fold(a["network"]) != fold(b["network"]):
        return False
    return any(not _regions(a, cc) or not _regions(b, cc) or _regions(a, cc) & _regions(b, cc) for cc in shared)


def same_event(a, b, now):
    """Sure enough to show as one entry. In doubt they stay two, marked as possibly the same."""
    if not near(a, b, now) or fold(a["network"] or "") != fold(b["network"] or ""):
        return False
    # A post that may be about only a part of the country, or about two countries, stays by itself.
    if a["doubt"] or b["doubt"]:
        return False
    # Two posts that give different reasons keep their own.
    if a["source"] == b["source"] and a["cause"] and b["cause"] and a["cause"]["quote"] != b["cause"]["quote"]:
        return False
    # The same region, or neither names one.
    both = _countries(a) & _countries(b)
    return any(_regions(a, cc) & _regions(b, cc) or not (_regions(a, cc) or _regions(b, cc)) for cc in both)


def group_reports(reports, now):
    """Lists of reports, one list per event."""
    told = sorted((r for r in reports if r["source"] != "ioda"), key=lambda r: r["start"])
    signals = sorted((r for r in reports if r["source"] == "ioda"), key=lambda r: r["start"])
    groups = []
    for r in told:
        home = next((g for g in groups if all(same_event(r, m, now) for m in g)), None)
        if home is None:
            groups.append([r])
        else:
            home.append(r)

    measured = [[] for _ in groups]
    alone = []
    for s in signals:
        fits = [i for i, g in enumerate(groups) if all(same_event(s, m, now) for m in g)]
        if fits:
            begun = parse_time(s["start"])
            best = min(fits, key=lambda i: min(abs(begun - parse_time(m["start"])) for m in groups[i]))
            measured[best].append(s)
        else:
            alone.append(s)
    out = [g + m for g, m in zip(groups, measured)]

    # Signals nobody has spoken about: one country, overlapping in time. Old
    # still-open drops are kept apart so they do not make a new one look old.
    old = now - dt.timedelta(days=LIST_DAYS)
    clusters = {}
    for s in alone:
        key = (s["places"][0]["country"], parse_time(s["start"]) < old)
        start, end = _interval(s, now)
        groups_here = clusters.setdefault(key, [])
        if groups_here and start <= groups_here[-1][0]:
            groups_here[-1][0] = max(groups_here[-1][0], end)
            groups_here[-1][1].append(s)
        else:
            groups_here.append([end, [s]])
    for groups_here in clusters.values():
        out += [members for _, members in groups_here]
    return out


def _signal_title(members):
    places = []
    for r in members:
        name = r["places"][0]["region"]
        if name and name not in places:
            places.append(name)
    country = members[0]["places"][0]
    country_name = country["name"].split(", ")[-1]
    deepest = min(members, key=lambda r: r["values"].get("ratio", 1))
    what = deepest["title"].split(": ", 1)[-1]
    if any(r["places"][0]["region"] is None for r in members):
        head = country_name
    elif len(places) <= 3:
        head = "%s, %s" % (", ".join(places), country_name)
    else:
        head = "%d regions of %s" % (len(places), country_name)
    return "%s: %s%s" % (head, what, " at the lowest" if len(members) > 1 else "")


def score(members, started, is_open, now, confidence):
    # An update is not a reported outage.
    update = any(r["kind"] == "update" for r in members)
    parts = {"base": 20 if confidence == "signal_only" or update else 40}
    regions = {(p["country"], p["region"]) for r in members for p in r["places"] if p["region"]}
    if any(r["extent"] == "nationwide" for r in members):
        parts["extent"] = 20
    elif len(regions) > 1 or any(r["extent"] == "regions" for r in members):
        parts["extent"] = 10
    ratios = [r["values"]["ratio"] for r in members if "ratio" in r["values"]]
    if ratios:
        middle = statistics.median(ratios)
        if middle <= 0.25:
            parts["depth"] = 15
        elif middle <= 0.5:
            parts["depth"] = 10
    if confidence == "multiple_sources":
        parts["agreement"] = 15
    if _fresh(started, is_open, now):
        parts["fresh"] = _fresh(started, is_open, now)
    total = sum(parts.values())
    if confidence == "signal_only" and total > SIGNAL_CAP:
        parts["cap"] = SIGNAL_CAP - total
        total = SIGNAL_CAP
    parts["total"] = total
    return parts


def _fresh(started, is_open, now):
    age = now - started
    if age <= dt.timedelta(hours=24):
        return 20
    if age <= dt.timedelta(hours=72) or is_open:
        return 10
    return 0


def document_events(events, now):
    """Label and score dated documents; drop the old and the low."""
    out = []
    for event in events:
        parts = {"base": event.pop("base")}
        parts.update(event.pop("extras"))
        fresh = _fresh(parse_time(event["started"]), False, now)
        if fresh:
            parts["fresh"] = fresh
        parts["total"] = sum(parts.values())
        listed = parse_time(event.pop("listed_from"))
        days = event.pop("list_days", LIST_DAYS)
        # Every change of advisory level is listed, also to Level 1 or 2; their points put them at the bottom.
        # No other kind gets around the limit.
        low = parts["total"] < MIN_SCORE and event["kind"] != "advisory"
        if low or now - listed > dt.timedelta(days=days):
            continue
        event.update(reported_by=_reported_by(event.get("reports", [])), score=parts, cause_label=CAUSE_LABELS[event["kind"]], long_running=False)
        out.append(event)
    return out


def best_first(events):
    events = sorted(events, key=lambda e: e["id"])
    events.sort(key=lambda e: (e["score"]["total"], e["started"]), reverse=True)
    return events


def signal_rows(signals):
    """Unexplained signals by country, for display only. First in each row is the strongest, then newest."""
    rows = {}
    for event in signals:  # already best first
        rows.setdefault(event["places"][0]["country"], []).append(event)
    return list(rows.values())


def military(items, now):
    """Newest first, one entry per story across the feeds."""
    cutoff = iso(now - dt.timedelta(days=LIST_DAYS))
    out, links, headlines = [], set(), set()
    for item in sorted(items, key=lambda i: (i["time"], i["link"]), reverse=True):
        key = re.sub(r"\W+", "", item["headline"].casefold())
        if item["time"] >= cutoff and item["link"] not in links and key not in headlines:
            links.add(item["link"])
            headlines.add(key)
            out.append(dict(item, community=bool(_COMMUNITY.search(item["headline"]))))
    return out


def _reported_by(reports):
    return list(dict.fromkeys(LABELS.get(r["source"], r["source"]) for r in reports))


def build_event(members, now):
    origins = {r["origin"] for r in members}
    confidence = ("signal_only" if origins == {"ioda"} else
                  "multiple_sources" if len(origins) > 1 else "single_source")
    order = {"cloudflare": 0, "netblocks": 1, "ioda": 2}
    members = sorted(members, key=lambda r: (order.get(r["source"], 3), r["start"]))
    first = min(members, key=lambda r: r["start"])
    started = parse_time(first["start"])
    is_open = any(r["open"] for r in members)
    ends = [r["end"] for r in members if r["end"]]
    # Cloudflare's title and cause come first, then NetBlocks'.
    spoken = next((r for r in members if r["source"] == "netblocks"), members[0])
    cause = next((r["cause"] for r in members if r["cause"]), None)
    kind = spoken["kind"]
    places = []
    for r in members:
        for p in r["places"]:
            if p not in places:
                places.append(p)
    return {
        "id": first["id"],
        "kind": kind,
        "cause_label": CAUSE_LABELS[kind],
        "said": spoken["said"],
        "narrower": any(r["narrower"] for r in members),
        "title": _signal_title(members) if confidence == "signal_only" else spoken["title"],
        "places": places,
        "started": first["start"],
        "start_kind": first["time_kind"],
        "ended": max(ends) if ends and not is_open else None,
        "open": is_open,
        "updated": max(r["end"] or r["start"] for r in members),
        "time_precision": "minute",
        "cause": cause,
        "confidence": confidence,
        "reports": [{k: r[k] for k in ("id", "source", "origin", "link", "start", "end", "time_kind", "title", "values",
                                       "places", "network")}
                    for r in members],
        "reported_by": _reported_by(members),
        "networks": list(dict.fromkeys(r["network"] for r in members if r["network"])),
        "related_news": [],
        "possibly_same": [],
        "restored": next((r["restored"] for r in members if r.get("restored")), None),
        "score": score(members, started, is_open, now, confidence),
    }


LATER_SHOWN = 3


def _same_place(event, post):
    """Same country; and where both name a region or either names a network, the same one."""
    networks = {fold(n) for n in event["networks"]}
    if post["network"]:
        if fold(post["network"]) not in networks:
            return False
    elif networks and not any(n in fold(post["quote"]) for n in networks):
        return False
    return any(not _regions(event, cc) or not _regions(post, cc) or _regions(event, cc) & _regions(post, cc)
               for cc in _countries(event) & _countries(post))


def attach_later(events, posts):
    """Gives each reported outage what NetBlocks posted about the same place afterwards, newest first.

    It ends nothing and gives no cause. Returns the links of the posts attached to some outage.
    """
    used = set()
    for event in events:
        if event["kind"] != "outage" or event["confidence"] == "signal_only":
            continue
        own = {r["link"] for r in event["reports"]}
        told = [parse_time(r["start"]) for r in event["reports"] if r["source"] == "netblocks"]
        since = max(told) if told else parse_time(event["started"])
        fits = sorted((p for p in posts if p["link"] not in own and parse_time(p["time"]) > since
                       and _same_place(event, p)), key=lambda p: p["time"], reverse=True)
        used.update(p["link"] for p in fits)
        event["later_posts"] = [{"time": p["time"], "quote": p["quote"], "link": p["link"], "said_by": "NetBlocks",
                                 "publisher": "NetBlocks"} for p in fits[:LATER_SHOWN]]
    return used


def _headline_key(headline):
    return re.sub(r"\W+", "", headline.casefold())[:45]


def _names_region(article, event):
    """True when the article names one of the alert's regions, or the alert has none."""
    if any(p["region"] is None for p in event["places"] if p["country"] == article["country"]):
        return True
    for p in event["places"]:
        if p["country"] != article["country"]:
            continue
        region = fold(p["region"])
        state = next((code for name, code in US_STATES.items() if fold(name) == region), None)
        if article["country"] == "US" and state:
            if "US" + state in article["places"]:
                return True
        elif any(fold(n) == region for n in article["places"]) or \
                re.search(r"\b%s\b" % re.escape(region), fold(article["headline"])):
            return True
    return False


def related(event, articles, earlier=()):
    """At most three: place, time and topic must all fit. Never changes cause or score."""
    start = parse_time(event["started"])
    countries = {p["country"] for p in event["places"]}
    fits = [a for a in articles
            if a["country"] in countries
            and start - NEWS_BEFORE <= parse_time(a["seen"]) <= start + NEWS_AFTER
            and _names_region(a, event)]
    fits.sort(key=lambda a: abs(parse_time(a["seen"]) - start))
    chosen, keys = [], set()
    for a in list(earlier) + fits:
        key = _headline_key(a["headline"])
        if key not in keys and len(chosen) < NEWS_MAX:
            keys.add(key)
            chosen.append({k: a[k] for k in ("headline", "outlet", "link", "seen")})
    return chosen


def _mark_possibly_same(events, behind, now):
    """Entries kept apart out of doubt point at each other. Two bare signals are not compared."""
    told = [e for e in events if e["confidence"] != "signal_only"]
    for number, one in enumerate(told):
        for other in events:
            if other is one or other["id"] in one["possibly_same"]:
                continue
            if any(near(a, b, now) for a in behind[one["id"]] for b in behind[other["id"]]):
                one["possibly_same"].append(other["id"])
                other["possibly_same"].append(one["id"])


def build(reports, articles, earlier_news, now):
    """(explained, signals, long_running) lists of events, best first.

    earlier_news maps report id to articles matched on an earlier run.
    """
    events, behind = [], {}
    for members in group_reports(reports, now):
        e = build_event(members, now)
        old = now - parse_time(e["started"]) > dt.timedelta(days=LIST_DAYS)
        if (old and not e["open"]) or e["score"]["total"] < MIN_SCORE:
            continue
        if e["places"] and e["kind"] == "outage":
            seen = [a for r in e["reports"] for a in earlier_news.get(r["id"], [])]
            e["related_news"] = related(e, articles, seen)
        e["long_running"] = old
        events.append(e)
        behind[e["id"]] = members
    events = best_first(events)
    _mark_possibly_same(events, behind, now)
    explained = [e for e in events if not e["long_running"] and e["confidence"] != "signal_only"]
    signals = [e for e in events if not e["long_running"] and e["confidence"] == "signal_only"]
    return explained, signals, [e for e in events if e["long_running"]]


def check_causes(events):
    """A cause without words, name and link must never reach the page."""
    for e in events:
        for c in [e["cause"]] + e.get("more_causes", []):
            if c is None or (c.get("quote") and c.get("said_by") and c.get("link", "").startswith("https://")):
                continue
            raise ValueError("cause without quote, name and link in %s" % e["id"])


def stamp(now):
    return iso(now)
