"""Shared by the sources whose items are dated documents rather than outages."""
import datetime as dt
import re

from . import SourceError
from ..util import UTC, clean, iso, make_cause, parse_time, safe_url

KEEP_DAYS = 9  # records kept a little longer than the 7 days they are listed


def date(value):
    """'2026-12-22' if the value is a real date, else None."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return None
    return value if parse_time(value) else None


def recent(day, now, days=KEEP_DAYS):
    latest = (now + dt.timedelta(days=1)).strftime("%Y-%m-%d")  # a date after tomorrow is a mistake
    return (now - dt.timedelta(days=days)).strftime("%Y-%m-%d") <= day <= latest


def midnight(day):
    """A date as a stored time. It is shown as a date, never as a time."""
    return iso(dt.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=UTC))


def rows(value, what="answer"):
    if not isinstance(value, list) or not value:
        raise SourceError("%s is empty or not the expected shape" % what)
    return value


def most(parsed, total):
    """A format that changed under us is a failure, not a quiet day."""
    if not parsed or len(parsed) * 2 < total:
        raise SourceError("unexpected shape")
    return parsed


def cause(quote, said_by, link, about=None, cap=400):
    c = make_cause(quote, said_by, link, cap)
    if c and about:
        c["about"] = clean(about, 200)
    return c


def event(kind, rid, source, title, day, listed, base, link, label, extras=None, causes=(), facts=(), places=(),
          detail=None):
    """One alert. `day` is what happened when; `listed` is when it could first be read.

    `detail` holds the facts as separate values, for data.json and whatever layout reads it.
    """
    link = safe_url(link)
    causes = [c for c in causes if c]
    return {**(detail or {}), "id": rid, "kind": kind, "title": clean(title, 300), "places": list(places), "started": midnight(day),
            "start_kind": kind, "ended": None, "open": False, "updated": midnight(day), "time_precision": "date",
            "cause": causes[0] if causes else None, "more_causes": causes[1:], "facts": list(facts),
            "confidence": "single_source", "listed_from": midnight(listed), "base": base,
            "extras": dict(extras or {}), "related_news": [],
            "reports": [{"id": rid, "source": source, "origin": source, "link": link, "start": midnight(day),
                         "end": None, "time_kind": "date", "title": label, "values": {}}]}


def cleaned(data, one):
    """The records of saved data that are still well formed."""
    found = data.get("records") if isinstance(data, dict) else None
    out = []
    for r in found if isinstance(found, list) else []:
        try:
            c = one(r)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if c:
            out.append(c)
    return out
