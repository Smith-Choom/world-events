"""ESET’s research blog. A security company is not a government."""
from . import said

NAME, LABEL, KIND, STALE_HOURS, SIDE = "eset", "ESET", "statement", 48, "company"
HOME = "https://www.welivesecurity.com/en/"
URL = "https://www.welivesecurity.com/en/rss/feed/"
clean_data = said.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    rows = said.rss(ctx, URL)
    found = said.company_items(rows)
    return said.keep(ctx, previous, found, max(r[2] for r in rows))
