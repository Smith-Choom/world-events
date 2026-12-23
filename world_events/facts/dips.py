"""Is a dip unusual here? On how many of the past 30 days IODA marked a drop in the same place."""
import datetime as dt

from ..sources import SourceError, ioda
from ..util import EASTERN, parse_time

NAME, LABEL, STALE_HOURS = "iodapast", "IODA, the past 30 days", 24
HOME = ioda.HOME
LIMIT, SHOW_OLD = 24, False
DAYS = 30
CHUNK = 15  # IODA answers for no more than 28 days at once
URL = ("https://api.ioda.inetintel.cc.gatech.edu/v2/outages/alerts?from=%d&until=%d&entityType=%s"
       "&entityCode=%s&limit=5000")


def _codes(event):
    """(type, code) of every place IODA measured for this dip."""
    found = []
    for r in event["reports"]:
        parts = str(r.get("id", "")).split(":")
        if len(parts) == 5 and parts[0] == "ioda" and ioda._place(parts[1], parts[2]):
            found.append((parts[1], parts[2]))
    return found


def _dips(data):
    return [e for e in data["signals"] + data["long_running"] if e.get("confidence") == "signal_only"]


def wanted(data):
    out = {}
    for event in sorted(_dips(data), key=lambda e: e["started"], reverse=True):
        day = parse_time(event["started"]).astimezone(EASTERN).date().isoformat()
        for kind, code in _codes(event):
            key = "%s:%s" % (kind, code)
            if key not in out or day > out[key][0]:
                out[key] = (day, (kind, code))
    return out


def fetch_one(fetch, argument, now):
    """The number of days, of the last 30, with a drop. Both halves must answer."""
    kind, code = argument
    first = now.astimezone(EASTERN).date() - dt.timedelta(days=DAYS - 1)
    start = int(dt.datetime(first.year, first.month, first.day, tzinfo=EASTERN).timestamp())
    end = int(now.timestamp())
    alerts = []
    middle = start + CHUNK * 86400
    for since, until in ((start, middle), (middle, end)):
        alerts += ioda._alerts(fetch(URL % (since, until, kind, code))[1])
    alerts = [a for a in alerts if a[1] == kind and a[2] == code and start <= a[3] <= end + 3600]
    if not alerts:  # there is a dip here now, so silence is a gap and not a quiet month
        raise SourceError("no readings for a place with a dip")
    days = {dt.datetime.fromtimestamp(t, EASTERN).date()
            for feed, _, _, t, level, value, normal in alerts
            if feed not in ioda.IGNORE_FEEDS and level != "normal" and normal > 0 and value / normal < ioda.BELOW}
    return min(len(days), DAYS) or None


def clean_value(value):
    if not isinstance(value, int) or not 0 < value <= DAYS:
        raise ValueError("not a number of days")
    return value


def attach(data, values):
    """[[region or None, days]], only when every place of the dip has its count."""
    for event in _dips(data):
        counts = {}
        for kind, code in _codes(event):
            if "%s:%s" % (kind, code) in values:
                place = ioda._place(kind, code)
                counts[(place["country"], place["region"])] = values["%s:%s" % (kind, code)]
        keys = [(p.get("country"), p.get("region")) for p in event["places"]]
        if keys and all(k in counts for k in keys):
            event["history"] = [[region, counts[(country, region)]] for country, region in keys]
