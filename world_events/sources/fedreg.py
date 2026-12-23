"""Federal Register presidential documents. Official, and days behind the signing."""
import re

from . import policy
from .common import load_json
from ..util import clean, safe_url, when

NAME, LABEL, KIND, STALE_HOURS = "fedreg", "Federal Register", "policy", 24
DATE_ONLY = True
HOME = "https://www.federalregister.gov/presidential-documents"
URL = ("https://www.federalregister.gov/api/v1/documents.json?conditions%5Btype%5D%5B%5D=PRESDOCU"
       "&order=newest&per_page=40" + "".join("&fields%5B%5D=" + f for f in (
           "title", "document_number", "publication_date", "signing_date", "subtype", "html_url")))
SECURITY_DAYS = 14  # listed this long after publication; other documents 7 days
# A word list on the title. It will miss some documents and catch some wrongly.
_SECURITY = re.compile(r"\b(national (?:emergency|security|defense)|sanction|arms\b|weapon|military|armed forces|"
                       r"defense|foreign|extremis|terror|cyber|nuclear|iran|russia|china|syria|freedom support)",
                       re.I)


def enabled(env):
    return True


def security(title):
    return bool(_SECURITY.search(title))


def _record(r):
    published = policy.date(r["publication_date"])
    link, title = safe_url(r["html_url"]), clean(r["title"], 300)
    number = clean(r["document_number"], 30)
    if not (published and link and title and number):
        return None
    return {"number": number, "title": title, "published": published, "signed": policy.date(r.get("signing_date")),
            "subtype": clean(r.get("subtype"), 40), "link": link}


def collect(ctx, previous):
    data = load_json(ctx.fetch(URL)[1])
    found = policy.rows(data.get("results") if isinstance(data, dict) else None, "list of documents")
    parsed = policy.most(policy.cleaned({"records": found}, _record), len(found))
    def keep(r):
        days = SECURITY_DAYS + 2 if security(r["title"]) else policy.KEEP_DAYS
        return policy.recent(r["published"], ctx.now, days)

    return {"records": [r for r in parsed if keep(r)],
            "newest": policy.midnight(max(r["published"] for r in parsed))}


def clean_data(data):
    def one(r):
        return _record({"document_number": r["number"], "title": r["title"], "publication_date": r["published"],
                        "signing_date": r["signed"], "subtype": r["subtype"], "html_url": r["link"]})
    return {"records": policy.cleaned(data, one)}


def note(data, now):
    return "Runs 4 to 7 days behind: documents appear here well after they are signed."


def events(data, now):
    out = []
    for r in data["records"]:
        signed = "Signed %s" % when(r["signed"], "date") if r["signed"] else "Signing date not given"
        facts = ["%s%s. Published in the Federal Register %s." %
                 (r["subtype"] + ". " if r["subtype"] else "", signed, when(r["published"], "date")),
                 "This source runs 4 to 7 days behind."]
        national = security(r["title"])
        event = policy.event(
            "presidential", "fedreg:%s" % r["number"], NAME, r["title"], r["signed"] or r["published"],
            r["published"], 30 if national else 5, r["link"], "Federal Register", facts=facts,
            detail={"document": {"number": r["number"], "type": r["subtype"] or None, "signed": r["signed"],
                                 "published": r["published"], "national_security": national}})
        if national:
            event["list_days"] = SECURITY_DAYS
        out.append(event)
    return out
