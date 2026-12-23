"""Data to HTML. Markup lives in web/template.html; every value is escaped here."""
import hashlib
import html
import os
import re
import shutil
import string

from . import worldmap
from .match import CAUSE_LABELS, signal_rows
from .util import safe_url, when

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
SIGNALS_SHOWN = 10  # rows: one per country
SAME_SHOWN = 3
MILITARY_SHOWN = 10
FLAWS_SHOWN = 3
BASES = {"update": "post about internet service", "exploited_flaw": "exploited flaws", "advisory": "advisory changed level",
         "presidential": "presidential document", "congress": "bill status"}
CONFIDENCE = {
    "signal_only": ("Signal only", "", "A machine measured a drop. Nobody has said what it is."),
    "single_source": ("Single source", "sure_half", "One source has reported it."),
    "multiple_sources": ("Multiple sources", "sure_full",
                         "More than one source agrees that it happened. That is not agreement on why."),
}
KINDS = {"outage": "Internet outage", "update": "Internet service update", "exploited_flaw": "Software flaws", "advisory": "Travel advisory",
         "presidential": "Presidential document", "congress": "Bill in Congress"}
PIN_GAP = 40  # map units: markers of one alert or signal closer than this would overlap on a computer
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
    if event["kind"] == "update":
        return "Posted %s." % when(event["started"], event["time_precision"])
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


def _over(t, event):
    """For a reported outage: what was posted afterwards, or that no report of an end was seen."""
    out = [t["para"].substitute(text=e("NetBlocks posted again on %s:" % when(p["time"]))) + "\n" +
           t["cause_netblocks"].substitute(label=e("Later post"), who=e(p["said_by"]), quote=e(p["quote"]),
                                           link=_link(p["link"]))
           for p in event.get("later_posts", [])]
    if not event.get("ended"):
        if event.get("unchecked_since"):
            out.append(para_html(t, e("We could not check since %s." % when(event["unchecked_since"]))))
        elif event.get("no_report_allowed"):
            out.append(para_html(t, e("We have seen no report that it is over.")))
    return "\n".join(out)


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


def _id(prefix, event):
    """A page address for an event that stays the same between builds and holds no feed text."""
    return "%s-%s" % (prefix, hashlib.sha256(event["id"].encode("utf-8", "replace")).hexdigest()[:10])


def _sure(t, event):
    name, fill, _ = CONFIDENCE[event["confidence"]]
    return t["sure"].substitute(name=e(name), fill=t[fill].substitute() if fill else "")


def _news(t, event):
    if not event["related_news"]:
        return ""
    return t["news"].substitute(items="\n".join(
        t["news_item"].substitute(link=_link(a["link"], True), headline=e(a["headline"]),
                                  outlet=e(a["outlet"]), seen=e(when(a["seen"])))
        for a in event["related_news"]))


def _same(t, event, refs):
    """Links to the entries this one may be one and the same with."""
    known = [refs[i] for i in event.get("possibly_same", []) if i in refs]
    if not known:
        return ""
    links = ", ".join(t["same_link"].substitute(id=ident, name=e(name)) for ident, name in known[:SAME_SHOWN])
    if len(known) > SAME_SHOWN:
        links += " and %d more" % (len(known) - SAME_SHOWN)
    return t["same"].substitute(links=links)


def _rows(t, event, refs):
    """Where, when, the reason, how sure and who saw it: the same questions for every alert."""
    def row(name, value):
        return t["row"].substitute(name=e(name), value=value)

    def para(text):
        return t["para"].substitute(text=e(text))

    out = []
    if event["places"] or event["kind"] in ("outage", "update"):
        where = _where(event["places"])
        if event.get("narrower"):
            where = "Somewhere in %s. The post names a place we cannot put on the map; see its words." % where
        out.append(row("Where", para(where)))
    since = para(_when(event))
    if event.get("restored"):
        since += "\n" + t["restored"].substitute(link=_link(event["restored"]))
    out.append(row("Since when" if event["kind"] == "outage" else "When", since))
    over = _over(t, event)
    if over:
        out.append(row("Is it over?", over))
    if event.get("facts"):
        out.append(row("Details", "\n".join(para(f) for f in event["facts"])))
    cause, value = event["cause"], _cause(t, event)
    if value:
        if cause and cause["said_by"] == "NetBlocks" and "amid " in cause["quote"].casefold():
            value += t["note"].substitute(text=e(
                "“Amid” says what was going on at the time. It is not proof of the cause."))
        out.append(row(event["cause_label"], value))
    # Where no cause could be read, or the place is unsure, the reader gets the post's own words.
    said = event.get("said")
    if said and (not cause or event.get("narrower")):
        out.append(row(CAUSE_LABELS["update"], t["cause_netblocks"].substitute(
            label=e(CAUSE_LABELS["update"]), who=e(said["said_by"]), quote=e(said["quote"]),
            link=_link(said["link"]))))
    out.append(row("How sure", para_html(t, _sure(t, event)) +
                   t["note"].substitute(text=e(CONFIDENCE[event["confidence"]][2]))))
    reports = event["reports"]
    shown = [_report(t, r) for r in reports[:8]]
    if len(reports) > 8:
        shown.append("<li>%d more measurements are in data.json.</li>" % (len(reports) - 8))
    same = _same(t, event, refs)
    if same:
        out.append(row("Possibly the same event", same))
    out.append(row("Seen by", "<ul>\n%s\n</ul>" % "\n".join(shown)))
    return "\n".join(out)


def para_html(t, markup):
    """A paragraph around markup that is already safe."""
    return t["para"].substitute(text=markup)


def _alert_events(data):
    """Everything a person or an agency reported, whether or not a reason was given."""
    return data["events"] + [ev for ev in data["long_running"] if ev.get("confidence") != "signal_only"]


def _old_drops(data):
    return [ev for ev in data["long_running"] if ev.get("confidence") == "signal_only"]


def _signal_groups(data):
    shown = signal_rows(data["signals"])[:SIGNALS_SHOWN]
    return [("Still going when last checked", [r for r in shown if any(ev["open"] for ev in r)]),
            ("Already over", [r for r in shown if not any(ev["open"] for ev in r)]),
            ("Still going for more than a week", signal_rows(_old_drops(data)))]


def _refs(data):
    """Event id to (where it is on the page, what it is called there)."""
    refs = {ev["id"]: (_id("e", ev), "Alert %d" % n) for n, ev in enumerate(_alert_events(data), 1)}
    count = 0
    for _, group in _signal_groups(data):
        for row in group:
            for ev in row:
                refs[ev["id"]] = (_id("s", row[0]), "Signal %s" % _letter(count))
            count += 1
    return refs


def _alerts(t, data, refs):
    """The list, and one full account for each entry in it."""
    events = _alert_events(data)
    if not events:
        empty = t["empty"].substitute(text="Nothing reported in the last 7 days.")
        return empty, "", []
    fresh, old, sheets, pinned = [], [], [], []
    for number, event in enumerate(events, 1):
        ident = _id("e", event)
        item = t["item"].substitute(id=ident, number=number, title=e(event["title"]), when=e(_when(event)),
                                    sure=_sure(t, event))
        (fresh if number <= len(data["events"]) else old).append(item)
        sheets.append(t["sheet"].substitute(
            id=ident, number=number, count=len(events), kind=e(KINDS[event["kind"]]), title=e(event["title"]),
            rows=_rows(t, event, refs), news=_news(t, event), why=e(_why(event))))
        pinned.append((ident, str(number), event, event["places"]))
    listing = t["items"].substitute(items="\n".join(fresh)) if fresh else t["empty"].substitute(
        text="Nothing reported in the last 7 days.")
    if old:
        listing += "\n" + t["more_items"].substitute(items="\n".join(old))
    return listing, "\n".join(sheets), pinned


def _letter(n):
    return chr(ord("a") + n) if n < 26 else _letter(n // 26 - 1) + _letter(n % 26)


def _signals(t, data, refs):
    rows = signal_rows(data["signals"])
    groups = _signal_groups(data)
    out, pinned, count = [], [], 0
    for heading, group in groups:
        items = []
        for row in group:
            event, letter = row[0], _letter(count)
            count += 1
            ident = _id("s", event)
            items.append(t["signal"].substitute(
                id=ident, letter=letter, title=e(event["title"]), when=e(_when(event)), cause=_cause(t, event),
                sure=_sure(t, event), rows=_rows(t, event, refs), news=_news(t, event), why=e(_why(event)),
                more=_more(t, row)))
            places = []
            for ev in row:
                places += [p for p in ev["places"] if p not in places]
            pinned.append((ident, letter, event, places))
        if items:
            out.append(t["sig_group"].substitute(heading=e(heading), items="\n".join(items)))
    if not out:
        out.append(t["empty"].substitute(text="No unexplained signals right now."))
    if len(rows) > SIGNALS_SHOWN:
        out.append(t["empty"].substitute(text=e(
            "%d more countries with lower-scored signals are not shown here; they are in data.json."
            % (len(rows) - SIGNALS_SHOWN))))
    return "\n".join(out), pinned


def _place_name(place, narrower=False):
    if place.get("region"):
        return place["name"]
    why = "the post names a place we cannot mark" if narrower else "the country; no closer place is given"
    return "%s (%s)" % (place["name"], why)


def _listed(numbers):
    return numbers[0] if len(numbers) == 1 else "%s and %s" % (", ".join(numbers[:-1]), numbers[-1])


def _merged(known):
    """(name, (x, y)) to (x, y, names): places whose markers would overlap share one at their middle."""
    groups = [[(name, at)] for name, at in known]

    def middle(group):
        return tuple(sum(at[axis] for _, at in group) / len(group) for axis in (0, 1))

    while True:
        close = []
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                (a, b), (c, d) = middle(groups[i]), middle(groups[j])
                apart = (a - c) ** 2 + (b - d) ** 2
                if apart < PIN_GAP ** 2:
                    close.append((apart, i, j))
        if not close:
            return [middle(g) + ([name for name, _ in g],) for g in groups]
        _, i, j = min(close)
        groups[i] += groups.pop(j)


def _map(t, alerts, signals):
    """Markers for known places only, and the same places in words."""
    markers, words, nowhere = [], [], []
    for pinned, is_signal in ((alerts, False), (signals, True)):
        kind = "Signal" if is_signal else "Alert"
        for ident, mark, event, places in pinned:
            if not places:
                nowhere.append(mark)
                continue
            names, known = [], []
            for place in places:
                at = worldmap.point(place)
                if not at:
                    names.append(_place_name(place, event.get("narrower")) + " (position not known, so not marked)")
                    continue
                names.append(_place_name(place, event.get("narrower")))
                known.append((place["name"], worldmap.xy(*at)))
            for x, y, here in _merged(known):
                markers.append((x, y, ident, mark, is_signal, "%s %s: %s, %s" % (
                    kind, mark, ", ".join(here), event["title"])))
            words.append(t["place"].substitute(sig=" sig" if is_signal else "", mark=mark, id=ident, kind=kind,
                                               names=e("; ".join(names))))
    halves = []
    land = _land()
    for index, (west, east, label) in enumerate(worldmap.HALVES):
        x0, width = worldmap.left(west), worldmap.left(east) - worldmap.left(west)
        pins = []
        # Signals first, so that an alert is drawn on top of them.
        for x, y, ident, mark, is_signal, name in sorted(markers, key=lambda m: not m[4]):
            if x0 <= x < x0 + width or (index == 1 and x >= x0 + width):
                pins.append(t["pin"].substitute(
                    id=ident, mark=mark, label=e(name), x="%.2f" % ((x - x0) / width * 100),
                    y="%.2f" % (y / worldmap.HEIGHT * 100),
                    shape=t["circle" if is_signal else "square"].substitute()))
        halves.append(t["half"].substitute(
            side="west" if index == 0 else "east", box="%.1f 0 %.1f %d" % (x0, width, worldmap.HEIGHT),
            label=e(label), pins="\n".join(pins),
            land=(t["land"].substitute(d=e(land)) if index == 0 else "") + t["use"].substitute()))
    notes = []
    if nowhere:
        alert_marks = [m for m in nowhere if m.isdigit()]
        if alert_marks:
            one = len(alert_marks) == 1
            notes.append("%s %s %s no place, so %s not on the map." % (
                "Alert" if one else "Alerts", _listed(alert_marks), "has" if one else "have",
                "it is" if one else "they are"))
    return t["map"].substitute(
        halves="\n".join(halves),
        places=t["places"].substitute(items="\n".join(words)) if words else t["empty"].substitute(
            text="No alert or signal has a place to show."),
        notes="\n".join(t["note"].substitute(text=e(n)) for n in notes))


def _land():
    with open(os.path.join(WEB, "land.txt"), encoding="ascii") as f:
        return f.read().strip()


def _summary(data):
    updates = data.get("updates", {}).get("count", 0)
    alerts = len(_alert_events(data)) - updates
    drops = data["signals"] + _old_drops(data)
    first = "%d alert%s." % (alerts, "" if alerts == 1 else "s") if alerts else ""
    if updates:
        # Never "No alerts." while a post that could not be sorted is listed.
        first += " NetBlocks %sposted %d update%s that could not be sorted." % (
            "also " if alerts else "", updates, "" if updates == 1 else "s")
    first = first.strip() or "No alerts."
    if not drops:
        return first + " No unexplained signals."
    countries = len({ev["places"][0]["country"] for ev in drops})
    going = sum(1 for ev in drops if ev["open"])
    return "%s %d measured drop%s in %d %s %s no explanation; %s still going at the last check." % (
        first, len(drops), "" if len(drops) == 1 else "s", countries,
        "country" if countries == 1 else "countries", "has" if len(drops) == 1 else "have",
        "none was" if not going else "%d %s" % (going, "was" if going == 1 else "were"))


def _military(t, items):
    if not items:
        return t["empty"].substitute(text="No military news read in the last 7 days.")
    def listed(found):
        return t["military"].substitute(items="\n".join(
            t["military_item"].substitute(link=_link(i["link"]), headline=e(i["headline"]), outlet=e(i["outlet"]),
                                          time=e(when(i["time"]))) for i in found))

    kept = [i for i in items if not i["community"]][:MILITARY_SHOWN]
    out = listed(kept) if kept else ""
    left = [i for i in items if i["community"]]
    if left:
        heading = "%d community item%s left out" % (len(left), "" if len(left) == 1 else "s")
        out += "\n" + t["community"].substitute(
            heading=e(heading), them="it" if len(left) == 1 else "them", list=listed(left))
    return out.strip()


def _warnings(t, data):
    """What the reader should not miss: nothing answered, or a source out of date."""
    asked = [s for s in data["sources"] if s["enabled"]]
    if asked and all(s["error"] for s in asked):
        return [t["warn"].substitute(subject="No source answered", text=e(
            "on the last try: %s. Things may be missing." % ", ".join(s["label"] for s in asked)))]
    out = []
    for n in data["notices"]:
        if n["kind"] == "stale":
            since = ("since %s" % when(n["time"]).split(" (")[0]) if n["time"] else "and never read successfully"
            out.append(t["warn"].substitute(subject=e(n["source"]), text=e("is out of date %s." % since)))
    return out


def _notes(t, notices):
    """What the reader cannot act on. It is kept with the sources."""
    out = []
    for n in notices:
        if n["kind"] == "reset":
            out.append(t["data_note"].substitute(subject="History", text=e(
                "was reset on %s. Older events may be missing and no changes are reported across that date."
                % when(n["time"]))))
        elif n["kind"] == "ioda_problem":
            out.append(t["data_note"].substitute(subject="IODA", text=e(
                "appears to have had a measurement problem: %d countries changed in the same minute on %s. "
                "Those readings are left out." % (n["countries"], when(n["time"])))))
    return out


def _source(t, s):
    if not s["enabled"]:
        state, status = "off", "– Off: waiting for its key"
    elif s["stale"]:
        state, status = "stale", "⚠ Out of date: " + (s["error"] or "not answering")
    elif s["error"]:
        state, status = "failed", "⚠ Failed on the last try: " + s["error"]
    else:
        state, status = "ok", "✓ Working"
    newest = "none yet"
    if s["newest"]:
        newest = when(s["newest"], "date" if s["date_only"] else "minute")
    return t["source"].substitute(
        state=state, home=_link(s["home"]), label=e(s["label"]), status=e(status), note=e(s["note"]),
        checked=e(when(s["last_success"]) if s["last_success"] else "never"),
        newest=e(newest))


def check(event):
    """Raises when this event could not be written out. Nothing is kept."""
    t = blocks()
    _when(event)
    _cause(t, event)
    _rows(t, event, {})
    _news(t, event)
    _why(event)
    if event["confidence"] == "signal_only":
        event["places"][0]["country"]  # signals are listed by country
    for place in event["places"]:
        _place_name(place)
        at = worldmap.point(place)
        if at:
            worldmap.xy(*at)
    "%s %s" % (event["title"], event["score"]["total"])
    event["title"].encode("utf-8")


def page(data):
    t = blocks()
    refs = _refs(data)
    listing, sheets, alert_pins = _alerts(t, data, refs)
    signals, signal_pins = _signals(t, data, refs)
    warnings, notes = _warnings(t, data), _notes(t, data["notices"])
    pointer = t["pointer"].substitute(count=len(notes), notes="note" if len(notes) == 1 else "notes") if notes else ""
    cloudflare_on = any(s["name"] == "cloudflare" and s["enabled"] for s in data["sources"])
    return t["page"].substitute(
        built_iso=e(data["built_at"]), built=e(when(data["built_at"])), stale_hours=int(data["page_stale_hours"]),
        warn_box="data-warn" if warnings else "hidden", warnings="\n".join(warnings), pointer=pointer,
        notes="\n".join(notes), summary=e(_summary(data)),
        listing=listing, sheets=sheets, signals=signals, map=_map(t, alert_pins, signal_pins),
        military=_military(t, data["military"]),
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
