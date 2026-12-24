"""Times, text cleaning and link checks. Everything from a feed goes through here."""
import datetime as dt
import math
import re
import sys
import unicodedata
import urllib.parse
from zoneinfo import ZoneInfo

UTC = dt.timezone.utc
BIGGEST = 1e15               # no real reading or count comes near this
YEARS = range(1990, 2101)    # a date outside these is a mistake or an attack
EASTERN = ZoneInfo("America/New_York")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def parse_time(text):
    """ISO 8601 text to an aware UTC time, or None."""
    if not isinstance(text, str):
        return None
    text = text.strip().replace("Z", "+00:00")
    # Python 3.9 accepts only 3 or 6 digits of fraction.
    text = re.sub(r"\.\d+", "", text)
    try:
        t = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if t.year not in YEARS:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC)


def number(value):
    """A finite number of sensible size, else ValueError."""
    n = float(value)
    if not math.isfinite(n) or abs(n) > BIGGEST:
        raise ValueError("number out of range")
    return n


def moment(value):
    """Seconds since 1970 for a time in the sensible years, else ValueError."""
    n = number(value)
    if not 631152000 <= n < 4133980800:  # 1990 to 2100
        raise ValueError("time out of range")
    return int(n)


def from_unix(seconds):
    return dt.datetime.fromtimestamp(seconds, UTC)


def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def day(t):
    return "%s %d" % (MONTHS[t.month - 1], t.day)


def when(text, precision="minute"):
    """'Dec 21, 11:22 AM Eastern (16:22 UTC)'. A date is never shown as a time."""
    t = parse_time(text)
    if t is None:
        return "time unknown"
    if precision == "date":
        # A source's date is not converted: midnight UTC would read as the day before.
        return "%s, %d" % (day(t), t.year)
    local = t.astimezone(EASTERN)
    utc_day = "" if local.date() == t.date() else day(t) + " "
    return "%s, %d:%02d %s Eastern (%s%02d:%02d UTC)" % (
        day(local), local.hour % 12 or 12, local.minute, "AM" if local.hour < 12 else "PM",
        utc_day, t.hour, t.minute)


_PILE = re.compile("[%s]{5,}" % "".join(
    c for c in map(chr, range(0x300, sys.maxunicode + 1)) if unicodedata.category(c) in ("Mn", "Me")))


def clean(text, cap=300):
    """Plain one-line text: no control, hidden or direction-changing characters."""
    if not isinstance(text, str):
        return ""
    text = "".join(" " if c.isspace() else c for c in text
                   if c.isspace() or unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn"))
    # Accents piled on one letter would run over the lines around it; real writing needs at most four.
    text = _PILE.sub(lambda m: m.group()[:4], " ".join(text.split()))
    return text if len(text) <= cap else text[:cap - 1].rstrip() + "…"


def safe_url(url, allow_http=False):
    """The address if it is an ordinary web link, else None."""
    if not isinstance(url, str) or len(url) > 1000:
        return None
    if any(c.isspace() or not c.isprintable() or c in "<>\"'`\\" for c in url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
        parts.port  # raises on a bad port
    except ValueError:
        return None
    if parts.scheme not in (("https", "http") if allow_http else ("https",)):
        return None
    if not host or "." not in host or parts.username or parts.password:
        return None
    return url


def make_cause(quote, said_by, link, cap=400):
    """A cause needs all three: the words, who said them and where."""
    quote, said_by, link = clean(quote, cap), clean(said_by, 60), safe_url(link)
    if not (quote and said_by and link):
        return None
    return {"quote": quote, "said_by": said_by, "link": link}
