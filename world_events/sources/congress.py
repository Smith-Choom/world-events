"""Congress.gov: national security bills that passed a chamber, went to the President, became law or were vetoed."""
import datetime as dt
import re

from . import SourceError, policy
from .common import load_json
from ..net import FetchError
from ..util import UTC, clean, safe_url, when

NAME, LABEL, KIND, STALE_HOURS = "congress", "Congress.gov", "policy", 24
DATE_ONLY = True
HOME = "https://www.congress.gov/"
API = "https://api.congress.gov/v3/bill/%d"
SUBJECTS = ("International Affairs", "Armed Forces and National Security")
TYPES = {"HR": "H.R.", "S": "S.", "HJRES": "H.J.Res.", "SJRES": "S.J.Res."}
VETOES = ("vetoed", "override_passed", "override_failed")
POINTS = dict({"law": 30, "sent": 30, "passed": 15}, **{v: 30 for v in VETOES})
PAGE, MAX_PAGES, MAX_LOOKUPS = 250, 12, 100
OFFICIAL = 600  # characters of an official title
# Bills that only put a name on something or honor somebody, known by the title alone. When a title also
# does something else, it stays in.
_THING = r"(?:clinic|medical center|facility|building|post office|hospital|cemetery|national cemetery|highway)"
_NAMING = re.compile(
    r"^(?:(?:a bill )?to (?:name|designate) (?:the |a )?.*\b%s\b.*\bas\b"
    r"|(?:a bill )?to (?:name|redesignate) "
    r"|a bill to extend the authority for modifications to .*\bmemorial\b"
    r"|memorializing )|"
    r"\b(?:memorial(?: clinic| location)?|(?:va |veterans affairs )?(?:clinic|medical center)|(?:congressional )?gold medal)"
    r" act(?: of \d{4})?$" % _THING, re.I)
_ALSO = re.compile(r"\band to (?!name\b|designate\b)", re.I)


def naming(title):
    return bool(_NAMING.search(title) and not _ALSO.search(title))


def _official(rows):
    """The official long title: as amended when Congress.gov has one, else as introduced."""
    found = [r for r in rows if str(r.get("titleType", "")).startswith("Official Title")]
    found.sort(key=lambda r: "amended" in r["titleType"].lower())
    return clean(found[-1].get("title"), OFFICIAL) if found else ""
_PASSAGE = re.compile(r"^(passed|on passage passed|passed/agreed|motion to reconsider laid on the table|"
                      r"message on (senate|house) action|on motion to suspend the rules and .*agreed to|"
                      r"held at the desk|cleared for|received in the (senate|house))", re.I)


def enabled(env):
    return bool(env.get("CONGRESS_API_KEY"))


def status(kind, text):
    """law, sent, passed, one of VETOES or None, read from the latest action's words.

    The veto wordings are those of real bills: "Vetoed by President.", "Failed of passage in Senate over veto
    by Yea-Nay Vote. ...", "Passed House over veto: ...".
    """
    if re.match(r"became (public|private) law", text, re.I):
        return "law"
    if re.match(r"(presented to|signed by) (the )?president", text, re.I):
        return "sent"
    if re.match(r"failed of passage in (senate|house) over veto", text, re.I):
        return "override_failed"
    if re.match(r"passed (senate|house) over veto", text, re.I):
        return "override_passed"
    if re.search(r"\bveto(ed)?\b", text, re.I):
        return "vetoed"
    if re.search(r"\b(failed|not agreed)\b", text, re.I):
        return None
    other = r"\bSenate\b" if kind.startswith("H") else r"\b(House|Union Calendar)\b"
    return "passed" if _PASSAGE.match(text) or re.search(other, text) else None


def _congresses(now):
    """The Congress to read, newest first. From Jan 3 to Jan 17 the old one too: its last bills are still being signed."""
    current = ((now - dt.timedelta(days=2)).year - 1789) // 2 + 1
    began = dt.datetime(1787 + 2 * current, 1, 3, tzinfo=UTC)
    return [current, current - 1] if began <= now < began + dt.timedelta(days=15) else [current]


def _address(congress, link):
    """The bill's own page, unless the address names another Congress: both use the same bill numbers."""
    link = safe_url(link)
    named = re.search(r"/bill/(\d+)[a-z]{2}-congress/", link or "")
    return HOME if not link or (named and int(named.group(1)) != congress) else link


def _bill(b, since, latest):
    kind, number = str(b["type"]).upper(), str(b["number"])
    action = b["latestAction"]
    day, text = policy.date(action["actionDate"]), clean(action["text"], 300)
    if kind not in TYPES or not number.isdigit() or not day or not since <= day <= latest:
        return None
    state = status(kind, text)
    if not state:
        return None
    return {"kind": kind, "number": number, "title": clean(b["title"], 250), "day": day, "action": text,
            "status": state}


def _enacted(ctx, url, headers):
    """True when Congress.gov gives the bill a law number. Not yet tried on a live answer."""
    try:
        detail = load_json(ctx.fetch(url, headers=headers, retries=0)[1])["bill"]
        return bool(detail.get("laws"))
    except (FetchError, SourceError, KeyError, TypeError, AttributeError):
        return False  # the latest action's words stand


def collect(ctx, previous):
    headers = {"X-Api-Key": ctx.env["CONGRESS_API_KEY"]}  # a header, so no address or log holds it
    congresses = _congresses(ctx.now)
    since = (ctx.now - dt.timedelta(days=8)).strftime("%Y-%m-%d")
    latest = (ctx.now + dt.timedelta(days=1)).strftime("%Y-%m-%d")  # a date after tomorrow is a mistake
    bills, newest, problems = {}, None, []  # a bill is known by its Congress, kind and number
    halted = False  # after one timeout nothing more is asked
    for congress in congresses:
        if halted:
            problems.append("bills of Congress %d were not asked for" % congress)
            continue
        offset = 0
        for _ in range(MAX_PAGES):
            try:
                data = load_json(ctx.fetch(API % congress + "?format=json&limit=%d&offset=%d&sort=updateDate+desc"
                                           "&fromDateTime=%sT00:00:00Z" % (PAGE, offset, since), headers=headers)[1])
            except FetchError as exc:
                if not (exc.timed_out and (offset or congress != congresses[0])):
                    raise
                halted = True
                problems.append("the list of bills was cut short by a timeout")
                break
            found = data.get("bills") if isinstance(data, dict) else None
            # In its first days a new Congress may have no bills, which is no failure while the old one is read too.
            if not isinstance(found, list) or (not found and not offset and len(congresses) == 1):
                raise SourceError("list of bills is empty or not the expected shape")
            for b in found:
                try:
                    if b.get("congress", congress) != congress:
                        continue
                    day = policy.date(b["latestAction"]["actionDate"]) or ""
                    newest = max(newest or "", day if day <= latest else "") or None
                    c = _bill(b, since, latest)
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue
                # What only one chamber had passed ended with its Congress.
                if c and (congress == congresses[0] or c["status"] != "passed"):
                    bills.setdefault((congress, c["kind"], c["number"]), c)  # the list can name a bill twice
            offset += PAGE
            if len(found) < PAGE:
                break
        else:
            problems.append("more updated bills than one run reads")
    if newest is None:
        raise SourceError("unexpected shape")
    # A procedural note after a veto does not mention it, and must neither drop the bill nor read as passage.
    for r in previous.get("records", []):
        key = (int(r["id"].split("-")[0]), r["kind"], r["number"])
        if r["status"] in VETOES + ("law",) and r["day"] >= since and (key not in bills or bills[key]["status"] == "passed"):
            bills[key] = {k: r[k] for k in ("kind", "number", "title", "day", "action", "status")}

    known = dict(previous.get("subjects", {}))
    subjects, records, lookups, missed = {}, [], 0, 0
    for (congress, _, _), c in bills.items():
        key = "%d-%s-%s" % (congress, c["kind"].lower(), c["number"])
        subject = known.get(key)
        if subject is None:
            if halted or lookups >= MAX_LOOKUPS:
                missed += 1
                continue
            lookups += 1
            try:
                detail = load_json(ctx.fetch(API % congress + "/%s/%s?format=json" % (c["kind"].lower(), c["number"]),
                                             headers=headers, retries=0)[1])["bill"]
                area = clean((detail.get("policyArea") or {}).get("name"), 80)
                subject = {"area": area, "link": _address(congress, detail.get("legislationUrl"))}
            except (FetchError, SourceError, KeyError, TypeError, AttributeError) as exc:
                halted = halted or getattr(exc, "timed_out", False)
                missed += 1
                continue
        if subject["area"]:  # not yet given one: ask again next time
            subjects[key] = subject
        # After a veto the latest action's words may not say that the bill is law; its "laws" field does.
        if subject["area"] in SUBJECTS and c["status"] in VETOES:
            if _enacted(ctx, API % congress + "/%s/%s?format=json" % (c["kind"].lower(), c["number"]), headers):
                c = dict(c, status="law")
        if subject["area"] in SUBJECTS:
            records.append(dict(c, id=key, area=subject["area"], link=subject["link"]))
    official = dict(previous.get("official", {}))
    for r in records:
        if r["id"] in official or naming(r["title"]) or halted:
            continue
        congress, kind, number = r["id"].split("-")
        try:
            rows = load_json(ctx.fetch(API % int(congress) + "/%s/%s/titles?format=json&limit=100" % (kind, number),
                                       headers=headers, retries=0)[1])["titles"]
            official[r["id"]] = _official(rows)
        except (FetchError, SourceError, KeyError, TypeError, AttributeError) as exc:
            halted = halted or getattr(exc, "timed_out", False)  # asked again next run
    keys = {r["id"] for r in records}
    out = {"records": records, "subjects": subjects, "newest": policy.midnight(newest), "unread": missed,
           "official": {k: v for k, v in official.items() if k in keys or k in known}}
    if missed:
        # Part of the list was read, which is not the same as no answer.
        if lookups and missed >= lookups and not subjects:
            problems.append("the subject of %d bills could not be read yet" % missed)
        else:
            out["detail"] = "the subject of %d bills not read yet" % missed
    if problems:  # a list cut short is also only part of the answer
        out["unread"] = out["unread"] or 1
        out["detail"] = "; ".join(problems + ([out["detail"]] if out.get("detail") else []))
        if not records and not subjects:
            out["problem"] = out.pop("detail")
    wanted = [r["id"] for r in records if not naming(r["title"])]
    if wanted and "problem" not in out:  # for the run's log: the page is the only other place it shows
        held = "official titles held for %d of %d bills" % (sum(1 for k in wanted if official.get(k)), len(wanted))
        out["detail"] = "; ".join([out["detail"], held] if out.get("detail") else [held])
    return out


def clean_data(data):
    def one(r):
        link = safe_url(r["link"])
        if not (link and policy.date(r["day"]) and r["kind"] in TYPES and r["status"] in POINTS
                and r["area"] in SUBJECTS):
            return None
        if not re.fullmatch(r"\d{1,4}-[a-z]+-\d+", r["id"]):
            return None
        return {"id": clean(r["id"], 40), "kind": r["kind"], "number": str(int(r["number"])),
                "title": clean(r["title"], 250), "day": r["day"], "action": clean(r["action"], 300),
                "status": r["status"], "area": r["area"], "link": link}
    official = data.get("official") if isinstance(data, dict) else None
    official = {clean(k, 40): clean(v, OFFICIAL) for k, v in
                (official.items() if isinstance(official, dict) else ())}
    unread = data.get("unread") if isinstance(data, dict) else 0
    subjects = {}
    saved = data.get("subjects") if isinstance(data, dict) else None
    for key, v in (saved.items() if isinstance(saved, dict) else ()):
        if isinstance(v, dict) and safe_url(v.get("link")):
            subjects[clean(key, 40)] = {"area": clean(v.get("area"), 80), "link": v["link"]}
    return {"records": policy.cleaned(data, one), "subjects": subjects, "official": official,
            "unread": unread if isinstance(unread, int) and unread > 0 else 0}


def note(data, now):
    text = "National security subjects only. A bill filed under another subject, such as Energy, is missed."
    return "We have not read every bill yet. " + text if data.get("unread") else text


def events(data, now):
    out = []
    for r in data["records"]:
        code = "%s %s" % (TYPES[r["kind"]], r["number"])
        chamber = "House" if r["kind"].startswith("H") else "Senate"
        over = "House" if " House " in r["action"] else "Senate"  # the chamber that voted on the veto
        did = {"law": "became law", "sent": "sent to the President", "passed": "passed the %s" % chamber,
               "vetoed": "vetoed by the President", "override_passed": "passed the %s over the veto" % over,
               "override_failed": "failed to pass the %s over the veto" % over}[r["status"]]
        out.append(policy.event(
            "congress", "congress:%s" % r["id"], NAME, "%s (%s) %s" % (r["title"], code, did),
            r["day"], r["day"], POINTS[r["status"]], r["link"], "%s on Congress.gov" % code,
            causes=[policy.cause(r["area"], "Congress.gov", r["link"])],
            facts=["Latest action on %s, in Congress.gov's words: “%s”" % (when(r["day"], "date"), r["action"])],
            detail={"bill": {"title": r["title"], "code": code, "type": r["kind"], "number": r["number"], "status": r["status"],
                             "action": r["action"], "action_date": r["day"], "subject": r["area"],
                             "official": data.get("official", {}).get(r["id"], ""), "naming": naming(r["title"])}}))
    return out
