"""Open one issue when a source passes its limit, close it on recovery.

Reads HEALTH (from tools/health.py) and uses the gh command. One email per
failure, not one per run.
"""
import datetime as dt
import json
import os
import subprocess

QUIET_HOURS = 24  # a source that comes and goes must not open an issue each time
PREFIX = "Source not answering: "
BOT = "github-actions[bot]"  # who the workflow's own token writes as
# Every page of the open issues the workflow opened; anyone else's are never touched.
LISTING = ("api", "--paginate",
           "repos/{owner}/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100",
           "--jq", ".[] | select(.pull_request | not) | {number, title, user: .user.login}")


def gh(*args):
    return subprocess.run(("gh",) + args, check=True, capture_output=True, text=True).stdout


def _long(source, now):
    last = source["last_success"]
    return not last or now - dt.datetime.fromisoformat(last.replace("Z", "+00:00")) > dt.timedelta(hours=QUIET_HOURS)


def notify(health, command=gh, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    listed = [json.loads(line) for line in command(*LISTING).splitlines() if line.strip()]
    open_issues = {i["title"]: i["number"] for i in listed if i["user"] == BOT}
    for source in health:
        title = PREFIX + source["label"]
        number = open_issues.get(title)
        if source["enabled"] and source["stale"] and _long(source, now) and number is None:
            command("issue", "create", "--title", title, "--body",
                    "Last successful check: %s\nLast error: %s" % (source["last_success"] or "never", source["error"]))
        elif number is not None and not source["error"]:
            command("issue", "close", str(number), "--comment", "Answering again, or switched off.")


if __name__ == "__main__":
    notify(json.loads(os.environ["HEALTH"]))
