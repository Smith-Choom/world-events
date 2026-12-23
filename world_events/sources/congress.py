"""Congress.gov: national security bills that passed a chamber, went to the President, became law or were vetoed."""
import datetime as dt
import re

from . import SourceError, policy
from .common import load_json
from ..net import FetchError
from ..util import clean, safe_url, when

NAME, LABEL, KIND, STALE_HOURS = "congress", "Congress.gov", "policy", 24
DATE_ONLY = True
HOME = "https://www.congress.gov/"
API = "https://api.congress.gov/v3/bill/%d"
SUBJECTS = ("International Affairs", "Armed Forces and National Security")
TYPES = {"HR": "H.R.", "S": "S.", "HJRES": "H.J.Res.", "SJRES": "S.J.Res."}
VETOES = ("vetoed", "override_passed", "override_failed")
POINTS = dict({"law": 30, "sent": 30, "passed": 15}, **{v: 30 for v in VETOES})
PAGE, MAX_PAGES, MAX_LOOKUPS = 250, 12, 100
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


def _bill(b, since):
    kind, number = str(b["type"]).upper(), str(b["number"])
    action = b["latestAction"]
    day, text = policy.date(action["actionDate"]), clean(action["text"], 300)
    if kind not in TYPES or not number.isdigit() or not day or day < since:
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
    congress = ((ctx.now - dt.timedelta(days=2)).year - 1789) // 2 + 1
    since = (ctx.now - dt.timedelta(days=8)).strftime("%Y-%m-%d")
    bills, offset, newest, problems = {}, 0, None, []
    halted = False  # after one timeout nothing more is asked
    for _ in range(MAX_PAGES):
        try:
            data = load_json(ctx.fetch(API % congress + "?format=json&limit=%d&offset=%d&sort=updateDate+desc"
                                       "&fromDateTime=%sT00:00:00Z" % (PAGE, offset, since), headers=headers)[1])
        except FetchError as exc:
            if not (exc.timed_out and offset):
                raise
            halted = True
            problems.append("the list of bills was cut short by a timeout")
            break
        found = data.get("bills") if isinstance(data, dict) else None
        if not isinstance(found, list) or (not found and not offset):
            raise SourceError("list of bills is empty or not the expected shape")
        for b in found:
            try:
                newest = max(newest or "", policy.date(b["latestAction"]["actionDate"]) or "") or None
                c = _bill(b, since)
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if c:  # the list can name a bill twice
                bills.setdefault((c["kind"], c["number"]), c)
        offset += PAGE
        if len(found) < PAGE:
            break
    else:
        problems.append("more updated bills than one run reads")
    if newest is None:
        raise SourceError("unexpected shape")
    # A procedural note after a veto does not mention it, and must neither drop the bill nor read as passage.
    for r in previous.get("records", []):
        key = (r["kind"], r["number"])
        if r["status"] in VETOES + ("law",) and r["day"] >= since and (key not in bills or bills[key]["status"] == "passed"):
            bills[key] = {k: r[k] for k in ("kind", "number", "title", "day", "action", "status")}

    known = dict(previous.get("subjects", {}))
    subjects, records, lookups, missed = {}, [], 0, 0
    for c in bills.values():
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
                subject = {"area": area, "link": safe_url(detail.get("legislationUrl")) or HOME}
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
    if missed:
        problems.append("the subject of %d bills could not be read yet" % missed)
    out = {"records": records, "subjects": subjects, "newest": policy.midnight(newest)}
    if problems:
        out["problem"] = "; ".join(problems)
    return out


def clean_data(data):
    def one(r):
        link = safe_url(r["link"])
        if not (link and policy.date(r["day"]) and r["kind"] in TYPES and r["status"] in POINTS
                and r["area"] in SUBJECTS):
            return None
        return {"id": clean(r["id"], 40), "kind": r["kind"], "number": str(int(r["number"])),
                "title": clean(r["title"], 250), "day": r["day"], "action": clean(r["action"], 300),
                "status": r["status"], "area": r["area"], "link": link}
    subjects = {}
    saved = data.get("subjects") if isinstance(data, dict) else None
    for key, v in (saved.items() if isinstance(saved, dict) else ()):
        if isinstance(v, dict) and safe_url(v.get("link")):
            subjects[clean(key, 40)] = {"area": clean(v.get("area"), 80), "link": v["link"]}
    return {"records": policy.cleaned(data, one), "subjects": subjects}


def note(data, now):
    return "National security subjects only. A bill filed under another subject, such as Energy, is missed."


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
                             "action": r["action"], "action_date": r["day"], "subject": r["area"]}}))
    return out
