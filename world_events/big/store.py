"""The days of headlines the rule needs, kept between runs in one file beside state.json.

It is not published: the outlets allow showing a headline with its link, not handing on a collection. So there is one
copy, in the Actions cache. No outlet in use lets its older pages be read by a program, so a lost file cannot be
filled again: the days before count as not read, and the count starts over.

Which days are known is written down apart from the headlines. A day counts for an outlet only when its feed was read
so often that nothing can have dropped out in between.
"""
import datetime as dt
import json
import os
import zlib

from . import feeds
from .. import net
from ..sources.common import parse_json
from ..util import UTC, clean, iso, parse_time

VERSION = 1
KEEP = 53               # days: 45 behind each of the 7 days that are listed, and today
SHOWN = 60              # days an entry's name is remembered
PER_DAY = 150           # headlines of one outlet on one day; the most seen in the study is 95
MAX_FILE = 4 * 1024 * 1024
MAX_TEXT = 24 * 1024 * 1024


def _day(value):
    try:
        return dt.date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


class Store:
    def __init__(self, now):
        self.now, self.saved_at, self.reset_on = now, None, None
        self.rows = {}      # (outlet, link) -> row
        self.spans = {}     # outlet -> [[from, to], ...], times without a hole between two feed readings
        self.feeds = {}     # outlet -> {"last_success", "error"}
        self.shown = {}     # entry id -> {"first", "last", "links"}

    # What was read

    def add(self, rows):
        """The newest wording counts. The day and the time stay those of the first reading."""
        first = self.first_day()
        count = {}
        for (outlet, _), r in self.rows.items():
            count[outlet, r["d"]] = count.get((outlet, r["d"]), 0) + 1
        for r in rows:
            old = self.rows.get((r["o"], r["u"]))
            if old:
                old["h"] = r["h"]
            elif r["d"] >= first and count.get((r["o"], r["d"]), 0) < PER_DAY:
                count[r["o"], r["d"]] = count.get((r["o"], r["d"]), 0) + 1
                self.rows[r["o"], r["u"]] = dict(r)

    def read_ok(self, outlet, reach):
        """The feed was read now and holds everything since `reach`."""
        spans = self.spans.setdefault(outlet, [])
        start, now = iso(min(reach, self.now)), iso(self.now)
        if spans and spans[-1][1] >= start:
            spans[-1][1] = max(now, spans[-1][1])
        else:
            spans.append([start, now])
        self.feeds[outlet] = {"last_success": now, "error": None}

    def read_failed(self, outlet, error):
        self.feeds[outlet] = {"last_success": self.feeds.get(outlet, {}).get("last_success"), "error": error}

    # What is known

    def first_day(self):
        return (self.now.date() - dt.timedelta(days=KEEP - 1)).isoformat()

    def days(self):
        """The days kept, oldest first, without today."""
        return [(self.now.date() - dt.timedelta(days=n)).isoformat() for n in range(KEEP - 1, 0, -1)]

    def unbroken(self, outlet, start, end):
        return any(a <= iso(start) and iso(end) <= b for a, b in self.spans.get(outlet, ()))

    def knows(self, outlet, day):
        start = dt.datetime.fromisoformat(day).replace(tzinfo=UTC)
        return self.unbroken(outlet, start, min(start + dt.timedelta(days=1), self.now))

    def well_read(self, outlets):
        """Past days on which more than half of the outlets are known. Only these are used to count words."""
        return [d for d in self.days() if sum(self.knows(o, d) for o in outlets) * 2 > len(outlets)]

    # The file

    def trim(self):
        first = self.first_day()
        self.rows = {k: r for k, r in self.rows.items() if r["d"] >= first}
        self.spans = {o: [s for s in v if s[1][:10] >= first][-200:] for o, v in self.spans.items()}
        old = iso(self.now - dt.timedelta(days=SHOWN))
        self.shown = {k: v for k, v in self.shown.items() if v["last"] >= old}

    def pack(self):
        self.trim()
        heads = {}
        for (outlet, _), r in sorted(self.rows.items(), key=lambda kv: (kv[1]["d"], kv[0])):
            heads.setdefault(outlet, []).append([r["d"], r["t"], r["h"], r["u"]])
        text = json.dumps({"version": VERSION, "saved_at": iso(self.now), "reset_on": self.reset_on, "heads": heads,
                           "spans": self.spans, "feeds": self.feeds, "shown": self.shown},
                          ensure_ascii=False, separators=(",", ":"))
        packer = zlib.compressobj(6, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
        return packer.compress(text.encode("utf-8")) + packer.flush()

    def save(self, path):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        raw = self.pack()
        with open(path + ".new", "wb") as f:
            f.write(raw)
        os.replace(path + ".new", path)
        return len(raw)


def _spans(value, now):
    out = []
    for a, b in value if isinstance(value, list) else ():
        a, b = parse_time(a), parse_time(b)
        if a and b and a <= b <= now + dt.timedelta(hours=1):
            out.append([iso(a), iso(b)])
    return sorted(out)


def parse(raw, now):
    """The store in these bytes. Raises when the file as a whole cannot be used; one bad line is only left out."""
    data = parse_json(net._gunzip(raw, MAX_TEXT))
    saved = parse_time(data["saved_at"])
    if data["version"] != VERSION or saved is None or saved > now + dt.timedelta(hours=1):
        raise ValueError("not a store this program can read")
    s = Store(now)
    s.saved_at = iso(saved)
    reset = parse_time(data.get("reset_on"))
    s.reset_on = iso(reset) if reset else None
    for name, rows in data["heads"].items():
        outlet, good = feeds.BY_NAME.get(name), []
        for line in rows if outlet and isinstance(rows, list) else ():
            try:
                day, t, text, link = line
            except (TypeError, ValueError):
                continue
            t = parse_time(t) if t else None
            got = feeds.row(outlet, text, link, t, _day(day)) if isinstance(text, str) and isinstance(link, str) else None
            if got:
                got["d"] = _day(day) or got["d"]
                got["t"] = iso(t) if t else ""
                good.append(got)
        s.add(good)
    for name in feeds.BY_NAME:
        s.spans[name] = _spans((data.get("spans") or {}).get(name), now)
        f = (data.get("feeds") or {}).get(name)
        if isinstance(f, dict):
            t = parse_time(f.get("last_success"))
            s.feeds[name] = {"last_success": iso(t) if t else None, "error": clean(f.get("error"), 200) or None}
    for key, value in (data.get("shown") or {}).items():
        first, last = parse_time(value["first"]), parse_time(value["last"])
        if first and last:
            s.shown[clean(key, 80)] = {"first": iso(first), "last": iso(last),
                                       "links": [u for u in value["links"] if isinstance(u, str)][:60]}
    return s


def load(path, now, log):
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ValueError("too large")
        return parse(raw, now)
    except FileNotFoundError:
        log("big: no store yet, starting one")
    except Exception as exc:  # whatever is in the file, the run goes on
        log("big: the store could not be used (%s), starting again" % type(exc).__name__)
    s = Store(now)
    s.reset_on = iso(now)
    return s
