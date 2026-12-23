"""Google’s threat intelligence blog. Only the titles are matched. A security company is not a government."""
from . import said

NAME, LABEL, KIND, STALE_HOURS, SIDE = "google", "Google", "statement", 48, "company"
HOME = "https://cloud.google.com/blog/topics/threat-intelligence/"
URL = "https://cloudblog.withgoogle.com/topics/threat-intelligence/rss/"
clean_data = said.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    rows = said.rss(ctx, URL)
    found = []
    for title, link, stamp, text in rows:
        hit = said.company(title, "")
        if hit:
            group = hit[2].lower()
            more = {"group": group} if group in said.MITRE else {}
            found.append(said.item(title, link, stamp, hit[1], hit[0], **more))
    return said.keep(ctx, previous, found, max(r[2] for r in rows))
