"""What NetBlocks' description of its own chart adds to a post: the levels by place, and when the drop began."""
import datetime as dt
import re

from ..util import MONTHS, clean

_WORD = r"[A-ZÀ-ÞŠŽČ][\w’'-]*"
_NAME = (r"(?<![\w’'-])((?:(?:St|Mt|Ft)\. )?%s(?:(?:[ -](?:de|del|la|las|el|da|do|das|dos|du|al|upon|on|of|y))*"
         r"[ -]%s)*)" % (_WORD, _WORD))
_LEVEL = re.compile(_NAME + r" \((\d{1,3})% / (\d{1,3})%\)")
_DROP = re.compile(r"\b(?:disrupt\w*|drop\w*|declin\w*|f[ae]ll\w*|collaps\w*|outages?|loss)\b", re.I)
_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
_DATE = re.compile(r"\b(?:(%s) (\d{1,2})|(\d{1,2}) (%s))\b" % (_MONTH, _MONTH))
_LEAD = re.compile(r"^The (?:graph|chart) (?:shows|indicates|reveals|highlights) (?:that )?")
_SPLIT = re.compile(r"(?<=[.!?])(?<!\bSt\.)(?<!\bMt\.)(?<!\bU\.S\.)\s+(?=[A-Z])")
MOST = 30
LONGEST = 320


def levels(text):
    """[{name, low, then}], lowest first: the share of normal at the lowest and when NetBlocks posted."""
    found = {}
    for name, low, then in _LEVEL.findall(text):
        low, then = int(low), int(then)
        if low <= then <= 100:
            found.setdefault(clean(name, 60), {"name": clean(name, 60), "low": low, "then": then})
    rows = sorted(found.values(), key=lambda r: r["low"])
    return rows[:MOST] if len(rows) > 1 else []


def _dated(sentence, start):
    """True when the sentence gives a day in the four days up to the post."""
    for month, day, other_day, other_month in _DATE.findall(sentence):
        number = MONTHS.index((month or other_month)[:3]) + 1
        for year in (start.year, start.year - 1):
            try:
                when = dt.date(year, number, int(day or other_day))
            except ValueError:
                continue
            if -1 <= (start.date() - when).days <= 3:
                return True
    return False


def began(text, start):
    """The description's own sentence about the drop, with its day, word for word. None when there is none."""
    for sentence in _SPLIT.split(text)[1:]:
        if "-axis" in sentence or not _DROP.search(sentence) or not _dated(sentence, start):
            continue
        said = _LEAD.sub("", sentence).rstrip(" .")
        if len(said) <= LONGEST:
            return {"quote": clean(said, LONGEST), "shows": said != sentence.rstrip(" .")}
    return None


def read(text, start):
    """The chart part of a report, or None when the description adds nothing."""
    text = clean(text, 4000)
    rows, since = levels(text), began(text, start)
    if not rows and not since:
        return None
    by_place = re.search(r"\bby (?:region|city|state|province)", text, re.I)
    kind = ("towns" if re.search(r"\b(?:cities|towns)\b", text)
            else "networks" if not by_place and re.search(r"\bby (?:provider|network|operator)", text, re.I)
            else "places")
    return {"places": rows, "kind": kind, "began": since}


def checked(chart):
    """The same, read back from a saved state."""
    try:
        rows = [{"name": clean(r["name"], 60), "low": int(r["low"]), "then": int(r["then"])}
                for r in chart["places"][:MOST] if 0 <= int(r["low"]) <= int(r["then"]) <= 100]
        began_ = chart["began"]
        if began_:
            began_ = {"quote": clean(began_["quote"], LONGEST), "shows": bool(began_["shows"])}
        kind = chart["kind"] if chart["kind"] in ("networks", "towns", "places") else "places"
        return {"places": rows, "kind": kind, "began": began_} if rows or began_ else None
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None
