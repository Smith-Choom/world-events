# Proposal for version 1

Status: waiting for approval. Nothing here is built. Facts about the sources are in [SOURCES.md](SOURCES.md).

## 1. Stack
**Recommended: Python, standard library only, writing plain HTML.** One command fetches, matches, ranks and writes a folder; GitHub Actions publishes that folder. No packages to update, so there is little to break when nobody looks at it for a year. A small hand-written script in the page handles time display, preferences and the "this page is old" warning.

**Runner-up: Node with a static site generator such as Astro.** Nicer for a complex page, but brings hundreds of packages and regular breaking updates.

- Schedule: `17,47 * * * *`. GitHub [warns](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) that runs at the top of the hour can be late or dropped, so any single run may still be missed.
- Cost: standard runners are [free for public repositories](https://docs.github.com/en/billing/concepts/product-billing/github-actions).
- Publishing: a [custom Pages workflow](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages), which makes no commits and is exempt from the [10 builds an hour limit](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).
- Map (second): an inline drawing from public domain Natural Earth shapes. No map service, so no outside requests from the reader's browser.

## 2. Event schema

| Field | Meaning |
|---|---|
| `id` | stable: source plus the source's own id, or place plus start time |
| `kind` | outage, advisory, exploited_flaw, presidential, congress |
| `title` | the source's words, or a fixed template filled with source values |
| `places` | list of `{country (ISO), region, name}`; may be empty |
| `started`, `ended`, `updated` | UTC; `ended` empty means still going or unknown |
| `time_precision` | `minute` or `date`. A date is never shown as a time |
| `cause` | `null`, or `{quote, said_by, link}` |
| `confidence` | signal_only, single_source, multiple_sources |
| `reports` | every source record behind it: `{source, origin, link, time, values}` |
| `related_news` | `{headline, outlet, link, seen}`; never used for cause, confidence or score |
| `score` | total and its parts |

**Cause rule.** Only four pieces of code may fill `cause`, each copying from one named field:
- Cloudflare: `outageCause` (not UNKNOWN), with `linkedUrl`
- NetBlocks: the exact clause from the post
- State: the "due to ..." sentence
- CISA: `shortDescription`, labelled "What the flaw is", not "cause"

`quote`, `said_by` and `link` are all required or the build fails. Otherwise the page says "No explanation found yet".

NetBlocks words such as "amid" describe what was happening at the time, not proof. The page therefore shows "NetBlocks says:" and the quote, never "Cause: storm".

**Times.** Stored in UTC, shown in both, using the standard time zone database so daylight saving is handled: `Dec 21, 11:22 AM Eastern (16:22 UTC)`.

### Real examples
```json
[
 {"id":"netblocks:117825216803643062","kind":"outage",
  "title":"Internet connectivity down across western Washington state, including Seattle",
  "places":[{"country":"US","region":"Washington","name":"Western Washington"}],
  "started":"2026-12-21T16:22:09Z","ended":null,"updated":"2026-12-21T16:22:09Z","time_precision":"minute",
  "cause":{"quote":"amid widespread power outages as a winter storm brings strong winds","said_by":"NetBlocks","link":"https://mastodon.social/@netblocks/117825216803643062"},
  "confidence":"single_source",
  "reports":[{"source":"netblocks","origin":"netblocks","link":"https://mastodon.social/@netblocks/117825216803643062"}],
  "related_news":[{"headline":"Hundreds of thousands lose power in Pacific north-west amid heavy rain and snow","outlet":"theguardian.com"}],
  "score":{"total":50,"base":40,"fresh":10}},

 {"id":"ioda:region:2951:2026-12-21T16:35Z","kind":"outage",
  "title":"Plateau, Nigeria: visible networks at 16% of normal",
  "places":[{"country":"NG","region":"Plateau","name":"Plateau, Nigeria"}],
  "started":"2026-12-21T16:35:00Z","ended":null,"time_precision":"minute",
  "cause":null,"confidence":"signal_only",
  "reports":[{"source":"ioda","origin":"ioda","values":{"feed":"bgp","value":28,"normal":176}}],
  "related_news":[],"score":{"total":45,"base":20,"depth":15,"fresh":10}},

 {"id":"congress:119-s-1744:2026-12-18","kind":"congress",
  "title":"PORCUPINE Act: Presented to President","places":[],
  "started":"2026-12-18","time_precision":"date","cause":null,"confidence":"single_source",
  "reports":[{"source":"congress","origin":"congress","link":"https://www.congress.gov/bill/119th-congress/senate-bill/1744"}],
  "related_news":[],"score":{"total":30,"base":30,"fresh":0}}
]
```
For NetBlocks, `started` is the time of the post and the page says "reported at", because posts do not give a start time.

## 3. Confidence
- **Signal only:** IODA alone. A machine saw a drop; nobody has said what it is.
- **Single source:** one organisation has reported it.
- **Multiple sources:** at least two different *origins* agree on place and time. IODA plus NetBlocks counts, because they measure separately.

**Repeats are not extra sources.** Each report records its `origin`. A Cloudflare entry whose link points to NetBlocks has the origin NetBlocks. News articles never count, however many there are: twenty papers printing one agency story would look like twenty sources. The label describes agreement that it *happened*, not agreement on why, and the page says so.

## 4. Same event, or only related?
**Same event** (merged into one alert) when all are true:
1. Both are outage reports from Cloudflare, IODA or NetBlocks.
2. Same country, and the same region or network when both name one.
3. Start times within 12 hours, or one falls inside the other. In testing IODA and NetBlocks times differed by 3 to 12 hours for the same outage.

Two IODA regions are grouped only if they are in one country **and overlap in time**. Policy items never merge with outages. CISA additions are one alert per day.

**Possibly related** news, all required:
1. The article's most-mentioned country is the alert's country, and it names the same region when the alert has one.
2. Seen from 6 hours before the start to 24 hours after.
3. For outages, both GDELT's topic tag and the headline are about power, internet, telecom or cyber.

At most three, one per near-identical headline, in a separate box below the facts: "Possibly related. Matched by place, time and topic only. We have not confirmed a connection." The third rule goes beyond place and time because without it an unexplained Nigerian outage would have sat beside a terrorism warning, which implies a cause.

## 5. What counts as an alert, and ranking
### IODA filter
Show a drop only if it is below 80% of normal, lasts an hour or more, has a normal value of at least 40, is not from `merit-nt`, and is not one of five or more countries changing in the same minute. If that last rule fires, the page says "IODA appears to have a measurement problem". These limits come from one small sample and should be reviewed after two weeks.

### Score: add the points

| Part | Points |
|---|---|
| **Base** | Reported outage 40. Bill became law or sent to the President 30; passed a chamber 15. National security presidential document 30, other 5. Exploited flaws 25. Outage signal 20. Advisory *changed* to Level 4: 30, Level 3: 25, Level 2: 10, Level 1: 5 |
| **Extent** | Whole country 20, several regions 10 |
| **Depth** | 25% of normal or less 15; 50% or less 10 |
| **Urgency** | Fix due within 3 days 5; known ransomware use 10 |
| **Agreement** | Multiple sources 15 |
| **Fresh** | Started in the last 24 hours 20; in the last 72 hours, or still going, 10 |

After 7 days an item leaves the list unless still going; long-running ones move to their own short list. Items under 20 are not shown. If signals share the main list they are capped at 45. Each alert has a "Why is this here?" line showing its sum.

### What it would have shown on 2026-12-23
Everything in one list, exactly as the test code scored it:

| # | Points | Alert | Honest view |
|---|---|---|---|
| 1 | 50 | Western Washington outage (NetBlocks) | Good: explained |
| 2 | 45 | Signal: Plateau, Nigeria at 16%, still going | Interesting, unexplained |
| 3 | 45 | Signal: four Venezuelan states dipping repeatedly | Interesting, unexplained |
| 4 | 45 | Signal: two Argentine provinces | **Rubbish.** Far apart and not at the same time; the overlap rule was added because of this |
| 5 | 45 | Signal: two Zimbabwean provinces, 5 hours, over | Fair |
| 6 | 40 | Signal: Galapagos, 5 hours, over | Minor |
| 7 | 40 | CISA: 2 flaws, Apple and ServiceNow | Good |
| 8 | 35 | United Arab Emirates advisory, Level 3 | **Unknown.** Updated 12-20, but one download cannot show whether the level changed |
| 9 | 30 | Signal: Hong Kong Eastern district | Rubbish |
| 10 | 30 | Signal: Laghouat, Algeria, 2 hours, over | Rubbish |

Seven of ten are unexplained signals, the very problem this project is meant to fix. **So signals should get their own list, below the explained alerts.** The main list would then have been: Washington outage 50, CISA 12-22 40, UAE 35 (if the level changed), CISA 12-18 30, CISA 12-17 30, PORCUPINE Act 30. Six items on a quiet day, half of them CISA.

Limits of this test: Cloudflare was missing, and only four bills were checked for subject.

## 6. Memory between runs

| Option | For | Against |
|---|---|---|
| **Read back the published site** (recommended) | No commits, no write access to the repository, visible to anyone | A bad publish could damage it |
| **Actions cache** (recommended as the spare) | Simple | [Removed after 7 days unused](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) |
| Artifacts | Kept up to 90 days | More steps to find the last good one |
| Force-pushed data branch | Easy to inspect | The job that reads untrusted feeds would need write access to the code |

The site publishes `state.json`: advisory levels, open outages, items seen, last success per source. All of it is public data. It is checked before use, and a run that cannot read it uses the cached copy.

**If both are lost:** the run records today as the new starting point, reports no advisory "changes", and says on the page "History was reset on (date)". The first run ever does the same.

## 7. Failures and staleness
- Each source runs alone with a 30-second limit and one retry. If it fails, its last good data stays, marked with its age.
- A source is also treated as failed if it answers with nothing or an unexpected shape.

| Source | Warn when last success is older than |
|---|---|
| Cloudflare, IODA, NetBlocks, GDELT, military news | 3 hours |
| State, CISA, Federal Register, Congress | 24 hours |
| The whole page | 2 hours |

- The whole-page warning is worked out in the reader's browser, so it appears even if GitHub has stopped running the job. It uses words and a symbol, not only colour.
- "Quiet" is not "broken": NetBlocks posts 3 to 4 times a week, so its newest post date is shown separately from its last successful check.
- **Telling the owner:** when a source passes its limit, the job opens one GitHub issue and closes it on recovery. That gives one email, not 48 a day. If the whole job fails, GitHub can [email](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs) the person who created the schedule, if those notifications are on.
- **60 days:** GitHub [turns off schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) in public repositories after 60 days without activity. A separate monthly job commits a one-line date file: 12 tiny commits a year. It reads no feeds. If it fails, it opens an issue too.

## 8. Security
- All feed text is escaped on output. No feed HTML is ever used. Hidden and direction-changing characters are removed and lengths are capped.
- Links: `https` only (and `http` for news articles), with a real host name; anything else becomes plain text. Links open with `rel="noopener noreferrer"`.
- Content security policy: own files only, no inline script, no outside requests. GitHub Pages cannot set headers, so it goes in a `meta` tag, which cannot block other sites from framing the page.
- Keys: GitHub Secrets, given only to the fetch step. Both are sent as request headers, never in an address (tested for Congress.gov with `X-Api-Key`), and error messages are cleaned before logging.
- Workflow permissions start at read-only. Only the publish job gets `pages: write` and `id-token: write`; only the notice job gets `issues: write`; only the monthly job gets `contents: write`.
- Actions are [pinned to full commit hashes](https://docs.github.com/en/actions/reference/security/secure-use).
- Downloads have size limits, including after unzipping.
- Preferences and read marks stay in the reader's browser. No analytics, cookies or outside fonts.

## 9. Left out of version 1
Flight tracking, accounts, paid services, ThousandEyes, AI summaries, non-English news, email or phone alerts, and history beyond the current list.

## 10. Open risks
1. Sources may refuse GitHub's servers. Tested first, with a probe job.
2. Cloudflare has not been seen live. Its cause codes matter most to the goal.
3. IODA limits are tuned on a small sample; its past multi-day downtime will recur.
4. Finding a place name in NetBlocks text can fail. Then the post is shown without a place, never with a guess.
5. Cloudflare data is non-commercial. The site must stay free of ads.
6. The national security word list for presidential documents will miss some and catch some wrongly.

## 11. Test plan for step 5
- **Matching:** saved real records for the Washington, Paraguay, Pavlodar and Sri Lanka outages must merge or stay apart as expected; the two Argentine provinces must not group; the Nigerian terrorism headline must not appear.
- **Cause:** no alert without a quote, name and link; `UNKNOWN` must show "No explanation found yet"; news must never fill it.
- **False alarms:** the saved 62-country IODA burst must produce no alerts and one notice.
- **Failed sources:** each source in turn times out, returns 403, returns nothing, or returns broken data; the page must still publish.
- **Stale data:** a page built with old times must warn, including with the schedule stopped.
- **State:** missing, damaged and first-run state must not create false advisory changes.
- **Time:** both daylight saving changes, and date-only items.
- **Safety:** hostile headlines (`<script>`, `javascript:` links, reversed text) must appear as harmless text; the finished site and logs are searched for both keys.
- **Reading:** keyboard use, 200% zoom, and no meaning carried by colour alone.
