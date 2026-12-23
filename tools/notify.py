"""Open one issue when a source passes its limit, close it on recovery.

Reads HEALTH (from tools/health.py) and uses the gh command. One email per
failure, not one per run.
"""
import json
import os
import subprocess

PREFIX = "Source not answering: "


def gh(*args):
    return subprocess.run(("gh",) + args, check=True, capture_output=True, text=True).stdout


def notify(health, command=gh):
    open_issues = {i["title"]: i["number"] for i in json.loads(
        command("issue", "list", "--state", "open", "--limit", "100", "--json", "number,title"))}
    for source in health:
        title = PREFIX + source["label"]
        number = open_issues.get(title)
        if source["enabled"] and source["stale"] and number is None:
            command("issue", "create", "--title", title, "--body",
                    "Last successful check: %s\nLast error: %s" % (source["last_success"] or "never", source["error"]))
        elif number is not None and not source["error"]:
            command("issue", "close", str(number), "--comment", "Answering again, or switched off.")


if __name__ == "__main__":
    notify(json.loads(os.environ["HEALTH"]))
