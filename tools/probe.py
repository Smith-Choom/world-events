"""Ask every source once and print status, size and newest record time.

Prints nothing from a key or a request header. Run with: python3 tools/probe.py
"""
import datetime as dt
import email.utils
import io
import json
import os
import platform
import re
import sys
import time
import zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from world_events import net  # noqa: E402

UTC = dt.timezone.utc


def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%d %H:%MZ")


def stamp(text):
    return iso(dt.datetime.fromisoformat(text.replace("Z", "+00:00")))


def rss_newest(body):
    dates = [email.utils.parsedate_to_datetime(e.text.strip())
             for e in ET.fromstring(body).iter() if e.tag == "pubDate" and e.text]
    return "%s (%d items)" % (iso(max(dates)), len(dates))


def cloudflare(body):
    rows = json.loads(body)["result"]["annotations"]
    return "%s (%d)" % (stamp(max(r["startDate"] for r in rows)), len(rows))


def ioda(body):
    rows = json.loads(body)["data"]
    return "%s (%d alerts)" % (iso(dt.datetime.fromtimestamp(max(r["time"] for r in rows), UTC)), len(rows))


def ioda_entities(body):
    return "no times (%d places)" % len(json.loads(body)["data"])


def mastodon(body):
    rows = json.loads(body)
    return "%s (%d posts)" % (stamp(max(r["created_at"] for r in rows)), len(rows))


def gdelt_list(body):
    return stamp_gdelt(re.search(r"/(\d{14})\.gkg\.csv\.zip", body.decode()).group(1))


def stamp_gdelt(s):
    return iso(dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=UTC))


def gdelt_zip(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        info = z.infolist()[0]
        return "%s (%d bytes unzipped)" % (stamp_gdelt(info.filename[:14]), info.file_size)


def state_dept(body):
    rows = json.loads(body)
    return "%s (%d)" % (stamp(max(r["Updated"] for r in rows)), len(rows))


def fedreg(body):
    rows = json.loads(body)["results"]
    return "%s (date only, %d)" % (max(r["publication_date"] for r in rows), len(rows))


def kev(body):
    rows = json.loads(body)["vulnerabilities"]
    return "%s (date only, %d)" % (max(r["dateAdded"] for r in rows), len(rows))


def congress(body):
    row = json.loads(body)["bills"][0]
    return "%s (updateDate)" % row["updateDate"]


def sources(token):
    now = int(time.time())
    day = now - 86400
    base = "https://api.ioda.inetintel.cc.gatech.edu/v2/"
    cf_headers = {"Authorization": "Bearer " + token} if token else {}
    mil = "https://www.%s/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=%d&max=10"
    return [
        ("Cloudflare Radar" + ("" if token else " (no key)"),
         "https://api.cloudflare.com/client/v4/radar/annotations/outages?dateRange=7d&format=json", cf_headers, cloudflare),
        ("IODA country alerts", base + "outages/alerts?from=%d&until=%d&entityType=country&limit=5000" % (day, now), {}, ioda),
        ("IODA region alerts", base + "outages/alerts?from=%d&until=%d&entityType=region&limit=5000" % (day, now), {}, ioda),
        ("IODA region list", base + "entities/query?entityType=region&limit=10000", {}, ioda_entities),
        ("NetBlocks (Mastodon API)",
         "https://mastodon.social/api/v1/accounts/109301561821223073/statuses?limit=40&exclude_reblogs=true", {}, mastodon),
        ("NetBlocks (Mastodon RSS)", "https://mastodon.social/@netblocks.rss", {}, rss_newest),
        ("GDELT file list", "https://data.gdeltproject.org/gdeltv2/lastupdate.txt", {}, gdelt_list),
        ("GDELT GKG file", None, {}, gdelt_zip),
        ("State advisories", "https://cadataapi.state.gov/api/TravelAdvisories", {}, state_dept),
        ("Federal Register",
         "https://www.federalregister.gov/api/v1/documents.json?conditions%5Btype%5D%5B%5D=PRESDOCU&order=newest&per_page=40",
         {}, fedreg),
        ("CISA KEV", "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json", {}, kev),
        ("CISA KEV GitHub copy",
         "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json", {}, kev),
        ("Congress.gov (DEMO_KEY)", "https://api.congress.gov/v3/bill/119?format=json&limit=1&sort=updateDate+desc",
         {"X-Api-Key": "DEMO_KEY"}, congress),
        ("USNI News", "https://news.usni.org/feed", {}, rss_newest),
        ("Navy feed", mil % ("navy.mil", 1067), {}, rss_newest),
        ("Air Force feed", mil % ("af.mil", 1), {}, rss_newest),
        ("War Department feed (refused at home)", mil % ("war.gov", 945), {}, rss_newest),
        ("White House actions feed", "https://www.whitehouse.gov/presidential-actions/feed/", {}, rss_newest),
    ]


def main():
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    print("probe at %s, Python %s" % (iso(dt.datetime.now(UTC)), platform.python_version()))
    print("| Source | Status | Bytes | Seconds | Newest record |")
    print("|---|---|---|---|---|")
    gkg_url = None
    for name, url, headers, newest in sources(token):
        url = url or gkg_url
        start, size, status, detail = time.monotonic(), "-", "-", "-"
        try:
            if url is None:
                raise net.FetchError("no file list to take the address from")
            status, body = net.fetch(url, headers=headers, max_bytes=25 * 1024 * 1024)
            size = len(body)
            if name == "GDELT file list":
                found = re.search(r"http://(data\.gdeltproject\.org/gdeltv2/\d{14}\.gkg\.csv\.zip)", body.decode())
                gkg_url = "https://" + found.group(1) if found else None
            detail = newest(body)
        except net.FetchError as exc:
            status, detail = exc.status or "failed", str(exc)
        except Exception as exc:  # a changed format must not stop the probe
            detail = "unexpected answer (%s)" % type(exc).__name__
        print("| %s | %s | %s | %.1f | %s |" % (name, status, size, time.monotonic() - start, detail), flush=True)


if __name__ == "__main__":
    main()
