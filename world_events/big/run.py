"""One round: read the feeds, run the rule, join the listed entries, hand back entries and what is not known."""
import datetime as dt
import importlib
import os
import threading
import time

from . import MILITARY, RULE, entries, feeds, listed, store as memory
from .. import guess, render
from ..net import FetchError, fetch as net_fetch
from ..refusing import refuses
from ..sources import SourceError

FEED_SECONDS = 8       # for all feeds together, they are read side by side
RULE_SECONDS = 6
FILE = "big-headlines.json.gz"


def _side_by_side(tasks, seconds):
    """Runs each task on its own thread and returns the results that came in time.

    A server that trickles or hangs is left behind; its thread dies with the run and its late answer is not used.
    """
    results, lock = {}, threading.Lock()

    def one(key, task):
        try:
            value = (True, task())
        except (FetchError, SourceError) as exc:
            value = (False, str(exc))
        except Exception as exc:  # a changed format must not break the run
            value = (False, "unexpected answer (%s)" % type(exc).__name__)
        with lock:
            results[key] = value

    threads = [threading.Thread(target=one, args=item, daemon=True) for item in tasks.items()]
    end = time.monotonic() + seconds
    for t in threads:
        t.start()
    for t in threads:
        t.join(max(0, end - time.monotonic()))
    with lock:
        done = dict(results)
    return {key: done.get(key, (False, "no answer within %d seconds" % seconds)) for key in tasks}


def read_feeds(fetch, store, names, log):
    end = time.monotonic() + FEED_SECONDS - 1

    def ask(outlet, url):
        raw = fetch(url, max_bytes=feeds.MAX_BYTES, timeout=6, retries=1, pause=0.5, deadline=end)[1]
        return feeds.parse(outlet, raw, store.now)

    tasks = {(name, url): (lambda o=feeds.BY_NAME[name], u=url: ask(o, u))
             for name in names for url in feeds.BY_NAME[name].urls}
    answers = _side_by_side(tasks, FEED_SECONDS)
    for name in names:
        mine = [answers[name, url] for url in feeds.BY_NAME[name].urls]
        good = [value for ok, value in mine if ok]
        for rows, _ in good:
            store.add(rows)
        if len(good) == len(mine):
            store.read_ok(name, max(reach for _, reach in good))
        else:  # headlines that came are kept, but the outlet does not count as read
            error = next(value for ok, value in mine if not ok)
            store.read_failed(name, error if len(mine) == 1 else "%d of %d feeds not read: %s" % (
                len(mine) - len(good), len(mine), error))
            log("big: %s: FAILED: %s" % (name, store.feeds[name]["error"]))


def _rule():
    return importlib.import_module("." + RULE, __package__)


def areas():
    """The kinds of event looked for. Politics is not among them: the study found the rule too loose there."""
    return ("cyber", "military") if MILITARY else ("cyber",)


def apply(rule, store, names):
    """The rule on what is held. Days that were not read well are not used to say how common a word is."""
    good = store.well_read(names)
    today = [d for d in ((store.now + dt.timedelta(days=n)).date().isoformat() for n in (0, 1))]
    rows = [{k: r[k] for k in "odtuh"} for r in store.rows.values() if r["o"] in names]
    known = {r["d"] for r in rows}
    days = set(good) | {d for d in today if d in known}
    if not days:
        return [], good
    # A headline older than every well-read day has nothing to be compared with.
    rows = [r for r in rows if r["d"] >= min(days)]
    return rule.find(sorted(rows, key=lambda r: (r["d"], r["o"], r["h"], r["u"])), days, areas()), good


def status(rule, store, names, good, error):
    """What may and may not be said. No entry means "nothing large" only when nothing_large_allowed is true."""
    now = store.now
    last_two = [(now.date() - dt.timedelta(days=n)).isoformat() for n in (2, 1, 0)]
    unread = {d: [n for n in names if not store.knows(n, d)] for d in last_two}
    need = (now.date() - dt.timedelta(days=rule.NEEDS)).isoformat()
    past = [d for d in store.days() if d >= need]
    # With few of the outlets the rule was tuned on, silence says little: the study's silence was that of ten.
    enough = len(names) * 2 > len(rule.OUTLETS)
    return {"rule": rule.NAME, "areas": list(areas()), "error": error,
            "days_known": sum(d in good for d in past), "days_needed": rule.NEEDS,
            "days_not_read": [d for d in past if d not in good], "reset_on": store.reset_on,
            "outlets_not_read": {d: v for d, v in unread.items() if v}, "enough_outlets": enough,
            "nothing_large_allowed": enough and not error and not any(unread.values()),
            "outlets": [{"name": n, "last_success": store.feeds.get(n, {}).get("last_success"),
                         "error": store.feeds.get(n, {}).get("error"),
                         "newest": max((r["t"] for r in store.rows.values() if r["o"] == n), default=None) or None,
                         "days_known": sum(store.knows(n, d) for d in past)} for n in names]}


def update(folder, now, fetch=net_fetch, log=print, entry_file=listed.FILE):
    """{"events": [...], "status": {...}}. `folder` holds the store; None keeps nothing between runs."""
    began = time.monotonic()
    rule = _rule()
    names = [o.name for o in feeds.ALL]
    path = os.path.join(folder, FILE) if folder else None
    store = memory.load(path, now, log) if path else memory.Store(now)
    read_feeds(fetch, store, names, log)
    store.trim()
    fetched = time.monotonic()
    ok, value = _side_by_side({"rule": lambda: apply(rule, store, names)}, RULE_SECONDS)["rule"]
    found, good = value if ok else ([], store.well_read(names))
    events, error = [], None if ok else "the rule did not finish: %s" % value
    try:
        events = entries.build(found, store, log)
    except Exception as exc:
        error = "the entries could not be made (%s)" % type(exc).__name__
        log("big: no entries from the rule (%s)" % type(exc).__name__)
    given, count = listed.load(entry_file, now, log)
    try:
        events = listed.join(events, given, now, areas())
    except Exception as exc:
        count["error"] = "the entries could not be joined (%s)" % type(exc).__name__
        log("big: listed entries left out (%s)" % type(exc).__name__)
    size = 0
    try:
        size = store.save(path) if path else 0
    except OSError as exc:
        log("big: the store could not be kept (%s)" % type(exc).__name__)
    out = {"events": events, "status": dict(status(rule, store, names, good, error), listed=count)}
    s = out["status"]
    s["nothing_large_allowed"] = s["nothing_large_allowed"] and not count["error"]
    log("big: %d large events; %d headlines, %d of %d days known, %d bytes; feeds %.1f s, rule and entries %.1f s" % (
        len(events), len(store.rows), s["days_known"], s["days_needed"], size, fetched - began,
        time.monotonic() - fetched))
    return out


def only_listed(now, log=print, entry_file=None):
    """The entries from our search or added by hand, without the rule, its feeds or its store. Asks nobody anything."""
    given, count = listed.load(entry_file or listed.FILE, now, log)
    return {"events": listed.join([], given, now, areas()), "status": {"rule": None, "listed": count}}


def _shown(event, log):
    """The event without a refusing outlet's headlines, or None when no other is left or it cannot be written out."""
    reports = [r for r in event["reports"] if not refuses(r["link"])]
    if not reports:
        return None
    event = dict(event, reports=reports, quotes=[q for q in event["quotes"] if not refuses(q["link"])])
    if refuses(event["link"]):
        r = reports[0]
        event = {k: v for k, v in event.items() if k not in listed.TONGUE}  # those belonged to the headline that left
        event.update(title=r["title"], link=r["link"], publisher=r["publisher"], **listed.tongue(r))
    outlets = list(dict.fromkeys(r["publisher"] for r in reports))
    event.update(reported_by=outlets, outlets=len(outlets), headlines=len(reports))
    try:
        render.check(event)
    except Exception as exc:
        log("big: one entry left out (%s)" % type(exc).__name__)
        return None
    return event


def add(data, history, found, now, log=print):
    """Puts the events on the page's data, and our guess on each attack. With none the data stays as it was."""
    events = [e for e in (_shown(e, log) for e in found["events"]) if e]
    if events or found["status"]["listed"]["error"]:
        data["big"] = dict(found, events=events)
    guesses, names = guess.make(events, [])
    guess.record(history, guesses, names, now)
    data["guesses"].update(guesses)
