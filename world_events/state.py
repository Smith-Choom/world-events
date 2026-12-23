"""What is remembered between runs, and how damaged or lost memory is handled.

The published state.json is read back first and the cached copy is the spare.
All of it is public data. Nothing in it is trusted: every record is re-checked.
"""
import datetime as dt
import json

from . import facts
from .filterlog import clean_log
from .guess import clean_history
from .net import FetchError
from .sources import ALL, gdelt
from .sources.common import parse_json
from .util import clean, iso, parse_time

VERSION = 1
MAX_STATE = 8 * 1024 * 1024


def empty():
    return {"version": VERSION, "saved_at": None, "reset_on": None, "sources": {}, "news": {}, "filter_log": {},
            "guesses": {}, "facts": {}}


def _time_or_none(value):
    t = parse_time(value)
    return iso(t) if t else None


def parse(raw):
    """A clean state, or None when the whole file cannot be used."""
    try:
        if len(raw) > MAX_STATE:
            return None
        data = parse_json(raw)
        if data["version"] != VERSION or parse_time(data["saved_at"]) is None:
            return None
        if not isinstance(data["sources"], dict):
            return None
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, RecursionError):
        return None
    out = empty()
    out["saved_at"] = _time_or_none(data["saved_at"])
    out["reset_on"] = _time_or_none(data.get("reset_on"))
    for module in ALL:
        saved = data["sources"].get(module.NAME)
        if not isinstance(saved, dict):
            continue
        try:
            body = module.clean_data(saved.get("data") or {})
        except Exception:  # one damaged part must not lose the rest
            body = {}
        out["sources"][module.NAME] = {
            "data": body,
            "last_success": _time_or_none(saved.get("last_success")),
            "failing_since": _time_or_none(saved.get("failing_since")),
            "newest": _time_or_none(saved.get("newest")),
            "error": clean(saved.get("error"), 200) or None,
        }
    try:
        out["filter_log"] = clean_log(data.get("filter_log"))
    except Exception:
        out["filter_log"] = {}
    try:
        out["guesses"] = clean_history(data.get("guesses"))
    except Exception:
        out["guesses"] = {}
    try:
        out["facts"] = facts.clean_state(data.get("facts"))
    except Exception:
        out["facts"] = {}
    news = data.get("news")
    if isinstance(news, dict):
        for rid, rows in news.items():
            if isinstance(rows, list):
                good = []
                for a in rows[:3]:
                    a = gdelt.clean_article(dict(a, country="", places=[])) if isinstance(a, dict) else None
                    if a:
                        good.append({k: a[k] for k in ("headline", "outlet", "link", "seen")})
                if good:
                    out["news"][str(rid)] = good
    return out


def load(path, url, fetch, now, log=print):
    """The newest usable copy. With none, a fresh state marked as reset today."""
    found = []
    if url:
        try:
            found.append(("published", fetch(url, max_bytes=MAX_STATE)[1]))
        except FetchError as exc:
            log("state: published copy not read (%s)" % exc)
    if path:
        try:
            with open(path, "rb") as f:
                found.append(("cached", f.read(MAX_STATE + 1)))
        except OSError:
            log("state: no cached copy")
    best = None
    for where, raw in found:
        try:
            state = parse(raw)
        except Exception:  # whatever is in the file, the page is still built
            state = None
        if state is None:
            log("state: %s copy is damaged, ignored" % where)
        elif parse_time(state["saved_at"]) > now + dt.timedelta(hours=1):
            log("state: %s copy is dated in the future, ignored" % where)
        elif best is None or state["saved_at"] > best["saved_at"]:
            best = state
    if best is None:
        log("state: nothing usable, starting again")
        best = empty()
        best["reset_on"] = iso(now)
    return best
