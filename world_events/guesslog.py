"""Copy the guesses in the state file into a file the repository keeps, one short line each.

    python3 -m world_events.guesslog .state/state.json data/guesses.json

The monthly commit runs this, so a lost state file costs at most a month of guesses.
"""
import json
import sys

from . import state
from .guess import clean_history


def merge(kept, new):
    """The kept copy with what is new. A first guess, once copied, is never replaced."""
    out = clean_history(kept)
    for key, row in clean_history(new).items():
        old = out.get(key)
        if old:
            if row["f"] != old["f"]:  # the state was lost in between, so this is a later guess
                row = dict(row, l=row.get("l") or row["f"], f=old["f"])
            first = old.get("b", old["v"])
            row = dict(old, **row)
            row.pop("b", None)
            if first != row["v"]:
                row["b"] = first
        out[key] = row
    return out


def lines(history):
    rows = ["%s: %s" % (json.dumps(k), json.dumps(v, ensure_ascii=False, separators=(",", ":")))
            for k, v in sorted(history.items(), key=lambda kv: (kv[1]["f"][0], kv[0]))]
    return "{\n" + ",\n".join(rows) + "\n}\n"


def main(source, target):
    try:
        with open(source, "rb") as f:
            found = state.parse(f.read(state.MAX_STATE + 1))
    except (OSError, ValueError):
        found = None
    if not found:
        print("guesses: no usable state file, nothing copied")
        return
    try:
        with open(target, encoding="utf-8") as f:
            kept = json.load(f)
    except FileNotFoundError:
        kept = {}
    # A damaged kept copy stops the run here rather than being written over.
    out = merge(kept, found["guesses"])
    with open(target, "w", encoding="utf-8") as f:
        f.write(lines(out))
    print("guesses: %d kept" % len(out))


if __name__ == "__main__":
    main(*sys.argv[1:3])
