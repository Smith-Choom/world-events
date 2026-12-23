"""Our own guess on each alert: could it be part of the contest between the US and Russia?

checklist.py decides; it is the tested checklist, copied unchanged. This file gives it each alert, takes its
answer apart for the page, lets a government or court statement replace it, and keeps every guess with its date.
"""
import json
import os
import re

from . import checklist
from .sources import said
from .util import EASTERN, clean, iso, parse_time, safe_url

VERSION = "3"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
MAX_LINES = 10000  # about 150 bytes each
RANK = ("Very unlikely", "Unlikely", "Cannot tell", "Possible", "Likely")
_QUOTED = re.compile(r"^(.*?): “(.*)”$", re.S)


def _load(name):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def cases():
    """The 33 past cases with the first answer the checklist gave each."""
    return _load("cases.json")


def hand_statements():
    """Statements tied to one alert by a person, since no fixed rule can tell which alert a statement is about."""
    out = {}
    for row in _load("statements.json"):
        try:
            link, date = safe_url(row["link"]), parse_time(row["date"])
            if link and date and row["says"] in ("russia", "us", "other"):
                out[row["alert"]] = {"who": clean(row["who"], 60), "date": row["date"][:10], "link": link,
                                     "quote": clean(row["quote"], 300), "says": row["says"]}
        except (KeyError, TypeError, AttributeError):
            continue
    return out


def _orgs(event):
    return event.get("reported_by") or []


def _countries(event):
    return list(dict.fromkeys(p["country"] for p in event.get("places", []) if p.get("country")))


def _answer(item, countries):
    d = checklist.decide(item)
    found = {}
    for line in d["to"] + d["against"]:
        hit = _QUOTED.match(line)
        tag, words = (hit.group(1), hit.group(2)) if hit else (line, "")
        found = {"tag": tag, "words": clean(words, 200)}
    bloc = any(c in checklist.BLOC for c in countries)
    return dict({"step": d["step"], "rule": d["rule"], "basis": d["basis"], "kind": item["kind"], "bloc": bloc,
                 "sources": item.get("sources", 1), "tag": "", "words": ""}, **found)


def _report(event, gov):
    """An outage or an update: the checklist reads the words of whoever reported it."""
    text = (event.get("said") or {}).get("quote") or ""
    cause = (event.get("cause") or {}).get("quote") or ""
    if cause and cause not in text:
        text = (text + ". " + cause.replace("_", " ").lower()).strip(" .")
    countries = _countries(event)
    g = _answer({"kind": "outage", "text": text, "countries": countries, "sources": len(_orgs(event)) or 1}, countries)
    g["orgs"] = _orgs(event)
    cause = event.get("cause")
    if cause:
        g["cause"] = {"said_by": cause["said_by"], "quote": cause["quote"], "link": cause.get("link")}
    g["link"] = event.get("link")
    return g


def _hole(flaw, gov):
    """One security hole. A government warning that names it either counts in the checklist or, when it came
    after the hole was listed, replaces the guess."""
    warned = gov.get(flaw["cve"])
    later = warned and warned["date"] >= flaw["added"]
    g = _answer({"kind": "hole", "text": flaw.get("what", ""), "countries": [], "gov_hole": bool(warned) and not later,
                 "ransomware": bool(flaw.get("ransomware"))}, [])
    if warned:
        g["statement" if later else "warning"] = warned
    return g


def _paper(event):
    """An order or a bill. A bill is read with its official title, which may name a country the short one
    does not; then the official title is what the page quotes."""
    title = event.get("title") or ""
    official = (event.get("bill") or {}).get("official") or ""
    g = _answer({"kind": "paper", "text": title, "countries": []}, [])
    if official and official != title and g["step"] != "Official statement":
        g = _answer({"kind": "paper", "text": "%s. %s" % (title, official), "countries": []}, [])
        if g["step"] == "Official statement":
            title = official
    g["link"], g["title"] = event.get("link"), title
    return g


def _travel(event):
    cause = (event.get("cause") or {}).get("quote") or ""
    title = "%s. %s" % (event.get("country") or "", cause)
    g = _answer({"kind": "travel", "text": title, "countries": _countries(event)}, _countries(event))
    g["link"], g["title"] = event.get("link"), clean(title, 240).strip(" .")
    return g


def warnings(records):
    """CVE number to the earliest government warning that lays it on a state."""
    out = {}
    for r in sorted(records, key=lambda r: r["time"]):
        for cve in r.get("cves", []):
            out.setdefault(cve, {"who": "CISA and partners", "date": r["time"][:10], "link": r["link"],
                                 "quote": r["quote"] or r["headline"], "says": "russia"})
    return out


def _name(event, flaw=None):
    if flaw:
        return clean("%s %s" % (flaw.get("vendor", ""), flaw.get("product", "")), 60) + ", " + flaw["cve"]
    if event.get("places"):
        return clean("%s: %s" % (event["kind"], event["places"][0].get("name") or ""), 60)
    return clean(event.get("title") or event["kind"], 60)


def make(events, gov_records):
    """{alert key: guess}, and {alert key: short name}. Military headlines are not alerts and get none."""
    gov, hand = warnings(gov_records), hand_statements()
    guesses, names = {}, {}

    def put(key, name, g):
        if key in hand:
            g["statement"] = hand[key]
        guesses[key], names[key] = g, name

    for event in events:
        kind = event["kind"]
        try:
            if event.get("confidence") == "signal_only":
                countries = _countries(event)
                g = _answer({"kind": "dip", "countries": countries}, countries)
                g["orgs"] = _orgs(event)
                put(event["id"], _name(event), g)
            elif kind in ("outage", "update"):
                put(event["id"], _name(event), _report(event, gov))
            elif kind == "exploited_flaw":
                for flaw in event.get("flaws", []):
                    put("cve:" + flaw["cve"], _name(event, flaw), _hole(flaw, gov))
            elif kind == "advisory":
                put(event["id"], _name(event), _travel(event))
            elif kind == "presidential" or (kind == "congress" and not event["bill"].get("naming")):
                put(event["id"], _name(event), _paper(event))
        except Exception:  # one odd alert goes without a guess
            continue
    return guesses, names


# ---- the record of every guess

def _line(value):
    try:
        date, step, rule, words = value
        if parse_time(date) and step in RANK + ("Official statement",):
            return [date[:10], step, int(rule), clean(words, 80)]
    except (TypeError, ValueError):
        pass
    return None


def clean_history(data):
    out = {}
    for key, row in (data.items() if isinstance(data, dict) else ()):
        if not isinstance(row, dict) or not _line(row.get("f")):
            continue
        entry = {"n": clean(row.get("n"), 90), "v": clean(row.get("v"), 8), "f": _line(row["f"])}
        if _line(row.get("l")):
            entry["l"] = _line(row["l"])
        got = row.get("o")
        try:
            if got and parse_time(got["date"]) and safe_url(got["link"]) and got["says"] in ("russia", "us", "other"):
                entry["o"] = {"who": clean(got["who"], 60), "date": got["date"][:10], "link": got["link"],
                              "quote": clean(got["quote"], 300), "says": got["says"]}
        except (KeyError, TypeError, AttributeError):
            pass
        out[clean(str(key), 90)] = entry
    return out


def record(history, guesses, names, now):
    """Keep the first guess on each alert and, when the facts change it, the latest beside it."""
    today = now.astimezone(EASTERN).strftime("%Y-%m-%d")
    for key, g in guesses.items():
        key = clean(key, 90)
        entry = history.get(key)
        line = [today, g["step"], g["rule"], clean(g["words"], 80)]
        if g.get("statement"):
            if entry and "o" not in entry:  # an outcome counts only beside a guess made before it
                entry["o"] = g["statement"]
        elif g["step"] == "Official statement":
            continue
        elif entry is None:
            history[key] = {"n": clean(names.get(key), 90), "v": VERSION, "f": line}
        else:
            last = entry.get("l") or entry["f"]
            if (last[1], last[2]) != (line[1], line[2]):
                entry["l"] = line
                entry["v"] = VERSION
    if len(history) > MAX_LINES:  # oldest first; a line with an outcome stays
        spare = sorted((k for k, v in history.items() if "o" not in v), key=lambda k: history[k]["f"][0])
        for key in spare[:len(history) - MAX_LINES]:
            del history[key]
    return history


def result(step, says):
    """How a first answer stands against what was said later."""
    if step == "Cannot tell":
        return "No answer given"
    up = step in ("Possible", "Likely")
    return "Right" if up == (says in ("russia", "us")) else "Wrong"


def made(history):
    """Guesses made on this page that have since had an answer, newest first."""
    out = [{"name": v["n"], "first": v["f"], "latest": v.get("l"), "outcome": v["o"],
            "result": result(v["f"][1], v["o"]["says"])} for v in history.values() if "o" in v]
    return sorted(out, key=lambda x: (x["outcome"]["date"], x["name"]), reverse=True)
