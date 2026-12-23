"""The headings of an order's numbered parts, from the Federal Register's plain text."""
import html
import re
import urllib.parse

from ..sources import SourceError
from ..util import clean

NAME, LABEL, STALE_HOURS = "ordertext", "Federal Register, the full text", 72
HOME = "https://www.federalregister.gov/presidential-documents"
LIMIT, SHOW_OLD = 6, True
SKIP = {"Severability", "General Provisions"}  # in nearly every order


def wanted(data):
    out = {}
    for event in data["events"]:
        doc = event.get("document")
        if doc and doc.get("text"):
            out[doc["number"]] = (doc["text"], (doc["number"], doc["text"]))
    return out


def parts(text):
    flat = html.unescape(re.sub(r"<[^<>]*>", "", text))
    flat = " ".join(re.sub(r"\[\[Page \d+\]\]", " ", flat).split())
    found = re.findall(r"\bSec(?:tion|\.) \d{1,2}\. ([A-Z][A-Za-z ,’'-]{2,80}?)\.", flat)
    return [p for p in dict.fromkeys(found) if p not in SKIP][:12]


def fetch_one(fetch, argument, now):
    number, link = argument
    if urllib.parse.urlsplit(link).hostname != "www.federalregister.gov":
        raise SourceError("the text is not at the Federal Register")
    text = fetch(link, max_bytes=2 * 1024 * 1024)[1].decode("utf-8", "replace")
    if "FR Doc No: %s]" % number not in text:
        raise SourceError("not the document that was asked for")
    found = parts(text)
    return found or None


def clean_value(value):
    out = [clean(p, 90) for p in value[:12]]
    if not out or not all(out):
        raise ValueError("no headings")
    return out


def attach(data, values):
    for event in data["events"]:
        doc = event.get("document")
        if doc and doc["number"] in values:
            doc["parts"] = values[doc["number"]]
