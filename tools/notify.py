"""Open one issue when a source passes its limit, or when the page is not published; close it on recovery.

Reads HEALTH (from tools/health.py), BUILD and DEPLOY (how those jobs ended) and
uses the gh command. One email per failure, not one per run.
"""
import datetime as dt
import json
import os
import subprocess

QUIET_HOURS = 24  # a source that comes and goes must not open an issue each time
PREFIX = "Source not answering: "
UNPUBLISHED = "Page not published"
RUNS_BEFORE = 2  # so many runs before this one must have failed too: a single bad run mends itself
BOT = "github-actions[bot]"  # who the workflow's own token writes as
# Every page of the open issues the workflow opened; anyone else's are never touched.
LISTING = ("api", "--paginate",
           "repos/{owner}/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100",
           "--jq", ".[] | select(.pull_request | not) | {number, title, user: .user.login}")

EARLIER = ("api", "repos/{owner}/{repo}/actions/workflows/publish.yml/runs?status=completed&per_page=%d" % RUNS_BEFORE,
           "--jq", ".workflow_runs[].conclusion")


def gh(*args):
    return subprocess.run(("gh",) + args, check=True, capture_output=True, text=True).stdout


def _long(source, now):
    last = source["last_success"]
    return not last or now - dt.datetime.fromisoformat(last.replace("Z", "+00:00")) > dt.timedelta(hours=QUIET_HOURS)


def _open(command):
    listed = [json.loads(line) for line in command(*LISTING).splitlines() if line.strip()]
    return {i["title"]: i["number"] for i in listed if i["user"] == BOT}


def notify_page(published, command=gh):
    number = _open(command).get(UNPUBLISHED)
    if published and number is not None:
        command("issue", "close", str(number), "--comment", "Published again.")
    elif not published and number is None:
        earlier = command(*EARLIER).split()
        if len(earlier) == RUNS_BEFORE and "success" not in earlier:
            command("issue", "create", "--title", UNPUBLISHED, "--body",
                    "The last %d runs did not publish the page. Their logs are under Actions." % (RUNS_BEFORE + 1))


def notify(health, command=gh, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    open_issues = _open(command)
    for source in health:
        title = PREFIX + source["label"]
        number = open_issues.get(title)
        if source["enabled"] and source["stale"] and _long(source, now) and number is None:
            command("issue", "create", "--title", title, "--body",
                    "Last successful check: %s\nLast error: %s" % (source["last_success"] or "never", source["error"]))
        elif number is not None and not source["error"]:
            command("issue", "close", str(number), "--comment", "Answering again, or switched off.")


if __name__ == "__main__":
    built = os.environ["BUILD"] == "success"
    notify_page(built and os.environ["DEPLOY"] == "success")
    if built:  # a build that failed says nothing about the sources
        notify(json.loads(os.environ["HEALTH"]))
