"""Data to HTML. Markup lives in web/template.html; every value is escaped here."""
import html
import os
import re
import shutil
import string

from .match import signal_rows
from .util import safe_url, when

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
SIGNALS_SHOWN = 10  # rows: one per country
MILITARY_SHOWN = 10
FLAWS_SHOWN = 3
BASES = {"exploited_flaw": "exploited flaws", "advisory": "advisory changed level",
         "presidential": "presidential document", "congress": "bill status"}
CONFIDENCE = {
    "signal_only": "Signal only. A machine saw a drop; nobody has said what it is.",
    "single_source": "One source has reported it.",
    "multiple_sources": "More than one source agrees that it happened. That is not agreement on why.",
}
PARTS = {"extent": "how widespread", "depth": "how deep the drop", "due": "fix due within 3 days",
         "ransomware": "known use in ransomware", "agreement": "more than one source",
         "fresh": "recent or still going", "cap": "limit for unexplained signals"}
FEEDS = {"bgp": "routed networks", "ping-slash24": "networks answering checks"}


def blocks():
    with open(os.path.join(WEB, "template.html"), encoding="utf-8") as f:
        pieces = re.split(r"<!--block (\w+)-->\n", f.read())
    return {name: string.Template(body.rstrip("\n")) for name, body in zip(pieces[1::2], pieces[2::2])}


def e(value):
    return html.escape(str(value), quote=True)


def _link(url, allow_http=False):
    return e(safe_url(url, allow_http) or "#")


def _said(t, c, label):
    if c.get("about"):
        return t["flaw"].substitute(about=e(c["about"]), who=e(c["said_by"]), quote=e(c["quote"]),
                                    link=_link(c["link"]))
    return t["cause_said"].substitute(label=e(label), who=e(c["said_by"]), quote=e(c["quote"]), link=_link(c["link"]))


def _cause(t, event):
    cause = event["cause"]
    if event["kind"] == "exploited_flaw" and cause:
        items = [_said(t, c, "") for c in [cause] + event["more_causes"]]
        if len(items) > FLAWS_SHOWN:
            return t["flaws_folded"].substitute(label=e(event["cause_label"]), count=len(items), items="\n".join(items))
        return t["flaws"].substitute(label=e(event["cause_label"]), items="\n".join(items))
    if not cause:
        if event["kind"] == "outage":
            return t["cause_none"].substitute()
        if event["kind"] == "advisory":
            return t["reason_none"].substitute(link=_link(event["reports"][0]["link"]))
        return ""
    if event["kind"] != "outage":
        return _said(t, cause, event["cause_label"])
    quote, block = cause["quote"], "cause_netblocks"
    if cause["said_by"] == "Cloudflare Radar":
        quote, block = quote.replace("_", " ").capitalize(), "cause_cloudflare"
    return t[block].substitute(label=e(event["cause_label"]), who=e(cause["said_by"]), quote=e(quote),
                               link=_link(cause["link"]))


def _when(event):
    dated = {"exploited_flaw": "Added %s", "advisory": "Advisory dated %s", "presidential": "Signed %s",
             "congress": "Latest action %s"}
    if event["kind"] in dated:
        return dated[event["kind"]] % when(event["started"], "date") + " (date only)."
    kind = "Reported" if event["start_kind"] == "reported" else "Started"
    text = "%s %s" % (kind, when(event["started"], event["time_precision"]))
    if event["open"]:
        return text + ". Still going at the last check."
    if event["ended"]:
        return "%s. Ended %s." % (text, when(event["ended"], event["time_precision"]))
    if event["start_kind"] == "reported":
        return text + ". The start time was not given."
    return text + "."


def _where(places):
    if not places:
        return "not stated"
    names = [p["name"] for p in places]
    extra = " and %d more" % (len(names) - 6) if len(names) > 6 else ""
    return "; ".join(names[:6]) + extra


def _report(t, r):
    if r["source"] not in ("ioda", "netblocks", "cloudflare"):
        return t["document"].substitute(link=_link(r["link"]), label=e(r["title"]))
    if r["source"] == "ioda":
        v = r["values"]
        label = "IODA"
        text = "%s: %s %d of the usual %d, from %s%s" % (
            r["title"].split(": ", 1)[0], FEEDS.get(v.get("feed"), v.get("feed", "signal")),
            v.get("value", 0), v.get("normal", 0), when(r["start"]),
            " to " + when(r["end"]) if r["end"] else ", not yet recovered")
    else:
        label = "NetBlocks" if r["source"] == "netblocks" else "Cloudflare Radar"
        text = "%s (%s %s)" % (r["title"], "posted" if r["time_kind"] == "reported" else "start", when(r["start"]))
    return t["report"].substitute(link=_link(r["link"]), label=e(label), text=e(text))


def _why(event):
    score = event["score"]
    base = BASES.get(event["kind"]) or (
        "outage signal" if event["confidence"] == "signal_only" else "reported outage")
    parts = ["%d %s" % (score["base"], base)]
    parts += ["%+d %s" % (score[k], label) for k, label in PARTS.items() if k in score]
    return "%s = %d points." % (" ".join(parts), score["total"])


def _event(t, event, more=""):
    news = ""
    if event["related_news"]:
        news = t["news"].substitute(items="\n".join(
            t["news_item"].substitute(link=_link(a["link"], True), headline=e(a["headline"]),
                                      outlet=e(a["outlet"]), seen=e(when(a["seen"])))
            for a in event["related_news"]))
    reports = event["reports"]
    shown = [_report(t, r) for r in reports[:8]]
    if len(reports) > 8:
        shown.append("<li>%d more measurements are in data.json.</li>" % (len(reports) - 8))
    where = ""
    if event["places"] or event["kind"] == "outage":
        where = t["where"].substitute(text=e(_where(event["places"])))
    facts = "\n".join(t["fact"].substitute(text=e(f)) for f in event.get("facts", []))
    return t["event"].substitute(
        title=e(event["title"]), when=e(_when(event)), where=where, facts=facts, cause=_cause(t, event),
        confidence=e(CONFIDENCE[event["confidence"]]), reports="\n".join(shown), news=news,
        total=event["score"]["total"], why=e(_why(event)), more=more)


def _list(t, events, empty):
    if not events:
        return t["empty"].substitute(text=e(empty))
    return t["list"].substitute(items="\n".join(_event(t, ev) for ev in events))


def _more(t, row):
    """The other drops in a row's country, each span still listed."""
    others = sorted(row[1:], key=lambda ev: ev["started"])
    if not others:
        return ""
    items = "\n".join(t["drop"].substitute(
        title=e(ev["title"]), when=e(_when(ev)),
        links=", ".join(t["chart"].substitute(link=_link(r["link"]), number=n)
                        for n, r in enumerate(ev["reports"][:8], 1))) for ev in others)
    return t["more"].substitute(
        count=len(others), drops="drop" if len(others) == 1 else "drops",
        country=e(others[0]["places"][0]["name"].split(", ")[-1]), since=e(when(others[0]["started"])), items=items)


def _signals(t, events):
    rows = signal_rows(events)
    if not rows:
        return t["empty"].substitute(text="No unexplained signals right now.")
    items = []
    for row in rows[:SIGNALS_SHOWN]:
        more = _more(t, row)
        items.append(_event(t, row[0], more))
    out = t["list"].substitute(items="\n".join(items))
    if len(rows) > SIGNALS_SHOWN:
        out += "\n" + t["empty"].substitute(text=e(
            "%d more countries with lower-scored signals are not shown here; they are in data.json."
            % (len(rows) - SIGNALS_SHOWN)))
    return out


def _military(t, items):
    if not items:
        return t["empty"].substitute(text="No military news read in the last 7 days.")
    return t["military"].substitute(items="\n".join(
        t["military_item"].substitute(link=_link(i["link"]), headline=e(i["headline"]), outlet=e(i["outlet"]),
                                      time=e(when(i["time"]))) for i in items[:MILITARY_SHOWN]))


def _notice(t, n):
    if n["kind"] == "reset":
        text = "History was reset on %s. Older events may be missing and no changes are reported across that date." % when(n["time"])
    elif n["kind"] == "ioda_problem":
        text = ("IODA appears to have a measurement problem: %d countries changed in the same minute on %s. "
                "Those readings are left out." % (n["countries"], when(n["time"])))
    else:
        since = "since %s" % when(n["time"]) if n["time"] else "and has never been read successfully"
        text = "%s has not answered properly %s. What is shown from it may be out of date." % (n["source"], since)
    return t["notice"].substitute(text=e(text))


def _source(t, s):
    if not s["enabled"]:
        status = "Off: waiting for its key"
    elif s["stale"]:
        status = "⚠ Out of date: " + (s["error"] or "not answering")
    elif s["error"]:
        status = "⚠ Failed on the last try: " + s["error"]
    else:
        status = "✓ Working"
    newest = "none yet"
    if s["newest"]:
        newest = when(s["newest"], "date" if s["date_only"] else "minute")
    return t["source"].substitute(
        home=_link(s["home"]), label=e(s["label"]), status=e(status), note=e(s["note"]),
        checked=e(when(s["last_success"]) if s["last_success"] else "never"),
        newest=e(newest))


def page(data):
    t = blocks()
    long_running = ""
    if data["long_running"]:
        long_running = t["long_running"].substitute(body=_list(t, data["long_running"], ""))
    cloudflare_on = any(s["name"] == "cloudflare" and s["enabled"] for s in data["sources"])
    return t["page"].substitute(
        built_iso=e(data["built_at"]), built=e(when(data["built_at"])), stale_hours=int(data["page_stale_hours"]),
        notices="\n".join(_notice(t, n) for n in data["notices"]),
        reported=_list(t, data["events"], "Nothing reported in the last 7 days."),
        signals=_signals(t, data["signals"]), military=_military(t, data["military"]),
        long_running=long_running,
        sources="\n".join(_source(t, s) for s in data["sources"]),
        credit_cloudflare=' Outage records: Cloudflare Radar, <a href="https://creativecommons.org/licenses/by-nc/4.0/" '
                          'rel="noopener noreferrer">CC BY-NC 4.0</a>.' if cloudflare_on else "") + "\n"


def write(out_dir, data):
    text = page(data)
    for name in ("style.css", "app.js"):
        shutil.copyfile(os.path.join(WEB, name), os.path.join(out_dir, name))
    temporary = os.path.join(out_dir, "index.html.new")
    with open(temporary, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(temporary, os.path.join(out_dir, "index.html"))
