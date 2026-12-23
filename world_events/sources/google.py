"""Google’s threat intelligence blog. Only the title says what an item is about. A security company is not a government."""
from . import said

NAME, LABEL, KIND, STALE_HOURS, SIDE = "google", "Google", "statement", 48, "company"
HOME = "https://cloud.google.com/blog/topics/threat-intelligence/"
URL = "https://cloudblog.withgoogle.com/topics/threat-intelligence/rss/"
clean_data = said.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    rows = said.rss(ctx, URL)
    found = said.company_items(rows, 0)
    return said.keep(ctx, previous, found, max(r[2] for r in rows))
