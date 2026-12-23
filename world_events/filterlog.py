"""What the signal filter let through, and why, kept for a later review of its limits.

Nothing here changes what the page shows. All of it is public data.
"""
import datetime as dt

from .match import signal_rows
from .sources import ioda
from .util import clean, iso, number, parse_time

KEEP_DAYS = 35
MAX_ENTRIES = 3000
LISTS = ("reported", "signals", "signals, under the cut", "long-running", "not listed")


def _placement(data, shown):
    """report id -> (which list its event is on, the event's score, how sure).

    The signals list shows one row per country, so "shown" counts rows.
    """
    out = {}
    on_page = {event["id"] for row in signal_rows(data["signals"])[:shown] for event in row}
    for name, events in (("reported", data["events"]), ("signals", data["signals"]),
                         ("long-running", data["long_running"])):
        for event in events:
            where = "signals, under the cut" if name == "signals" and event["id"] not in on_page else name
            for r in event["reports"]:
                out[r["id"]] = (where, event["score"]["total"], event["confidence"])
    return out


def update(log, records, data, now, shown):
    """Add or refresh one entry per drop that passed the filter."""
    places = _placement(data, shown)
    for r in records:
        v = r["values"]
        if not all(k in v for k in ("ratio", "value", "normal", "feed")):
            continue
        end = parse_time(r["end"]) if r["end"] else now
        minutes = int((end - parse_time(r["start"])).total_seconds() // 60)
        where, score, confidence = places.get(r["id"], ("not listed", None, None))
        old = log.get(r["id"], {})
        log[r["id"]] = {
            "place": r["places"][0]["name"], "feed": v["feed"], "start": r["start"], "end": r["end"],
            "minutes": minutes, "lowest_ratio": round(v["ratio"], 4), "value": v["value"], "normal": v["normal"],
            "why": "fell to %.1f%% of normal (limit: under %d%%); %s %d minutes (at least %d); "
                   "normal value %d (at least %d)" %
                   (v["ratio"] * 100, ioda.BELOW * 100, "lasted" if r["end"] else "going for", minutes,
                    ioda.MIN_SECONDS // 60, v["normal"], ioda.MIN_NORMAL),
            "first_logged": old.get("first_logged") or iso(now), "last_seen": iso(now),
            "listed": where, "score": score, "confidence": confidence,
            "ever_on_page": bool(old.get("ever_on_page")) or where in ("reported", "signals", "long-running"),
        }
    oldest = now - dt.timedelta(days=KEEP_DAYS)
    kept = sorted((k for k, e in log.items() if parse_time(e["last_seen"]) >= oldest),
                  key=lambda k: log[k]["last_seen"])[-MAX_ENTRIES:]
    return {k: log[k] for k in kept}


def clean_log(log):
    """Saved entries are not trusted; a bad one is dropped."""
    out = {}
    if not isinstance(log, dict):
        return out
    for rid, e in log.items():
        try:
            if e["listed"] not in LISTS or parse_time(e["last_seen"]) is None or parse_time(e["start"]) is None:
                continue
            out[clean(rid, 200)] = {
                "place": clean(e["place"], 120), "feed": clean(e["feed"], 30), "start": iso(parse_time(e["start"])),
                "end": iso(parse_time(e["end"])) if e["end"] else None, "minutes": int(number(e["minutes"])),
                "lowest_ratio": number(e["lowest_ratio"]), "value": number(e["value"]), "normal": number(e["normal"]),
                "why": clean(e["why"], 300), "first_logged": iso(parse_time(e["first_logged"])),
                "last_seen": iso(parse_time(e["last_seen"])), "listed": e["listed"],
                "score": None if e["score"] is None else int(number(e["score"])),
                "confidence": clean(e["confidence"], 30) or None, "ever_on_page": bool(e["ever_on_page"])}
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    return out
