"""Microsoft’s security blog. A security company is not a government."""
from . import said

NAME, LABEL, KIND, STALE_HOURS, SIDE = "microsoft", "Microsoft", "statement", 48, "company"
HOME = "https://www.microsoft.com/en-us/security/blog/"
URL = "https://www.microsoft.com/en-us/security/blog/topic/threat-intelligence/feed/"
clean_data = said.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    rows = said.rss(ctx, URL)
    found = said.company_items(rows)
    return said.keep(ctx, previous, found, max(r[2] for r in rows))
