"""One run: read the memory, ask the sources, match, score, write."""
import datetime as dt
import json
import os

from . import filterlog, match, render, state as memory
from .net import FetchError, fetch as net_fetch
from .sources import ALL, SourceError
from .util import UTC, iso, parse_time

PAGE_STALE_HOURS = 2
RESET_NOTICE_DAYS = 7


class Context:
    def __init__(self, fetch, now, env, gdelt_files=None):
        self.fetch, self.now, self.env, self.gdelt_files = fetch, now, env, gdelt_files


def gather(ctx, saved, log):
    """Each source on its own. A failed one keeps its last good data."""
    for module in ALL:
        if not module.enabled(ctx.env):
            saved["sources"].pop(module.NAME, None)
            continue
        slot = saved["sources"].setdefault(module.NAME, {
            "data": {}, "last_success": None, "failing_since": None, "newest": None, "error": None})
        try:
            data = module.collect(ctx, slot["data"])
        except (FetchError, SourceError) as exc:
            error = str(exc)
        except Exception as exc:  # a changed format must not break the run
            error = "unexpected answer (%s)" % type(exc).__name__
        else:
            problem, newest = data.pop("problem", None), data.pop("newest", None) or slot["newest"]
            if problem is None:
                slot.update(data=data, last_success=iso(ctx.now), failing_since=None, newest=newest, error=None)
                log("%s: ok, %d records" % (module.NAME, len(data["records"])))
                continue
            slot.update(data=data, newest=newest)
            error = problem
        slot.update(error=error, failing_since=slot["failing_since"] or iso(ctx.now))
        log("%s: FAILED: %s" % (module.NAME, error))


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
        row["note"] = ""
        if row["enabled"] and slot and slot["last_success"] and hasattr(module, "note"):
            row["note"] = module.note(slot["data"], ctx.now)
        rows.append(row)
    return rows


def assemble(ctx, saved):
    reports, articles, bursts, documents, news = [], [], [], [], []
    for module in ALL:
        slot = saved["sources"].get(module.NAME)
        if not slot:
            continue
        records = slot["data"].get("records", [])
        if module.KIND == "policy":
            if slot["data"]:
                try:
                    documents += module.events(slot["data"], ctx.now)
                except Exception as exc:  # one source's bad record must not stop the page
                    slot["error"] = "records could not be shown (%s)" % type(exc).__name__
        else:
            {"outage": reports, "news": articles, "military": news}[module.KIND].extend(records)
        bursts += slot["data"].get("bursts", [])
    explained, signals, long_running = match.build(reports, articles, saved["news"], ctx.now)
    explained = match.best_first(explained + match.document_events(documents, ctx.now))
    events = explained + signals + long_running
    match.check_causes(events)
    saved["news"] = {r["id"]: e["related_news"] for e in events if e["related_news"] for r in e["reports"]}

    sources = source_status(ctx, saved)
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
    return {"built_at": iso(ctx.now), "page_stale_hours": PAGE_STALE_HOURS, "notices": notices,
            "events": explained, "signals": signals, "long_running": long_running,
            "military": match.military(news, ctx.now), "sources": sources}


def _pack(saved):
    """The memory as text, kept well under the size that will be read back."""
    while True:
        text = json.dumps(saved, ensure_ascii=False, separators=(",", ":"))
        news = saved["sources"].get("gdelt", {}).get("data", {}).get("records")
        if len(text.encode("utf-8")) <= memory.MAX_STATE // 2 or not news:
            return text
        del news[:len(news) // 2 + 1]  # oldest first


def _write(path, text):
    temporary = path + ".new"
    with open(temporary, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(temporary, path)


def run(out_dir, state_path, state_url=None, env=None, now=None, fetch=net_fetch, gdelt_files=None, log=print):
    now = now or dt.datetime.now(UTC).replace(microsecond=0)
    ctx = Context(fetch, now, env if env is not None else {}, gdelt_files)
    saved = memory.load(state_path, state_url, fetch, now, log)
    gather(ctx, saved, log)
    data = assemble(ctx, saved)
    ioda_slot = saved["sources"].get("ioda")
    if ioda_slot and not ioda_slot["error"]:  # old data must not look like a longer drop
        saved["filter_log"] = filterlog.update(saved["filter_log"], ioda_slot["data"].get("records", []),
                                               data, now, render.SIGNALS_SHOWN)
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
