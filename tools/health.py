"""One line of JSON about each source, for the notice job."""
import json
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    sources = json.load(f)["sources"]
print(json.dumps([{k: s[k] for k in ("label", "enabled", "stale", "error", "last_success")} for s in sources],
                 separators=(",", ":")))
