"""IODA alerts. A machine saw a drop; it never says why.

IODA's alerts are changes of state, so an outage is followed from the drop to the
return to normal, and remembered between runs.
"""
import collections
import re

from . import SourceError
from .common import clean_reports, load_json, report
from ..net import FetchError
from ..places import COUNTRIES, REGIONS, country_name
from ..util import clean, from_unix, iso, moment, number, parse_time

NAME, LABEL, KIND, STALE_HOURS = "ioda", "IODA", "outage", 3
HOME = "https://ioda.inetintel.cc.gatech.edu/"
API = "https://api.ioda.inetintel.cc.gatech.edu/v2/outages/alerts?from=%d&until=%d&entityType=%s&limit=5000"
WINDOW_HOURS = 48
BELOW = 0.8          # show only drops under this share of normal
MIN_SECONDS = 3600   # ... lasting this long
MIN_NORMAL = 40      # ... with at least this normal value
IGNORE_FEEDS = ("merit-nt",)
BURST_COUNTRIES = 5  # this many countries changing in one minute is a fault in IODA
KEEP_DAYS = 8
# Alerts only come when something changes. In two days of saved data the longest quiet was under 3 hours.
OLD_HOURS = 6

FEEDS = {"bgp": "of the usual networks could be reached", "ping-slash24": "of the usual networks answered"}


def enabled(env):
    return True


def _alerts(body):
    data = load_json(body)
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise SourceError("unexpected shape")
    out = []
    for a in rows:
        try:
            if not re.fullmatch(r"[\w.-]{1,30}", str(a["datasource"]), re.A):
                continue
            out.append((str(a["datasource"]), str(a["entity"]["type"]), str(a["entity"]["code"]), moment(a["time"]),
                        str(a["level"]), number(a["value"]), number(a["historyValue"])))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    if rows and not out:
        raise SourceError("unexpected shape")
    return out


def bursts(alerts):
    """(feed, time) pairs where so many countries changed at once that none is believed."""
    seen = collections.defaultdict(set)
    for feed, kind, code, t, level, value, normal in alerts:
        if kind == "country" and level != "normal" and feed not in IGNORE_FEEDS:
            seen[(feed, t)].add(code)
    return {key: len(codes) for key, codes in seen.items() if len(codes) >= BURST_COUNTRIES}


def _place(kind, code):
    if kind == "country" and code in COUNTRIES:
        return {"country": code, "region": None, "name": country_name(code)}
    if kind == "region" and code in REGIONS:
        cc, name = REGIONS[code]
        return {"country": cc, "region": name, "name": "%s, %s" % (name, country_name(cc))}
    return None


def follow(alerts, open_, marks):
    """Apply alerts in time order. open_ and marks are keyed 'feed|type|code'.

    Returns the drops that ended. Changes open_ and marks in place.
    """
    ended, noisy = [], bursts(alerts)
    for feed, kind, code, t, level, value, normal in sorted(set(alerts), key=lambda a: a[3]):
        key = "%s|%s|%s" % (feed, kind, code)
        if feed in IGNORE_FEEDS or t <= marks.get(key, 0) or not _place(kind, code):
            continue
        marks[key] = t
        if level != "normal" and (feed, t) in noisy:
            continue  # a faulty minute neither starts nor ends anything
        ratio = value / normal if normal > 0 else 1.0
        if level != "normal" and ratio < BELOW:
            if normal < MIN_NORMAL:
                continue
            drop = open_.setdefault(key, {"start": t, "ratio": ratio, "value": value, "normal": normal})
            if ratio < drop["ratio"]:
                drop.update(ratio=ratio, value=value, normal=normal)
        elif key in open_:
            drop = open_.pop(key)
            if t - drop["start"] >= MIN_SECONDS:
                ended.append((key, drop, t))
    return ended


def _record(key, drop, end):
    feed, kind, code = key.split("|")
    place = _place(kind, code)
    start = from_unix(drop["start"])
    page = "%s%s/%s?from=%d&until=%d" % (HOME, kind, code, drop["start"] - 86400,
                                          (end or drop["start"] + 86400) + 3600)
    return report(NAME, NAME, "ioda:%s:%s:%s:%d" % (kind, code, feed, drop["start"]), page, iso(start), [place],
                  "%s: %d%% %s" % (place["name"], round(drop["ratio"] * 100),
                                   FEEDS.get(feed, "of the usual " + clean(feed, 30) + " signal")),
                  end=iso(from_unix(end)) if end else None, open_=end is None,
                  extent="nationwide" if kind == "country" else None,
                  values={"feed": feed, "ratio": drop["ratio"], "value": drop["value"], "normal": drop["normal"]})


def collect(ctx, previous):
    now = int(ctx.now.timestamp())
    since = now - WINDOW_HOURS * 3600
    alerts, problems = [], []
    for kind in ("country", "region"):
        try:
            alerts += _alerts(ctx.fetch(API % (since, now, kind))[1])
        except FetchError as exc:
            if not (exc.timed_out and alerts):
                raise
            problems.append("the readings for regions timed out")
    alerts = [a for a in alerts if a[3] <= now + 3600]  # a reading cannot be from the future
    if not alerts:
        raise SourceError("no alerts at all in %d hours" % WINDOW_HOURS)

    open_, marks = dict(previous.get("open", {})), dict(previous.get("marks", {}))
    last = previous.get("last_run")
    if not isinstance(last, int) or now - last > WINDOW_HOURS * 3600:
        # A return to normal may have happened while nobody was looking.
        open_, marks = {}, {}
    ended = follow(alerts, open_, marks)

    records = {r["id"]: r for r in previous.get("records", []) if not r["open"]}
    for key, drop, end in ended:
        r = _record(key, drop, end)
        records[r["id"]] = r
    for key, drop in open_.items():
        if now - drop["start"] >= MIN_SECONDS:
            r = _record(key, drop, None)
            records[r["id"]] = r
    keep = [r for r in records.values()
            if r["open"] or (ctx.now - parse_time(r["end"])).days < KEEP_DAYS]
    noisy = [{"time": iso(from_unix(t)), "countries": n} for (feed, t), n in sorted(bursts(alerts).items(), key=lambda x: x[0][1])]
    newest = max(a[3] for a in alerts)
    if now - newest > OLD_HOURS * 3600:
        problems.append("the newest reading is %d hours old" % ((now - newest) // 3600))
    marks = dict(sorted(marks.items(), key=lambda m: m[1])[-20000:])  # the memory must stay small enough to read back
    out = {"records": keep, "open": open_, "marks": {k: t for k, t in marks.items() if t >= since or k in open_},
            "last_run": now, "bursts": noisy, "newest": iso(from_unix(newest))}
    if problems:
        out["problem"] = "; ".join(problems)
    return out


def clean_data(data):
    out = {"records": clean_reports(data), "open": {}, "marks": {}, "last_run": None, "bursts": []}
    try:
        for key, d in data.get("open", {}).items():
            feed, kind, code = key.split("|")
            if _place(kind, code):
                out["open"][key] = {"start": moment(d["start"]), "ratio": number(d["ratio"]),
                                    "value": number(d["value"]), "normal": number(d["normal"])}
        out["marks"] = {str(k): moment(v) for k, v in data.get("marks", {}).items()}
        out["bursts"] = [{"time": iso(parse_time(b["time"])), "countries": int(number(b["countries"]))}
                         for b in data.get("bursts", [])]
        if data.get("last_run") is not None:
            out["last_run"] = moment(data["last_run"])
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        # Damaged memory: start following afresh rather than trust part of it.
        out.update(open={}, marks={}, last_run=None, bursts=[])
    return out
