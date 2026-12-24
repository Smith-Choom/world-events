"""GDELT's raw 15-minute GKG files. Headlines and links only, used for "possibly related".

Only articles that are about power, internet, telecom or cyber by both GDELT's
topic tag and their headline are remembered.
"""
import collections
import datetime as dt
import html
import io
import re
import zipfile

from . import SourceError
from ..net import FetchError
from ..places import FIPS
from ..refusing import refuses
from ..util import UTC, clean, iso, parse_time, safe_url

NAME, LABEL, KIND, STALE_HOURS = "gdelt", "GDELT", "news", 3
HOME = "https://www.gdeltproject.org/"
BASE = "https://data.gdeltproject.org/gdeltv2/"
# The files themselves come from the same store's direct address. On the named address a
# "not found" may be kept by a shared cache for an hour; here it is marked not to be kept.
FILES = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/"
FILES_PER_RUN = 8      # two hours of catching up at most
FIRST_RUN_FILES = 4
KEEP_HOURS = 72
MAX_ARTICLES = 4000
MAX_PLACES = 60        # per article, most mentioned first
MAX_FILE = 25 * 1024 * 1024
MAX_UNZIPPED = 120 * 1024 * 1024
MAX_EXTRAS = 50000     # the longest real one seen was 18,111 characters
OLD_HOURS = 2          # a new file is due every 15 minutes
STEPS_BACK = 2         # how far behind the listed file the last one read may be

_THEME = re.compile(r"POWER_OUTAGE|WITHOUT_POWER|POWER_BLACKOUT|INTERNET|TELECOM|CYBER_ATTACK|BLACKOUT")
_HEADLINE = re.compile(r"\b(internet|outages?|blackouts?|offline|power (?:cuts?|outages?|failures?|grid)|"
                       r"without (?:power|electricity)|los[et] power|electricity|connectivity|telecoms?|"
                       r"cyber[- ]?attacks?|hack\w*|knocks? out|knocked out)\b", re.I)


def enabled(env):
    return True


def _page_title(extras):
    """Found by plain search: a pattern takes minutes over a field full of unclosed tags."""
    extras = extras[:MAX_EXTRAS]
    start = extras.find("<PAGE_TITLE>")
    end = extras.find("</PAGE_TITLE>", start + 12) if start >= 0 else -1
    return extras[start + 12:end] if end >= 0 else ""


def article(row):
    """One GKG line to a remembered article, or None."""
    if len(row) < 27 or row[2] != "1" or not _THEME.search(row[8]):
        return None
    title = clean(html.unescape(_page_title(row[26])), 200)
    url = safe_url(row[4], allow_http=True)
    if not url or refuses(url) or not _HEADLINE.search(title):
        return None
    counts, where = collections.Counter(), collections.defaultdict(collections.Counter)
    for item in (row[10] or row[9]).split(";"):
        f = item.split("#")
        if len(f) < 5 or f[2] not in FIPS:
            continue
        cc = FIPS[f[2]]
        counts[cc] += 1
        parts = [p.strip() for p in f[1].split(",")]
        if f[0] != "1":
            where[cc].update(clean(p, 60) for p in parts[:-1] if p)
            # For US states GDELT's code is "US" plus the postal letters.
            if cc == "US" and len(f[3]) == 4:
                where[cc][f[3]] += 1
    ranked = counts.most_common(2)
    if not ranked or (len(ranked) > 1 and ranked[0][1] == ranked[1][1]):
        return None
    try:
        seen = dt.datetime.strptime(row[1], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None
    top = ranked[0][0]
    return {"seen": iso(seen), "link": url, "outlet": clean(row[3], 60), "headline": title,
            "country": top, "places": [p for p, _ in where[top].most_common(MAX_PLACES)]}


def read_file(body):
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            info = z.infolist()[0]
            if info.file_size > MAX_UNZIPPED:
                raise SourceError("file too large")
            with z.open(info) as member:
                text = io.TextIOWrapper(member, encoding="utf-8", errors="replace", newline="\n")
                lines, found = 0, []
                for line in text:
                    lines += 1
                    row = line.rstrip("\n").split("\t")
                    a = article(row)
                    if a:
                        found.append(a)
    except (zipfile.BadZipFile, IndexError, OSError, EOFError, ValueError, NotImplementedError, RuntimeError):
        raise SourceError("file is not a readable zip")
    except Exception as exc:  # zlib.error and friends
        if isinstance(exc, SourceError):
            raise
        raise SourceError("file is damaged")
    if not lines:
        raise SourceError("file is empty")
    return found


def _stamp(t):
    return t.strftime("%Y%m%d%H%M%S") + ".gkg.csv.zip"


def _short(t):
    return t.strftime("%m-%d %H:%MZ")


def note(data, now):
    lost = len(data.get("missed", []))
    return "%d news file%s of the last three days could not be read." % (lost, "" if lost == 1 else "s") if lost else ""


def collect(ctx, previous):
    listing = ctx.fetch(BASE + "lastupdate.txt")[1].decode("ascii", "replace")
    found = re.search(r"/(\d{14})\.gkg\.csv\.zip", listing)
    if not found:
        raise SourceError("file list has no GKG entry")
    try:
        latest = dt.datetime.strptime(found.group(1), "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        raise SourceError("file list has a bad time")
    done = parse_time(previous.get("through"))
    limit = ctx.gdelt_files or (FILES_PER_RUN if done else FIRST_RUN_FILES)
    wanted = [latest - dt.timedelta(minutes=15 * i) for i in range(limit)]
    wanted = sorted(t for t in wanted if done is None or t > done or ctx.gdelt_files)

    fresh, read, failed, through, unread = [], [], None, done, []
    absent, other = [], None  # listed but answered 404; any failure of another kind
    for t in wanted:
        try:
            fresh += read_file(ctx.fetch(FILES + _stamp(t), max_bytes=MAX_FILE)[1])
            read.append(t)
            if not unread:  # stops before a gap, so the next run asks again
                through = max(through or t, t)
        except (FetchError, SourceError) as exc:
            failed = exc
            unread.append(t)
            if getattr(exc, "status", None) == 404:
                age = getattr(exc, "age", None)
                absent.append(_short(t) + (" (that answer was %d s old)" % age if age is not None else ""))
            else:
                other = exc
            if getattr(exc, "timed_out", False):
                unread += [later for later in wanted if later > t]
                break
    # The file list can run ahead of the files. A 404 is then no fault while a file at most
    # STEPS_BACK earlier has been read, now or before; the missing one is asked for next run.
    recent = latest - dt.timedelta(minutes=15 * STEPS_BACK)
    held = max(read + ([done] if done else []), default=None)
    if wanted and not read and (other or held is None or held < recent):
        raise SourceError("%s (not read: %s)" % (failed, ", ".join(absent or map(_short, unread))))

    # A file that failed and has now left the two-hour window is gone for good: say so.
    oldest = latest - dt.timedelta(minutes=15 * (limit - 1))
    keep = ctx.now - dt.timedelta(hours=KEEP_HOURS)
    missed = {t for t in map(parse_time, previous.get("missed", [])) if t and t > keep}
    missed |= {t for t in map(parse_time, previous.get("unread", [])) if t and t < oldest}

    by_link = {a["link"]: a for a in previous.get("records", []) if not refuses(a["link"])}
    for a in fresh:
        by_link.setdefault(a["link"], a)
    cutoff = iso(ctx.now - dt.timedelta(hours=KEEP_HOURS))
    records = sorted((a for a in by_link.values() if a["seen"] >= cutoff), key=lambda a: a["seen"])[-MAX_ARTICLES:]
    out = {"records": records, "through": iso(through) if through else None,
           "newest": iso(held or latest),
           "unread": [iso(t) for t in unread], "missed": sorted(iso(t) for t in missed),
           "detail": "listed %s, newest used %s%s%s" % (
               _short(latest), _short(held) if held else "none",
               ", read now " + " ".join(map(_short, read)) if read else ", nothing new read",
               ", not there yet (404) " + ", ".join(absent) if absent else "")}
    problems = []
    if other:
        # The reason: the kind of error and its words, which name the host and status but never a path.
        problems.append("%d news file%s could not be read and will be tried again (%s: %s)" %
                        (len(unread), "" if len(unread) == 1 else "s", type(failed).__name__, failed))
    if ctx.now - latest > dt.timedelta(hours=OLD_HOURS):
        problems.append("the newest file is %d hours old" % ((ctx.now - latest).total_seconds() // 3600))
    if problems:
        out["problem"] = "; ".join(problems)
    return out


def clean_article(a):
    try:
        link = safe_url(a["link"], allow_http=True)
        if not link or parse_time(a["seen"]) is None:
            return None
        return {"seen": iso(parse_time(a["seen"])), "link": link, "outlet": clean(a["outlet"], 60),
                "headline": clean(a["headline"], 200), "country": clean(a["country"], 2),
                "places": [clean(p, 60) for p in a["places"]][:MAX_PLACES]}
    except (KeyError, TypeError, AttributeError):
        return None


def clean_data(data):
    rows = data.get("records") if isinstance(data, dict) else None
    records = [c for c in map(clean_article, rows) if c] if isinstance(rows, list) else []
    through = parse_time(data.get("through")) if isinstance(data, dict) else None
    out = {"records": records, "through": iso(through) if through else None}
    for key in ("unread", "missed"):
        rows = data.get(key) if isinstance(data, dict) else None
        out[key] = [iso(t) for t in map(parse_time, rows if isinstance(rows, list) else []) if t]
    return out
