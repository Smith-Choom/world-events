"""CISA's cybersecurity advisories, often written with allied agencies.

Kept for two years: a warning from months ago still tells which holes a state group used.

An advisory that lays an attack on the Russian state also gives the numbers of the security holes it names.
"""
from . import said

NAME, LABEL, KIND, STALE_HOURS, SIDE = "cisaadv", "CISA advisories", "statement", 48, "government"
HOME = "https://www.cisa.gov/news-events/cybersecurity-advisories"
URL = "https://www.cisa.gov/cybersecurity-advisories/cybersecurity-advisories.xml"
clean_data = said.clean_data
KEEP_DAYS = 730


def enabled(env):
    return True


def collect(ctx, previous):
    rows = said.rss(ctx, URL)
    found = []
    for title, link, stamp, text, _ in rows:
        body = said.plain(text, 200000)
        lead = " ".join(said.sentences(body[:3000])[:6])
        hit = said.government(title, lead)
        if hit:
            more = {}
            if hit[0] == "cyber":
                more["cves"] = list(dict.fromkeys(said.CVE.findall(body)))[:said.CVES]
            found.append(said.item(title, link, stamp, hit[1], hit[0], **more))
    return said.keep(ctx, previous, found, max(r[2] for r in rows), KEEP_DAYS)
