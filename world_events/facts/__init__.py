"""More about an alert already on the page, read from a second place.

One module for each kind of alert, so a new kind is one more module. Each has
NAME, LABEL, HOME, STALE_HOURS, LIMIT (items asked in one run), SHOW_OLD, and:

  wanted(data)                    {key: (mark, argument)} for the alerts on the page
  fetch_one(fetch, argument, now) what was found, or None; raises on failure
  clean_value(value)              the value rebuilt from what was remembered
  attach(data, values)            puts {key: value} on the alerts

Nothing here decides which alerts are shown or in what order, and a failure
leaves the alert as it was. Answers are remembered: an item is asked again only
when its mark changes or a day has passed, and a failed one after an hour.
"""
import datetime as dt

from . import bills, dips, holes, orders
from ..net import FetchError
from ..sources import SourceError
from ..util import clean, iso, parse_time

ALL = (dips, holes, bills, orders)
SECONDS = 30       # all of them together
EACH_SECONDS = 15  # and one of them
AGAIN = dt.timedelta(hours=24)
RETRY = dt.timedelta(hours=1)
HISTORY_AGE = dt.timedelta(hours=48)  # for a module that does not show old answers


def _time(value):
    t = parse_time(value)
    return iso(t) if t else None


def empty_slot():
    return {"items": {}, "last_success": None, "failing_since": None, "error": None}


def clean_state(saved):
    """The remembered answers that are still well formed."""
    out = {}
    for module in ALL:
        slot = saved.get(module.NAME) if isinstance(saved, dict) else None
        if not isinstance(slot, dict):
            continue
        items = {}
        found = slot.get("items")
        for key, c in (found.items() if isinstance(found, dict) else ()):
            try:
                value = c.get("value")
                items[clean(key, 60)] = {
                    "value": None if value is None else module.clean_value(value),
                    "mark": clean(c.get("mark"), 1000), "at": _time(c.get("at")),
                    "failed": _time(c.get("failed")), "failed_mark": clean(c.get("failed_mark"), 1000)}
            except Exception:  # one damaged answer is asked again
                continue
        out[module.NAME] = {"items": items, "last_success": _time(slot.get("last_success")),
                            "failing_since": _time(slot.get("failing_since")),
                            "error": clean(slot.get("error"), 200) or None}
    return out


def _due(c, mark, now):
    if c is None:
        return True
    if c["failed"] and c["failed_mark"] == clean(mark, 1000):
        return now - parse_time(c["failed"]) >= RETRY
    return c["mark"] != clean(mark, 1000) or not c["at"] or now - parse_time(c["at"]) >= AGAIN


def _ask(module, fetch, now, slot, wanted, log):
    items = {key: c for key, c in slot["items"].items() if key in wanted}
    todo = [key for key, (mark, _) in wanted.items() if _due(items.get(key), mark, now)]
    problem, answered = None, 0
    for key in todo[:module.LIMIT]:
        mark, argument = wanted[key]
        stop = False
        try:
            value = module.fetch_one(fetch, argument, now)
            value = None if value is None else module.clean_value(value)
        except Exception as exc:  # a changed format is a failure like any other
            problem = str(exc) if isinstance(exc, (FetchError, SourceError)) else \
                "unexpected answer (%s)" % type(exc).__name__
            # A place that is not answering, or says no, is not asked for the rest.
            stop = getattr(exc, "timed_out", False) or getattr(exc, "status", None) in (403, 429)
            old = items.get(key) or {"value": None, "mark": "", "at": None}
            items[key] = dict(old, failed=iso(now), failed_mark=clean(mark, 1000))
        else:
            answered += 1
            items[key] = {"value": value, "mark": clean(mark, 1000), "at": iso(now), "failed": None,
                          "failed_mark": ""}
        if stop:
            break
    slot["items"] = items
    if answered:
        slot["last_success"] = iso(now)
    if problem:
        slot.update(error=clean(problem, 200), failing_since=slot["failing_since"] or iso(now))
    elif not any(c["failed"] for c in items.values()):
        slot.update(error=None, failing_since=None)
    if todo:
        log("%s: %d of %d answered%s" % (module.NAME, answered, min(len(todo), module.LIMIT),
                                         ", FAILED: " + problem if problem else ""))


def _values(module, slot, wanted, now):
    out = {}
    for key, c in slot["items"].items():
        if key not in wanted or c["value"] is None:
            continue
        if module.SHOW_OLD or (c["mark"] == clean(wanted[key][0], 1000) and c["at"]
                               and now - parse_time(c["at"]) < HISTORY_AGE):
            out[key] = c["value"]
    return out


def run(fetch, now, saved, data, within, log):
    """Read what is new, put what is known on the alerts, and list these places with the sources.

    `within(fetch, seconds)` gives a fetch that keeps to a time budget.
    """
    spent = 0.0
    for module in ALL:
        try:
            wanted = module.wanted(data)
            if not wanted and module.NAME not in saved:
                continue
            slot = saved.setdefault(module.NAME, empty_slot())
            if wanted and SECONDS - spent > 1:
                started = dt.datetime.now()
                _ask(module, within(fetch, min(EACH_SECONDS, SECONDS - spent)), now, slot, wanted, log)
                spent += (dt.datetime.now() - started).total_seconds()
            module.attach(data, _values(module, slot, wanted, now))
            since = parse_time(slot["last_success"] or slot["failing_since"])
            data["sources"].append({
                "name": module.NAME, "label": module.LABEL, "home": module.HOME,
                "stale_hours": module.STALE_HOURS, "enabled": True, "last_success": slot["last_success"],
                "newest": None, "error": slot["error"], "date_only": False, "partial": False, "note": "",
                "stale": bool(slot["error"] and since and now - since > dt.timedelta(hours=module.STALE_HOURS)),
                # Not one of the places alerts come from: the first screen says nothing about it.
                "extra": True})
        except Exception as exc:  # more about an alert is never worth the page
            log("%s: not added (%s)" % (module.NAME, type(exc).__name__))
