"""One run: read the memory, ask the sources, match, score, write."""
import datetime as dt
import json
import os
import re
import threading
import time

from . import big, facts, filterlog, guess, match, render, state as memory, threads
from .net import TIMEOUT, FetchError, fetch as net_fetch
from .sources import ALL, SourceError, common, netblocks, said
from .util import UTC, iso, parse_time

PAGE_STALE_HOURS = 2
RESET_NOTICE_DAYS = 7
SOURCE_SECONDS = 60  # all requests of one source together


class Context:
    def __init__(self, fetch, now, env, gdelt_files=None):
        self.fetch, self.now, self.env, self.gdelt_files = fetch, now, env, gdelt_files


def _within(fetch, seconds):
    """fetch that never takes a source past its time budget, whatever the server does.

    Each request runs on its own thread, so a lookup or a trickling answer that
    ignores the socket timeout is left behind. The thread dies with the run.
    """
    end = time.monotonic() + seconds

    def limited(url, **kw):
        left = end - time.monotonic()
        if left <= 0:
            raise FetchError("time budget of %d seconds used up" % seconds, timed_out=True)
        kw.update(timeout=min(kw.get("timeout", TIMEOUT), left), deadline=end)
        got = []

        def ask():
            try:
                got.append((True, fetch(url, **kw)))
            except BaseException as exc:  # handed to the caller below
                got.append((False, exc))

        worker = threading.Thread(target=ask, daemon=True)
        worker.start()
        worker.join(left + 0.5)
        if not got:
            raise FetchError("no answer within the time budget of %d seconds" % seconds, timed_out=True)
        ok, value = got[0]
        if ok:
            return value
        raise value

    return limited


def gather(ctx, saved, log):
    """Each source on its own. A failed one keeps its last good data."""
    for module in ALL:
        if not module.enabled(ctx.env):
            saved["sources"].pop(module.NAME, None)
            continue
        slot = saved["sources"].setdefault(module.NAME, {
            "data": {}, "last_success": None, "failing_since": None, "newest": None, "error": None})
        detail = ""
        try:
            limited = Context(_within(ctx.fetch, SOURCE_SECONDS), ctx.now, ctx.env, ctx.gdelt_files)
            data = module.collect(limited, slot["data"])
            count = len(data["records"])
        except (FetchError, SourceError) as exc:
            error = str(exc)
        except Exception as exc:  # a changed format must not break the run
            error = "unexpected answer (%s)" % type(exc).__name__
        else:
            problem, newest = data.pop("problem", None), data.pop("newest", None) or slot["newest"]
            detail = data.pop("detail", None)
            detail = " (%s)" % detail if detail else ""
            if problem is None:
                slot.update(data=data, last_success=iso(ctx.now), failing_since=None, newest=newest, error=None)
                log("%s: ok, %d records%s" % (module.NAME, count, detail))
                continue
            slot.update(data=data, newest=newest)
            error = problem
        slot.update(error=error, failing_since=slot["failing_since"] or iso(ctx.now))
        log("%s: FAILED: %s%s" % (module.NAME, error, detail))


def source_status(ctx, saved):
    rows = []
    for module in ALL:
        row = {"name": module.NAME, "label": module.LABEL, "home": module.HOME, "stale_hours": module.STALE_HOURS,
               "enabled": module.enabled(ctx.env), "last_success": None, "newest": None, "error": None, "stale": False}
        slot = saved["sources"].get(module.NAME)
        if row["enabled"] and slot:
            row.update(last_success=slot["last_success"], newest=slot["newest"], error=slot["error"])
            since = parse_time(slot["last_success"] or slot["failing_since"])
            row["stale"] = bool(slot["error"] and since and
                                ctx.now - since > dt.timedelta(hours=module.STALE_HOURS))
        row["date_only"] = getattr(module, "DATE_ONLY", False)
        row["partial"] = bool(row["enabled"] and slot and slot["data"].get("unread"))
        row["note"] = ""
        if row["enabled"] and slot and slot["last_success"] and hasattr(module, "note"):
            try:
                row["note"] = module.note(slot["data"], ctx.now)
            except Exception:  # a note is never worth the page
                row["note"] = ""
        rows.append(row)
    return rows


def _match(reports, articles, news, now, saved, log):
    """match.build over every source; if one source's records break it, the others are still shown."""
    try:
        return match.build(reports, articles, news, now)
    except Exception as exc:
        log("matching: FAILED (%s), trying one source at a time" % type(exc).__name__)
    good = []
    for name in sorted({str(r.get("source")) for r in reports}):
        mine = [r for r in reports if str(r.get("source")) == name]
        try:
            match.build(good + mine, [], {}, now)
            good += mine
        except Exception as exc:
            if name in saved["sources"]:
                saved["sources"][name]["error"] = "records could not be shown (%s)" % type(exc).__name__
    try:
        return match.build(good, articles, news, now)
    except Exception:  # then it is the news headlines
        return match.build(good, [], {}, now)


def _showable(events, log):
    """An event that cannot be written out, or has a cause without its source, is left off the page."""
    out = []
    for event in events:
        try:
            match.check_causes([event])
            render.check(event)
        except Exception as exc:
            log("page: one %s entry left out (%s)" % (event.get("kind"), type(exc).__name__))
            continue
        out.append(event)
    return out


def _attribute(events, military):
    """Every item gets its own link to the original, the publisher's name and a time, so a topic can list all it holds."""
    for event in events:
        for r in event["reports"]:
            r.update(publisher=match.LABELS[r["source"]], time=r["start"])
        # The entry itself links where its title comes from.
        first = next((r for r in event["reports"] if r["source"] == "netblocks"), event["reports"][0])
        event.update(link=first["link"], publisher=first["publisher"], time=event["started"])
        for flaw in event.get("flaws", []):
            # The maker's own page when CISA's notes give one, else CISA's catalog.
            maker = flaw["maker_link"]
            flaw.update(link=maker or flaw["link"], publisher=flaw["maker"] if maker else "CISA",
                        time=flaw["added"] + "T00:00:00Z")
        for article in event["related_news"]:
            article.update(publisher=article["outlet"], time=article["seen"])
    for item in military:
        item["publisher"] = item["outlet"]
    return military


def _over(events, slot):
    """What may be said about whether a reported outage is over."""
    since = (slot.get("last_success") or slot.get("failing_since")) if slot.get("error") else None
    for event in events:
        if "later_posts" in event:
            # "No report that it is over" only when nothing was posted since and NetBlocks was just read.
            event.update(unchecked_since=since,
                         no_report_allowed=not (event["later_posts"] or event["ended"] or slot.get("error"))
                         and bool(slot.get("last_success")))


def _headline_key(title):
    """A headline without what differs between two releases about one thing: case, marks and small words."""
    text = re.sub(r"\bmore than\b", "over", title.lower().replace("u.s.", "us"))
    return tuple(w_ for w_ in re.findall(r"[a-z0-9$]+", text) if w_ not in ("a", "an", "the"))


def _once(statements):
    """One entry for one publisher's same headline on the same day; the other pages stay as extra links."""
    kept = {}
    # The department's own page first, before a district office's.
    for r in sorted(statements, key=lambda r: "/opa/" not in r["link"]):
        key = (r["who"], r["time"][:10], _headline_key(r["headline"]))
        if key in kept:
            kept[key].setdefault("also", []).append(r["link"])
        else:
            kept[key] = dict(r)
    return sorted(kept.values(), key=lambda r: (r["time"], r["link"]), reverse=True)


def _usru(ctx, saved, events, sources, log):
    """What governments, courts and companies have said, and our own guess on each alert."""
    by_name = {s["name"]: s for s in sources}
    statements, unread, warned = [], [], []
    cutoff = iso(ctx.now - dt.timedelta(days=said.KEEP_DAYS))
    for module in ALL:
        if module.KIND != "statement" or not module.enabled(ctx.env):
            continue
        status = by_name[module.NAME]
        records = (saved["sources"].get(module.NAME) or {}).get("data", {}).get("records", [])
        if status["error"] or not status["last_success"]:
            unread.append({"name": module.NAME, "label": module.LABEL, "since": status["last_success"],
                           "side": module.SIDE})
        if module.NAME == "cisaadv":
            warned = records
        statements += [dict(r, who=module.LABEL, side=module.SIDE, date_only=getattr(module, "DATE_ONLY", False))
                       for r in records if r["time"] >= cutoff]
    statements.sort(key=lambda r: (r["time"], r["link"]), reverse=True)
    statements = _once(statements)
    guesses = {}
    try:
        guesses, names = guess.make(events, warned, [r for r in statements if r["side"] == "company"],
                                    guess.confirmed(log))
        guess.maybe(events, guesses, statements)
        guess.record(saved["guesses"], guesses, names, ctx.now)
    except Exception as exc:  # a guess is never worth the page
        log("guess: not made (%s)" % type(exc).__name__)
    return {"statements": statements, "unread": unread, "made": guess.made(saved["guesses"]),
            "tally": guess.tally(saved["guesses"]), "cases": guess.cases(), "threads": threads.load()}, guesses


def assemble(ctx, saved, log=print):
    reports, articles, bursts, documents, news, posts = [], [], [], [], [], []
    for module in ALL:
        slot = saved["sources"].get(module.NAME)
        if not slot:
            continue
        try:
            records = list(slot["data"].get("records", []))
            if module.KIND == "outage":
                records = [c for c in map(common.clean_report, records) if c]
            if module.NAME == netblocks.NAME:
                posts = netblocks.clean_mentions(slot["data"])
            noisy = [b for b in slot["data"].get("bursts", []) if parse_time(b["time"]) and b["countries"] > 0]
            if module.KIND == "statement":
                continue
            if module.KIND == "policy":
                if slot["data"]:
                    documents += match.document_events(module.events(slot["data"], ctx.now), ctx.now)
            else:
                {"outage": reports, "news": articles, "military": news}[module.KIND].extend(records)
            bursts += noisy
        except Exception as exc:  # one source's bad record must not stop the page
            slot["error"] = "records could not be shown (%s)" % type(exc).__name__
    explained, signals, long_running = _match(reports, articles, saved["news"], ctx.now, saved, log)
    explained = _showable(match.best_first(explained + documents), log)
    signals, long_running = _showable(signals, log), _showable(long_running, log)
    attached = match.attach_later(explained + long_running, posts)
    # A post shown under an outage is not listed or counted a second time.
    explained = [e for e in explained if not (e["kind"] == "update" and e["reports"][0]["link"] in attached)]
    events = explained + signals + long_running
    # NetBlocks posts that could not be sorted: whatever shows a count of outages must show this one too.
    updates = sum(1 for e in explained if e["kind"] == "update")
    saved["news"] = {r["id"]: e["related_news"] for e in events if e["related_news"] for r in e["reports"]}

    sources = source_status(ctx, saved)
    _over(explained + long_running, saved["sources"].get(netblocks.NAME) or {})
    notices = []
    reset = parse_time(saved["reset_on"])
    if reset and ctx.now - reset < dt.timedelta(days=RESET_NOTICE_DAYS):
        notices.append({"kind": "reset", "time": saved["reset_on"]})
    recent = [b for b in bursts if ctx.now - parse_time(b["time"]) < dt.timedelta(hours=48)]
    if recent:
        worst = max(recent, key=lambda b: b["countries"])
        latest = max((b["time"] for b in recent), key=parse_time)
        notices.append({"kind": "ioda_problem", "time": latest, "countries": worst["countries"]})
    for s in sources:
        if s["stale"]:
            notices.append({"kind": "stale", "source": s["label"], "time": s["last_success"]})
    # Counts and dates a layout needs as their own values.
    dips = signals + [e for e in long_running if e["confidence"] == "signal_only"]
    travel = saved["sources"].get("advisories", {}).get("data", {})
    military = _attribute(events, match.military(news, ctx.now))
    usru, guesses = _usru(ctx, saved, events, sources, log)
    return {"guesses": guesses, "usru": usru, "updates": {"count": updates}, "dips": {"count": len(dips), "countries": len({e["places"][0]["country"] for e in dips}),
                     "open": sum(1 for e in dips if e["open"])},
            "advisories": {"since": travel.get("since"), "checked": travel.get("checked")},
            "built_at": iso(ctx.now), "page_stale_hours": PAGE_STALE_HOURS, "notices": notices,
            "events": explained, "signals": signals, "long_running": long_running,
            "military": military, "sources": sources}


def _pack(saved):
    """The memory as text, kept well under the size that will be read back."""
    while True:
        text = json.dumps(saved, ensure_ascii=False, separators=(",", ":"))
        if len(text.encode("utf-8", "replace")) <= memory.MAX_STATE // 2:
            return text
        # Oldest first: the news, then the log of the filter, then guesses that never got an answer.
        news = saved["sources"].get("gdelt", {}).get("data", {}).get("records")
        log, guesses = saved["filter_log"], saved["guesses"]
        spare = sorted((k for k, v in guesses.items() if "o" not in v), key=lambda k: guesses[k]["f"][0])
        if news:
            del news[:len(news) // 2 + 1]
        elif log:
            for key in sorted(log, key=lambda k: log[k]["last_seen"])[:len(log) // 2 + 1]:
                del log[key]
        elif spare:
            for key in spare[:len(spare) // 4 + 1]:
                del guesses[key]
        else:
            return text


def _write(path, text):
    temporary = path + ".new"
    with open(temporary, "w", encoding="utf-8", errors="replace") as f:
        f.write(text)
    os.replace(temporary, path)


def run(out_dir, state_path, state_url=None, env=None, now=None, fetch=net_fetch, gdelt_files=None, log=print):
    now = now or dt.datetime.now(UTC).replace(microsecond=0)
    ctx = Context(fetch, now, env if env is not None else {}, gdelt_files)
    saved = memory.load(state_path, state_url, fetch, now, log)
    gather(ctx, saved, log)
    data = assemble(ctx, saved, log)
    facts.run(ctx.fetch, now, saved["facts"], data, _within, log)
    if big.ON or big.LISTED:  # large events: the rule and its feeds, or only the listed entries
        try:
            from .big import run as big_run
            big_run.add(data, saved["guesses"], big_run.update((os.path.dirname(state_path) or ".") if state_path else None,
                                                               now, fetch, log) if big.ON
                        else big_run.only_listed(now, log), now, log)
        except Exception as exc:
            log("big: left out (%s)" % type(exc).__name__)
    ioda_slot = saved["sources"].get("ioda")
    if ioda_slot and not ioda_slot["error"]:  # old data must not look like a longer drop
        try:
            saved["filter_log"] = filterlog.update(dict(saved["filter_log"]), ioda_slot["data"].get("records", []),
                                                   data, now)
        except Exception as exc:  # a record for later review is never worth the page
            log("filter log: not updated (%s)" % type(exc).__name__)
    saved["saved_at"] = iso(now)
    state_text = _pack(saved)

    os.makedirs(out_dir, exist_ok=True)
    render.write(out_dir, data)
    _write(os.path.join(out_dir, "data.json"), json.dumps(data, ensure_ascii=False, indent=1))
    _write(os.path.join(out_dir, "state.json"), state_text)
    _write(os.path.join(out_dir, "filter-log.json"), json.dumps(saved["filter_log"], ensure_ascii=False, indent=1))
    if state_path:
        os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
        _write(state_path, state_text)
    log("page: %d reported, %d signals, %d long-running" %
        (len(data["events"]), len(data["signals"]), len(data["long_running"])))
    return data
