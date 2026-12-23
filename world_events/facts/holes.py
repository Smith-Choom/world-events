"""Who was attacked, in the maker's own sentence, from the page CISA's entry links to."""
import html
import re
import urllib.parse

from .. import words
from ..util import clean

NAME, LABEL, STALE_HOURS = "makers", "Makers’ security pages", 72
HOME = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
LIMIT, SHOW_OLD = 4, True
MAX_PAGE = 3 * 1024 * 1024
# Makers whose pages were tried and hold such a sentence in their own words.
HOSTS = {"support.apple.com": "Apple", "sec.cloudapps.cisco.com": "Cisco", "www.mitel.com": "Mitel",
         "security.paloaltonetworks.com": "Palo Alto Networks"}
_SAYS = (r"(?:is aware|are aware|has become aware|have become aware|became aware|has confirmed|have confirmed"
         r"|has observed|have observed|has detected|have detected)")
_CVE = re.compile(r"CVE-\d{4}-\d{4,}")


def _attack(maker):
    return re.compile(r"\b%s\b.{0,100}?\b%s\b.{0,250}?exploit" % (re.escape(maker), _SAYS), re.I)


def _plain(page):
    """The page's words, one block to a line."""
    text = re.sub(r"(?is)<(script|style|noscript)\b(?:(?!<\1\b).)*?</\1\s*>", " ", page)
    text = re.sub(r"(?s)<!--(?:(?!<!--).)*?-->", " ", text)
    text = re.sub(r"(?i)</?(?:p|div|li|br|h\d|tr|td|ul|ol|table)\b[^<>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^<>]*>", "", text))
    return "\n".join(line for line in (" ".join(x.split()) for x in text.split("\n")) if line)


def find(page, cve, host):
    """{said, finders} for this hole, or None. Nothing is said when it is not clear which hole is meant."""
    maker = HOSTS[host]
    text = _plain(page)
    mention = re.search(re.escape(cve) + r"(?!\d)", text)
    if not mention:
        return None
    attack = _attack(maker)
    found = []  # (where, sentence)
    at = 0
    for piece in re.split(r"(\n|(?<=[.!?]) (?=[A-Z]))", text):
        if attack.search(piece) and len(piece) <= 500 and not re.search(r"(?i)\bnot\b|\bno\b", piece):
            found.append((at, piece.strip()))
        at += len(piece)
    named = [s for _, s in found if re.search(re.escape(cve) + r"(?!\d)", s)]
    said = named[0] if named else None
    if not said and host == "support.apple.com":
        # Apple writes one entry for each hole: the sentence, then "CVE-...: who found it".
        line = re.search(r"(?m)^" + re.escape(cve) + r"(?!\d):", text)
        if line:
            before = [(where, s) for where, s in found if where < line.start()]
            if before and not _CVE.search(text[before[-1][0]:line.start()]):
                said = before[-1][1]
    elif not said and len({s for _, s in found}) == 1 and not _CVE.search(found[0][1]):
        said = found[0][1]
    if not said:
        return None
    said = said[said.index("Impact: ") + 8:] if said.startswith("Impact: ") else said
    finders = None
    if host == "support.apple.com":
        line = re.search(r"(?m)^" + re.escape(cve) + r": (.{3,250})$", text)
        finders = line.group(1) if line else None
    return {"said": said, "finders": finders, "maker": maker}


def wanted(data):
    out = {}
    home = tuple(row[0] for row in words.PRODUCTS if row[4] == "home")  # where the page has room to say it
    for event in data["events"]:
        for f in event.get("flaws", []):
            link = f.get("maker_link")
            if link and f.get("what") and f["what"].startswith(home) \
                    and urllib.parse.urlsplit(link).hostname in HOSTS:
                out[f["cve"]] = (link, (f["cve"], link))
    return out


def fetch_one(fetch, argument, now):
    cve, link = argument
    page = fetch(link, max_bytes=MAX_PAGE)[1].decode("utf-8", "replace")
    return find(page, cve, urllib.parse.urlsplit(link).hostname)


def clean_value(value):
    said, maker = clean(value["said"], 500), value["maker"]
    if not said or maker not in HOSTS.values():
        raise ValueError("no sentence")
    return {"said": said, "finders": clean(value.get("finders"), 250) or None, "maker": maker}


def attach(data, values):
    for event in data["events"]:
        for f in event.get("flaws", []):
            if f["cve"] in values:
                f["attack"] = values[f["cve"]]
