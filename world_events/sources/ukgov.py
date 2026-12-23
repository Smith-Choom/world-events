"""UK government news that names Russia, from GOV.UK's search (Open Government Licence)."""
from . import SourceError, said
from .common import load_json
from ..util import parse_time

NAME, LABEL, KIND, STALE_HOURS, SIDE = "ukgov", "UK government", "statement", 48, "government"
HOME = "https://www.gov.uk/search/news-and-communications"
URL = ("https://www.gov.uk/api/search.json?q=russia&order=-public_timestamp&count=100"
       "&fields=title,public_timestamp,link,description")
clean_data = said.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    rows = load_json(ctx.fetch(URL)[1])
    rows = rows.get("results") if isinstance(rows, dict) else None
    if not isinstance(rows, list) or not rows:
        raise SourceError("search answered without results")
    found, read = [], []
    for r in rows:
        try:
            title, link, stamp = said.plain(r["title"], 200), r["link"], r["public_timestamp"]
            lead = said.plain(r.get("description") or "", 1000)
            if not (isinstance(link, str) and link.startswith("/") and parse_time(stamp)):
                continue
        except (KeyError, TypeError, AttributeError):
            continue
        read.append(stamp)
        hit = said.government(title, lead)
        if hit:
            found.append(said.item(title, "https://www.gov.uk" + link, stamp, hit[1], hit[0]))
    if len(read) * 2 < len(rows):
        raise SourceError("search results are not the expected shape")
    return said.keep(ctx, previous, found, max(read))
