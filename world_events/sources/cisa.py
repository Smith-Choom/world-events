"""CISA's list of flaws known to be used in attacks. One alert for each day of additions."""
import collections
import datetime as dt
import re
import urllib.parse

from . import SourceError, policy
from .common import load_json
from ..net import FetchError
from ..util import clean, parse_time, safe_url, when

NAME, LABEL, KIND, STALE_HOURS = "cisa", "CISA", "policy", 24
DATE_ONLY = True
HOME = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
COPY = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
NUMBERS = "No One Two Three Four Five Six Seven Eight Nine Ten".split()


def enabled(env):
    return True


def _maker_link(notes):
    """The first address in CISA's notes that is neither CISA's nor the NVD's: the maker's own page."""
    for url in re.findall(r"https://[^\s;]+", notes if isinstance(notes, str) else ""):
        url = safe_url(url)
        host = urllib.parse.urlsplit(url).hostname if url else None
        if host and not host.endswith(("cisa.gov", "nist.gov")):
            return url
    return None


def _record(v):
    cve = v["cveID"]
    added, due = policy.date(v["dateAdded"]), policy.date(v.get("dueDate"))
    name = clean(v["vulnerabilityName"], 200)
    if not (re.fullmatch(r"CVE-\d{4}-\d{4,}", cve) and added and name):
        return None
    return {"cve": cve, "added": added, "due": due, "name": name, "vendor": clean(v["vendorProject"], 60),
            "product": clean(v.get("product"), 100), "action": clean(v.get("requiredAction"), 700),
            "what": clean(v["shortDescription"], 700), "maker_link": _maker_link(v.get("notes")), "ransomware": v.get("knownRansomwareCampaignUse") == "Known"}


def _record_ok(rows):
    return len(policy.cleaned({"records": rows}, _record)) * 2 > len(rows)


def _read(ctx, url):
    data = load_json(ctx.fetch(url)[1])
    found = policy.rows(data.get("vulnerabilities") if isinstance(data, dict) else None, "list of flaws")
    parsed = policy.cleaned({"records": found}, _record)
    if len(parsed) < len(found) and not _record_ok(found[-5:] + found[:5]):  # the newest entries, at either end
        raise SourceError("the newest entries cannot be read")
    return policy.most(parsed, len(found))


def collect(ctx, previous):
    via = "cisa.gov"
    try:
        found = _read(ctx, URL)
    except (FetchError, SourceError) as first:
        try:
            found, via = _read(ctx, COPY), "CISA's copy on GitHub"
        except (FetchError, SourceError) as second:
            raise SourceError("%s; copy: %s" % (first, second))
    records = [r for r in found if policy.recent(r["added"], ctx.now)]
    since = (ctx.now - dt.timedelta(days=365)).date().isoformat()
    past = collections.Counter(r["vendor"] for r in found if r["added"] >= since)
    year = {"total": sum(past.values()), "makers": {r["vendor"]: past[r["vendor"]] for r in records}}
    return {"records": records, "via": via, "year": year,
            "newest": policy.midnight(max(r["added"] for r in found))}


def clean_data(data):
    def one(r):
        return _record({"cveID": r["cve"], "dateAdded": r["added"], "dueDate": r["due"],
                        "vulnerabilityName": r["name"], "vendorProject": r["vendor"], "shortDescription": r["what"],
                        "product": r.get("product"), "requiredAction": r.get("action"), "notes": r.get("maker_link"),
                        "knownRansomwareCampaignUse": "Known" if r["ransomware"] else "Unknown"})
    via = data.get("via") if isinstance(data, dict) else None
    return {"records": policy.cleaned(data, one), "via": clean(via, 40),
            "year": _year(data.get("year") if isinstance(data, dict) else None)}


def _year(year):
    """CISA's additions of the past 365 days: all, and for each maker on the page."""
    def count(n):
        return isinstance(n, int) and 0 < n < 100000
    if not (isinstance(year, dict) and count(year.get("total")) and isinstance(year.get("makers"), dict)):
        return None
    return {"total": year["total"], "makers": {clean(k, 60): n for k, n in year["makers"].items() if count(n)}}


def note(data, now):
    return "Last read from %s." % data["via"] if data.get("via") else ""


def _names(vendors):
    if len(vendors) > 4:
        return "%s and %d other makers" % (", ".join(vendors[:3]), len(vendors) - 3)
    if len(vendors) < 3:
        return " and ".join(vendors)
    return "%s and %s" % (", ".join(vendors[:-1]), vendors[-1])


def events(data, now):
    days = collections.defaultdict(list)
    for r in data["records"]:
        days[r["added"]].append(r)
    out = []
    for added, flaws in sorted(days.items()):
        flaws.sort(key=lambda r: (r["vendor"].casefold(), r["cve"]))
        vendors = list(dict.fromkeys(r["vendor"] for r in flaws))
        count = NUMBERS[len(flaws)] if len(flaws) < len(NUMBERS) else str(len(flaws))
        title = "%s software flaw%s now used in attacks: %s" % (count, "" if len(flaws) == 1 else "s", _names(vendors))
        extras, facts = {}, []
        due = collections.Counter(r["due"] for r in flaws if r["due"])
        if any((parse_time(d) - parse_time(added)).days <= 3 for d in due):
            extras["due"] = 5
        if due:
            facts.append("CISA's fix-by date%s: %s." % ("" if len(due) == 1 else "s", "; ".join(
                when(d, "date") + ("" if len(due) == 1 else " (%d)" % n) for d, n in sorted(due.items()))))
        used = sum(r["ransomware"] for r in flaws)
        if used:
            extras["ransomware"] = 10
            facts.append("CISA marks known use in ransomware for %d of %d." % (used, len(flaws)))
        else:
            facts.append("Use in ransomware: not known, says CISA.")
        detail = {"count": len(flaws), "makers": vendors, "due": min(due) if due else None,
                  "products": list(dict.fromkeys(r["product"] for r in flaws if r.get("product"))),
                  "flaws": [{"cve": r["cve"], "name": r["name"], "maker": r["vendor"],
                             "product": r.get("product") or None, "what": r["what"] or r["name"], "added": r["added"],
                             "due": r["due"], "required_action": r.get("action") or "",
                             "ransomware": r["ransomware"], "maker_link": r.get("maker_link"), "said_by": "CISA", "link": HOME} for r in flaws]}
        year = data.get("year")
        if year:
            detail["year"] = {"total": year["total"],
                              "makers": {v: year["makers"][v] for v in vendors if v in year["makers"]}}
        out.append(policy.event(
            "exploited_flaw", "cisa:%s" % added, NAME, title, added, added, 25, HOME, "CISA list of exploited flaws",
            extras, [policy.cause(r["what"] or r["name"], "CISA", HOME, "%s (%s)" % (r["name"], r["cve"]), 700)
                     for r in flaws], facts, detail=detail))
    return out
