"""python3 -m world_events.big [--folder .state]

Reads and keeps headlines without building the page, and prints what it would show. Works while the setting is off.
"""
import argparse
import datetime as dt
import pathlib
import time

from . import run
from ..util import UTC

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent


def main():
    parser = argparse.ArgumentParser(prog="world_events.big")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--folder", default=str(ROOT / ".state"))
    args = parser.parse_args()
    for n in range(max(1, args.rounds)):
        if n:
            time.sleep(2)
        out = run.update(args.folder, dt.datetime.now(UTC).replace(microsecond=0))
    for e in out["events"]:
        print("\n%s\n%s  %s  %d outlets, %d headlines  %s" % (" + ".join(e["found_labels"]), e["started"][:16], e["area"], e["outlets"], e["headlines"],
                                                         ", ".join(p["name"] for p in e["places"]) or "no place"))
        for r in e["reports"][-6:]:
            print("   %-18s %s" % (r["origin"], r["title"]))
    s = out["status"]
    print("\nnot well read:", ", ".join(s["days_not_read"]) or "none", "\n'nothing large' may be said:",
          s["nothing_large_allowed"], "\nnot read lately:", s["outlets_not_read"])


if __name__ == "__main__":
    main()
