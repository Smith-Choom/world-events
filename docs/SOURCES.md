# Source tests

Tested 2026-12-23 from a home connection, with a plain generic client name, and the same day [from a GitHub Actions runner](#from-githubs-servers). Trimmed records are in [`samples/`](samples/).

| # | Source | Result | Says why? |
|---|---|---|---|
| 1 | Cloudflare Radar outages | **Waiting for the key** | Yes, a fixed cause code plus a link |
| 2 | IODA | **Works, but needs heavy filtering** | Never |
| 3 | NetBlocks on Mastodon | **Works; best source of explanations** | Usually, in its own words |
| 4 | GDELT raw files | **Works for headlines only** | No |
| 4b | GDELT DOC API | **Failed** all three times | n/a |
| 5 | War Department RSS | **Blocked** (403) | n/a |
| 6 | State Department advisories | **Works** | Yes ("due to ...") |
| 7 | Federal Register | **Works, but days late** | Title only |
| 8 | Congress.gov | **Works** with the public demo key; own key needed | Title and latest action |
| 9 | CISA KEV | **Works** | Describes the flaw, not who is attacking |

## 1. Cloudflare Radar outages
- `GET https://api.cloudflare.com/client/v4/radar/annotations/outages?dateRange=7d&format=json`. Without a token: 400, error 9106. The address is right; no live record has been seen.
- Token: a custom token with Account > Radar > Read ([docs](https://developers.cloudflare.com/radar/get-started/first-request/)).
- Cause: `outage.outageCause`, one of 17 codes including CABLE_CUT, GOVERNMENT_DIRECTED, MILITARY_ACTION, POWER_OUTAGE, WEATHER and UNKNOWN. Evidence link: `linkedUrl` (may be null). Places: ISO two-letter codes in `locations`, free text in `scope`. Times: UTC. ([API reference](https://developers.cloudflare.com/api/resources/radar/subresources/annotations/subresources/outages/methods/get/))
- Limit: [1,200 requests per 5 minutes](https://developers.cloudflare.com/fundamentals/api/reference/limits/). Paging: `limit`, `offset`.
- Licence: [CC BY-NC 4.0](https://developers.cloudflare.com/radar/). Attribution required, non-commercial only.

## 2. IODA
- `GET https://api.ioda.inetintel.cc.gatech.edu/v2/outages/alerts?from=<unix>&until=<unix>&entityType=country|region&limit=5000`. No key. 200 in under a second in every request; about 15 KB for countries over 24 hours, 166 KB for regions over 48 hours.
- Times: Unix seconds, UTC. Places: ISO two-letter country codes. Region records give a number and a name but **no country**; `/v2/entities/query?entityType=region` (870 KB, 4,884 regions) supplies it.
- Cause: no such field.
- `/alerts` returns only changes of state. An outage that began before the window is missing from it, so the current state must be remembered or a longer window requested.
- **Most "critical" alerts are not outages.** Over 11 sampled days there were 830 for countries:
  - 546 were in groups where five or more countries changed in the same minute. On 2026-12-21 at 17:00Z, 62 did. Andorra was "critical" with 300 of 307 routes present. This looks like a measurement fault, not 60 outages.
  - 195 came from the `merit-nt` feed, which flapped all day for Germany and Puerto Rico.
  - 75 more were at 80% or more of normal.
  - 14 were left.
- Check against eight places where NetBlocks reported an outage: at country level IODA dropped below 80% for four (Paraguay, Cote d'Ivoire, Sri Lanka, Guam) and not for Colombia, Kazakhstan, Ukraine or Morocco. Regional data added Pavlodar (Kazakhstan) and Odessa (Ukraine). It showed no drop below 80% for western Washington on 2026-12-21.
- Terms: none found in the API documentation. Credit IODA, Georgia Tech, and link to it.
- Every request worked, but they cover only about 8 minutes, so its reported multi-day downtime is untested.
- The window matters: a Nigerian outage still open at 11:37 AM Eastern was gone from the same 48-hour request at 11:40 AM, because its start had slid out of the window.

## 3. NetBlocks
- The [NetBlocks contact page](https://netblocks.org/contact) links to `https://mastodon.social/@netblocks`. The account's link back to netblocks.org is verified by Mastodon.
- `GET https://mastodon.social/api/v1/accounts/109301561821223073/statuses?limit=40&exclude_reblogs=true`: 200, 0.1 s, 198 KB. RSS also works: `https://mastodon.social/@netblocks.rss` (41 KB). One connection to mastodon.social failed and then worked on retry, so the RSS feed is a useful fallback.
- Newest post 2026-12-21 16:22Z. About 3 to 4 posts a week, so silence is normal.
- Times: UTC. Places: in the text only, sometimes as a hashtag. A country and region name list is needed.
- Cause: in the text, worded carefully ("amid", "corresponding to", "attributed to ... per the operator"). It must be quoted, not turned into a cause code.
- Limit: 300 requests per 5 minutes (response header). robots.txt allows these paths for general clients. The NetBlocks site says "All rights reserved", so show a short quote and a link.

## 4. GDELT
- `http://data.gdeltproject.org/gdeltv2/lastupdate.txt` redirects to https; use https directly. New files every 15 minutes, posted about 10 minutes before the time in their name.
- Fetch the files themselves from `https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/`: the same store, and a missing file is not cached there (see PROPOSAL.md).
- Sizes per 15 minutes (zipped): events 50 to 85 KB, mentions 120 to 130 KB, GKG 4.4 to 6.7 MB (about 17 MB unzipped, about 1,300 articles).
- **Only GKG is needed.** It has the headline, link, places and themes. Events has no headline. Mentions only counts coverage.
- Cost: two files a run, about 11 MB and a few seconds; about 550 MB a day of downloads, none of it kept.
- Places: FIPS country codes (not ISO: `UP` is Ukraine, `RS` is Russia) plus state codes and coordinates. Times: UTC, the time GDELT saw the article, not the time of the event.
- Noise, on real files:

| Test | Articles in 1 hour | Same place | + topic + headline word | Relevant |
|---|---|---|---|---|
| Seattle storm, 12-21 | 5,639 | 25 | 5 | 5 (one about neighbouring Oregon) |
| Paraguay blackout, 12-09 | 5,141 | 6 | 1 | 1 |
| Colombia (Tigo), 12-15 | 5,297 | 9 | 0 | 0 |
| Nigeria, 12-23 | 5,274 | 59 | 0 | 0 |
| Venezuela, 12-23 | 5,274 | 13 | 1 | 0 (a story about the US) |

- Place and time alone is misleading: the one article naming Nigeria's Plateau state, where a signal was open, was headlined "US warning on possible terrorist attacks must be taken seriously".
- It can answer "possibly related" for big stories in places with English-language news. For small outages it will usually, and correctly, find nothing.
- DOC API: connection reset on three tries over about 5 minutes, spaced apart. Do not use it.
- Terms: free for any use, with a credit and link ([terms](https://www.gdeltproject.org/about.html)).

## 5. War Department RSS
- Both addresses, and the old defense.gov one, return 403 "Access Denied" to a plain client. Not worked around.
- Feeds that do answer the same plain client:
  - [Navy](https://www.navy.mil/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=1067&max=10) and [Air Force](https://www.af.mil/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=1&max=10): official, mostly public relations. Their robots.txt files return 403, so their crawling rules could not be read.
  - [DVIDS](https://www.dvidshub.net/rss/news): official, very high volume, mostly base news.
  - [USNI News](https://news.usni.org/feed): the independent U.S. Naval Institute, not government. The most useful by far (strikes, deployments, carrier movements). Its robots.txt allows general clients.
  - The Central Command feed answers but was empty.

## 6. State Department advisories
- `GET https://cadataapi.state.gov/api/TravelAdvisories`: 200, 0.7 s, 493 KB, 218 records, no paging, no key. Two downloads minutes apart were identical.
- Newest: 2026-12-20 19:00 -05:00, which is midnight UTC on 12-21. Treat it as a date.
- Level: in `Title`. **The record does not say what the level was before** (2 of 218 say anything about it), so changes can only be found by comparing runs.
- `Category` uses FIPS-style codes, not ISO (`TD` is Trinidad here, Chad in ISO). Use the three-letter ISO code in `Link`; 2 of 218 lack one.
- Cause: the first sentence of `Summary` ("due to terrorism and armed conflict").
- US government work. No published terms or limit found for this address.

## 7. Federal Register
- `GET https://www.federalregister.gov/api/v1/documents.json?conditions[type][]=PRESDOCU&order=newest&per_page=40`: 200, 0.2 s, 17 KB, no key.
- Newest: published 2026-12-17. In the 40 records, publication followed signing by days, commonly 4 to 7. Dates only, no times.
- Many are ceremonial (Seafood Month), so a national security filter is needed.
- [White House presidential actions](https://www.whitehouse.gov/presidential-actions/feed/) has a working feed with same-day posts, and could fill the gap later.

## 8. Congress.gov
- `GET https://api.congress.gov/v3/bill/119?format=json&limit=250&sort=updateDate+desc&fromDateTime=...`: 200, 0.6 s, 164 KB. 2,081 bills were touched in a week, mostly clerical updates.
- The list has no subject. One more request per bill gives `policyArea`. Keep "International Affairs" and "Armed Forces and National Security", and only for real steps (passed, presented, became law).
- This misses some: the SECURE Grid Act is filed under "Energy".
- Limits: [5,000 requests an hour](https://github.com/LibraryOfCongress/api.congress.gov) with a key; the demo key allowed 10. The key can be sent as an `X-Api-Key` header. Dates only.

## 9. CISA Known Exploited Vulnerabilities
- `GET https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json` (linked from the catalog page): 200, 0.3 s, 2.0 MB, 1,863 records, supports `ETag`.
- Newest: 2 added 2026-12-22. Additions come in batches: 22 on 12-16.
- Dates only. No places. `knownRansomwareCampaignUse` is the only hint about attackers.
- Licence: [CC0](https://www.cisa.gov/sites/default/files/licenses/kev/license.txt); no CISA logo.
- Official [GitHub copy](https://github.com/cisagov/kev-data) had the same version and count: a good fallback.

## From GitHub's servers
Run 2026-12-23 17:33Z by the hand-started [probe workflow](../.github/workflows/probe.yml) on `ubuntu-24.04`, Python 3.12.3, client name `world-events/1.0`. **Nothing was blocked.**

| Source | Stage | From GitHub | Status | Bytes | Newest record |
|---|---|---|---|---|---|
| Cloudflare Radar, no key | now (off) | Reached; needs the key | 400 | - | not seen |
| IODA country alerts | now | Works | 200 | 15,078 | 12-23 16:35Z |
| IODA region alerts | now | Works | 200 | 37,078 | 12-23 16:45Z |
| IODA region list | (built in) | Works | 200 | 870,706 | 4,884 places |
| NetBlocks, Mastodon API | now | Works | 200 | 197,675 | 12-21 16:22Z |
| NetBlocks, Mastodon RSS | fallback | Works | 200 | 40,566 | 12-21 16:22Z |
| GDELT file list | now | Works | 200 | 320 | 12-23 17:30Z |
| GDELT GKG file | now | Works | 200 | 5,882,494 | 12-23 17:30Z |
| State advisories | later | Works | 200 | 493,489 | 12-21 00:00Z |
| Federal Register | later | Works | 200 | 35,461 | 12-17 (date) |
| CISA KEV | later | Works | 200 | 2,005,563 | 12-22 (date) |
| CISA KEV GitHub copy | later, fallback | Works | 200 | 2,005,563 | 12-22 (date) |
| Congress.gov, `DEMO_KEY` | later | Works | 200 | 879 | 12-23 (date) |
| USNI News | later | Works | 200 | 357,744 | 12-23 15:57Z |
| Navy feed | later | Works | 200 | 14,624 | 12-23 13:12Z |
| Air Force feed | later | Works | 200 | 12,149 | 12-22 15:30Z |
| War Department feed | not used | Answered this time | 200 | 9,854 | 12-22 22:56Z |
| White House actions feed | maybe later | Works | 200 | 509,680 | 12-21 21:29Z |

Notes from the same day:
- **War Department:** it returned 403 to every try earlier in the day. The probe's address (`war.gov`, Site=945) answered 200 both from a home connection and from GitHub an hour later. Treat it as unreliable; it is not used.
- **GDELT needs TLS 1.3.** The Python 3.9 that comes with macOS (LibreSSL 2.8) cannot connect; Python 3.14, curl and the runner can. `./run` picks a newer Python.
- **IODA's region list** returns 2,000 places unless `limit` is given.
- **Congress.gov `DEMO_KEY`** answered 429 from a home connection (allowance used up by earlier tests) and 200 from GitHub. A real key is still needed.

One success does not promise the next: sites that filter automated traffic (State, CISA, Mastodon, the military feeds) can start refusing at any time. The page says so when a source stops answering.
