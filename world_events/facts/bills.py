"""A bill's summary, votes and sponsor, from Congress's bill files at govinfo.gov. No key."""
import html
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat

from ..sources import SourceError
from ..util import clean, parse_time

NAME, LABEL, STALE_HOURS = "billfiles", "Congress’s bill files (govinfo.gov)", 72
HOME = "https://www.govinfo.gov/bulkdata/BILLSTATUS"
LIMIT, SHOW_OLD = 15, True
URL = "https://www.govinfo.gov/bulkdata/BILLSTATUS/%s/%s/BILLSTATUS-%s%s%s.xml"
PARTIES = {"D": "Democrat", "R": "Republican", "I": "independent"}
STATES = dict(x.split(":") for x in (
    "AL:Alabama,AK:Alaska,AZ:Arizona,AR:Arkansas,CA:California,CO:Colorado,CT:Connecticut,DE:Delaware,"
    "FL:Florida,GA:Georgia,HI:Hawaii,ID:Idaho,IL:Illinois,IN:Indiana,IA:Iowa,KS:Kansas,KY:Kentucky,"
    "LA:Louisiana,ME:Maine,MD:Maryland,MA:Massachusetts,MI:Michigan,MN:Minnesota,MS:Mississippi,MO:Missouri,"
    "MT:Montana,NE:Nebraska,NV:Nevada,NH:New Hampshire,NJ:New Jersey,NM:New Mexico,NY:New York,"
    "NC:North Carolina,ND:North Dakota,OH:Ohio,OK:Oklahoma,OR:Oregon,PA:Pennsylvania,RI:Rhode Island,"
    "SC:South Carolina,SD:South Dakota,TN:Tennessee,TX:Texas,UT:Utah,VT:Vermont,VA:Virginia,WA:Washington,"
    "WV:West Virginia,WI:Wisconsin,WY:Wyoming,DC:District of Columbia,PR:Puerto Rico,GU:Guam,"
    "VI:the Virgin Islands,AS:American Samoa,MP:the Northern Mariana Islands").split(","))
_AMENDED = re.compile(r"(?i)\bas amended\b|\bwith (?:an )?amendments?\b|amendment\b[^.]*\bagreed to\b"
                      r"|considered as adopted")


def wanted(data):
    out = {}
    for event in data["events"]:
        bill = event.get("bill")
        if not bill or bill.get("naming"):
            continue
        found = re.fullmatch(r"congress:(\d+)-(hr|s|hjres|sjres)-(\d+)", event["id"])
        if found:
            out["-".join(found.groups())] = ("%s %s" % (bill["status"], bill["action_date"]), found.groups())
    return out


def _sentence(text):
    """The first sentence of the summary's first paragraph that is not just the bill's name."""
    paragraphs = re.findall(r"(?is)<p\b[^<>]*>((?:(?!<p\b).)*?)</p>", text) or [text]
    for part in paragraphs:
        if re.fullmatch(r"(?is)\s*<(strong|b)>.*</\1>\s*", part):
            continue
        plain = " ".join(html.unescape(re.sub(r"<[^<>]*>", "", part)).split())
        if len(plain) < 30:
            continue
        # Not at "U.S." or a section number: the full stop must follow a word or a bracket.
        found = re.match(r".*?[a-z)]\.(?= |$)", plain)
        return found.group(0) if found else plain
    return None


def _summary(root, texts):
    found = [s for s in root.findall("./summaries/summary") if s.findtext("actionDate")]
    if not found:
        return None
    last = max(found, key=lambda s: (s.findtext("actionDate"), s.findtext("updateDate") or ""))
    sentence = _sentence(last.findtext("text") or last.findtext("cdata/text") or "")
    if not sentence:
        return None
    return {"text": sentence, "ver": last.findtext("actionDesc") or "",
            "changed": any(_AMENDED.search(t) for _, t in texts)}


def _votes(texts):
    """The last vote on passage in each chamber."""
    found = {}
    for date, text in sorted(texts, key=lambda x: x[0]):
        start = re.match(r"(?:Passed/agreed to in|Passed) (House|Senate):", text)
        final = re.match(r"Resolving differences -- (House|Senate) actions: .*?\b(?:agree|concur)\b", text)
        chamber = start or final
        introduced = re.match(r"Introduced in the Senate, .*\bpassed\b", text)
        if introduced:
            name = "Senate"
        elif chamber and re.search(r"(?i)\bagreed to\b|passed", text) and not re.search(r"(?i)\bfailed\b", text):
            name = chamber.group(1)
        else:
            continue
        count = re.search(r"(?i)(?:yeas and nays|yea-nay vote|recorded vote)\b.*?\b(\d{1,3}) ?- ?(\d{1,3})\b", text)
        how = "count" if count else "voice" if re.search(r"(?i)voice vote", text) else \
            "consent" if re.search(r"(?i)unanimous consent|without objection", text) else None
        if how:
            found[name] = {"chamber": name, "how": how, "final": bool(final), "date": date,
                           "yeas": int(count.group(1)) if count else 0, "nays": int(count.group(2)) if count else 0}
    return sorted(found.values(), key=lambda v: v["date"])


def _sponsor(root):
    full = root.findtext("./sponsors/item/fullName") or ""
    found = re.match(r"(Rep|Sen|Del|Resident Commissioner)\.? ([^,]+), ([^\[]+?) \[(\w)-(\w\w)", full)
    if not found:
        return None
    title, last, first, party, state = found.groups()
    if party not in PARTIES or state not in STATES:
        return None
    return {"name": "%s %s" % (first.strip(), last.strip()), "title": title, "party": party, "state": state}


def read(body, congress, kind, number):
    def refuse(*args):
        raise SourceError("a bill file with a document type is not read")
    try:  # asked of the XML reader itself: looking for the letters misses a file in UTF-16
        probe = expat.ParserCreate()
        probe.StartDoctypeDeclHandler = refuse
        probe.Parse(body, True)
        bill = ET.fromstring(body).find("bill")
    except (expat.ExpatError, ET.ParseError, ValueError, LookupError):
        raise SourceError("the bill file is not readable XML")
    if bill is None or (bill.findtext("type") or "").lower() != kind or bill.findtext("number") != number:
        raise SourceError("not the bill that was asked for")
    texts = [(a.findtext("actionDate") or "", a.findtext("text") or "") for a in bill.findall("./actions/item")]
    return {"summary": _summary(bill, texts), "votes": _votes(texts), "sponsor": _sponsor(bill)}


def fetch_one(fetch, argument, now):
    congress, kind, number = argument
    url = URL % (congress, kind, congress, kind, number)
    return read(fetch(url, max_bytes=2 * 1024 * 1024)[1], congress, kind, number)


def clean_value(value):
    summary, votes, sponsor = value["summary"], [], value["sponsor"]
    if summary is not None:
        summary = {"text": clean(summary["text"], 1200), "ver": clean(summary["ver"], 60),
                   "changed": bool(summary["changed"])}
    for v in value["votes"][:2]:
        if v["chamber"] not in ("House", "Senate") or v["how"] not in ("count", "voice", "consent") \
                or parse_time(v["date"]) is None:
            raise ValueError("not a vote")
        votes.append({"chamber": v["chamber"], "how": v["how"], "final": bool(v["final"]), "date": v["date"][:10],
                      "yeas": int(v["yeas"]), "nays": int(v["nays"])})
    if sponsor is not None:
        if sponsor["party"] not in PARTIES or sponsor["state"] not in STATES:
            raise ValueError("not a sponsor")
        sponsor = {"name": clean(sponsor["name"], 100), "title": clean(sponsor["title"], 30),
                   "party": sponsor["party"], "state": sponsor["state"]}
    return {"summary": summary, "votes": votes, "sponsor": sponsor}


def attach(data, values):
    for event in data["events"]:
        found = re.fullmatch(r"congress:(\d+-[a-z]+-\d+)", event["id"])
        if event.get("bill") and found and found.group(1) in values:
            event["bill"]["file"] = values[found.group(1)]
