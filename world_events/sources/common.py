"""The outage report every outage adapter produces, and its re-check."""
import json

from . import SourceError, chart
from ..places import COUNTRIES
from ..util import clean, make_cause, number, parse_time, safe_url


def _whole(text):
    return int(text) if len(text) <= 18 else None


def _decimal(text):
    try:
        return number(text) and float(text)
    except ValueError:
        return None


def parse_json(body):
    """json.loads that turns NaN, Infinity and absurd numbers into "nothing" at the door."""
    return json.loads(body.decode("utf-8"), parse_int=_whole, parse_float=_decimal, parse_constant=lambda _: None)


def load_json(body):
    try:
        return parse_json(body)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise SourceError("answer is not readable JSON")


def report(source, origin, rid, link, start, places, title, end=None, open_=False, network=None,
           cause=None, time_kind="started", mergeable=True, extent=None, values=None, lookback=0,
           kind="outage", said=None, doubt=False, narrower=False):
    return {"source": source, "origin": origin, "id": rid, "link": link, "start": start, "end": end,
            "open": open_, "places": places, "network": network, "title": title, "cause": cause,
            "time_kind": time_kind, "mergeable": mergeable, "extent": extent, "values": values or {},
            "lookback": lookback, "kind": kind, "said": said, "doubt": doubt, "narrower": narrower, "chart": None}


def clean_report(r):
    """The record if it is well formed, else None. Saved state is not trusted."""
    try:
        if parse_time(r["start"]) is None or (r["end"] is not None and parse_time(r["end"]) is None):
            return None
        places = []
        for p in r["places"]:
            if p["country"] not in COUNTRIES:
                return None
            region = clean(p["region"], 80) if p["region"] else None
            places.append({"country": p["country"], "region": region, "name": clean(p["name"], 120)})
        link = safe_url(r["link"])
        if link is None or (r["source"] == "ioda" and not places):
            return None
        cause = r["cause"]
        if cause is not None:
            cause = make_cause(cause["quote"], cause["said_by"], cause["link"])
        values = {}
        for key in ("ratio", "value", "normal"):
            if key in r["values"]:
                values[key] = number(r["values"][key])
        if "feed" in r["values"]:
            values["feed"] = clean(r["values"]["feed"], 30)
        out = report(clean(r["source"], 20), clean(r["origin"], 20), clean(r["id"], 200), link, r["start"], places,
                      clean(r["title"], 300), r["end"], bool(r["open"]),
                      clean(r["network"], 60) if r["network"] else None, cause,
                      "reported" if r["time_kind"] == "reported" else "started", bool(r["mergeable"]),
                      r["extent"] if r["extent"] in ("nationwide", "regions") else None, values,
                      24 if r.get("lookback") else 0, "update" if r.get("kind") == "update" else "outage",
                      make_cause(r["said"]["quote"], r["said"]["said_by"], r["said"]["link"]) if r.get("said") else None,
                      bool(r.get("doubt")), bool(r.get("narrower")))
        if r.get("chart"):
            out["chart"] = chart.checked(r["chart"])
        restored = safe_url(r.get("restored"))
        if restored:
            out["restored"] = restored
        return out
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None


def clean_reports(data):
    rows = data.get("records") if isinstance(data, dict) else None
    return [c for c in map(clean_report, rows) if c] if isinstance(rows, list) else []
