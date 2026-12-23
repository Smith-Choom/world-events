"""The same targets, again and again: past cases picked and checked by hand, in data/threads.json.

Nothing here ties a case to one of today's alerts. The one link is from a statement that names a group,
in its own words, to the threads where that group appears.
"""
import json
import os
import re

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "threads.json")
# Also the short name of something that has nothing to do with Russia's security service.
_OTHER_FSB = "Financial Stability Board"


def load():
    with open(PATH, encoding="utf-8") as f:
        return json.load(f)


def newest_first(cases):
    """By the last year named; a case with no month stands first in its year."""
    def key(case):
        date = case["date"]
        return date if len(date) == 7 and date[4] == "-" else date[-4:] + "-99"
    return sorted(cases, key=key, reverse=True)


def _named(name, text):
    # Whole names, with their capital letters: "carr" and "sandworm" in running text are other things.
    return re.search(r"(?<!\w)%s(?!\w)" % re.escape(name), text) is not None


def named(data, text):
    """The threads in which a group named in the text appears, in the list's own order."""
    found = set()
    for entry in data["names"]:
        if any(_named(name, text) for name in entry["names"]):
            if entry["names"] == ["FSB"] and _OTHER_FSB in text:
                continue
            found.add(tuple(entry["units"]))
    # A unit named is narrower than its service named beside it.
    units = set()
    for group in found:
        if not any(set(other) < set(group) for other in found):
            units.update(group)
    hit = {}
    for case in data["cases"]:
        if case["unit"] in units:
            hit.setdefault(case["thread"], case.get("short"))
    return [hit[t["id"]] or t["short"] for t in data["threads"] if t["id"] in hit]
