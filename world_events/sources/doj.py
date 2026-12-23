"""US Justice Department press releases with "Russian" in the title."""
from . import SourceError, said
from .common import load_json
from ..util import from_unix, iso, moment

NAME, LABEL, KIND, STALE_HOURS, SIDE = "doj", "US Justice Department", "statement", 48, "government"
HOME = "https://www.justice.gov/news"
DATE_ONLY = True  # every release is stamped noon UTC: a date, not a time
URL = ("https://www.justice.gov/api/v1/press_releases.json?pagesize=50&sort=date&direction=DESC"
       "&parameters[title]=Russian")
clean_data = said.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    rows = load_json(ctx.fetch(URL)[1])
    rows = rows.get("results") if isinstance(rows, dict) else None
    if not isinstance(rows, list) or not rows:
        raise SourceError("answered without press releases")
    found, read = [], []
    for r in rows:
        try:
            title, stamp = said.plain(r["title"], 200), iso(from_unix(moment(r["date"])))
            lead = said.plain(r.get("teaser") or "", 1000) or \
                " ".join(said.sentences(said.plain(r.get("body") or "", 2000))[:3])
            link = r["url"]
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        read.append(stamp)
        hit = said.government(title, lead)
        if hit:
            found.append(said.item(title, link, stamp, hit[1], hit[0]))
    if len(read) * 2 < len(rows):
        raise SourceError("press releases are not the expected shape")
    return said.keep(ctx, previous, found, max(read))
