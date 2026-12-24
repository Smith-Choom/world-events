# Proposal for version 1

Status: **approved 2026-12-23. The first stage is built** (IODA, NetBlocks, GDELT; Cloudflare written but switched off and not yet tried on live data). Facts about the sources are in [SOURCES.md](SOURCES.md).

## Chosen
- IODA, NetBlocks and GDELT first, end to end. Cloudflare is added when its key is in.
- Explained alerts first; unexplained signals in their own short list below.
- "Possibly related" news only when place, time **and** topic all fit. News never fills in a cause and never raises the score.
- Military news: USNI News plus the official Navy and Air Force feeds, in a separate list (a later stage).
- Plain Python, standard library only, plus two tiny automatic commits a month for GitHub's 60-day rule.
- Repository and page under the project's GitHub account, named `world-events`.
- Memory: read back the published `state.json`, with the Actions cache as the spare.

Four content choices, added 2026-12-23:
- Military news leaves out community items (a short word list on the title), says how many, and shows them on request. When in doubt an item stays.
- Vetoed national security bills are listed, 30 points, in Congress.gov's own words. A later override vote changes that bill's status; it is not a second alert.
- Every travel advisory level change is listed for 7 days, also to Level 1 and 2, at the bottom by its points. No other kind gets under the 20-point limit.
- National security presidential documents are listed for 14 days after publication. Everything else stays at 7.

## Changes made while building
Each is the smallest correction that the evidence called for.

| Change | Why |
|---|---|
| A NetBlocks post that says "earlier today" also matches an IODA drop from the 24 hours before it, **only when both name the same region**. | The Pavlodar post (12-12 22:49Z) came 22 hours after IODA's drop in Pavlodar began (00:00Z, over by 10:20Z). Under the 12-hour rule alone one outage showed twice, once as "unexplained". |
| A post about a blocked platform or an app's own failure never merges with a measured drop. | "Restrictions to Telegram on multiple internet providers in Iraq and Jordan" (11-17) is not something a reachability measurement can confirm; a coinciding drop would have read as two sources agreeing. |
| IODA readings in a burst minute neither start nor end an outage. | A faulty reading at 98% of normal would otherwise "recover" a real open outage. |
| Cloudflare entries with no `linkedUrl` link to the Radar outage centre. It asks for 28 days, not 7. | A cause needs a link; an outage still going after a week would fall out of a 7-day request. Both untested on live data. |
| A dated document stays listed for 7 days from when it could first be read (publication for the Federal Register, when we noticed it for an advisory change). "Fresh" still counts from the signing or advisory date. | The Federal Register runs 4 to 7 days late: the foreign extremism document was signed 12-09 and published 12-15. Counted from signing it would already have been gone. |
| "Passed a chamber" is read from the wording of a bill's latest action. | The list has no status field. The wording rules classified 250 saved real bills correctly, with no extra request per bill. |
| A bill the Congress list names twice is shown once. | The saved answer lists S. 1744 twice. |
| CISA entries link to the catalog page, not to one flaw. "Due within 3 days" counts from the date added. | The feed gives no per-flaw page. This is how the mock-ups scored it. |
| State's reason is the whole opening sentence, only when it says "due to". The advisory date is the UTC date of `Updated`, shown as a date. | 134 of 218 advisories have such a sentence, mostly not Level 1. The others say no reason is quoted. |
| Advisory levels are remembered by country name. | The feed's `Category` codes repeat (`IS`, `A1`). |
| A post about service coming back is never a new outage. A clear, full restoration that names the place (and network) of an open NetBlocks outage ends it, shown as "NetBlocks reports service restored" with the link; any other is dropped. A clause that only gives a duration or names the outage is no cause. | "Internet connectivity has been restored in #Iraq after a 12-hour outage" became a new outage with the cause "after a 12-hour outage". Posts that report partial recovery while the incident goes on are still outages. |
| Two reports merge only when both name the same region or both name none; a named network never merges with a drop that names none; a post does not merge with a drop that began more than 24 hours before it; two posts from one source with different reasons stay two; a reason stays with the report that states it. Otherwise both are listed, each saying "Possibly the same event". An alert a person reported is never listed under "Signals without explanation". | A post about one network, or about a whole country, absorbed any regional drop, took its start (weeks earlier) and was labelled "Multiple sources". |
| Each source has about 60 seconds in all, stops at its first timeout, keeps what it has and says what is missing. The build job's limit went from 10 to 20 minutes. | 100 bill lookups at 30 seconds each, or 8 news files at about 62, could outlast the job and publish nothing. |
| An IODA answer whose newest reading is over 6 hours old, or a newest GDELT file over 2 hours old, is reported as a problem. Sources that are quiet by nature show the date of their newest record, with no warning. | A source that keeps answering with old data read as "Working". The longest quiet spell in the saved IODA data was 163 minutes. |

Points the plan left open, as built:
- **Extent** for a NetBlocks post counts only when its words say so ("nationwide", "multiple regions", "much of"). An IODA country-level drop counts as the whole country.
- **Depth** is the middle value of the lowest readings behind an alert, as in the test code.
- An article whose two most-mentioned countries tie is matched to neither.
- Unexplained drops open for more than a week are grouped apart from newer ones. The signals list shows 10; the rest are in `data.json`.
- GDELT: at most 8 files (2 hours) are caught up per run, 4 on the first. News for events older than that is not searched for.
- If IODA has not been read for 48 hours, open drops are forgotten, because the recovery may have been missed.

Added after the design mock-ups:
- "Likely cause" does not fit every kind of alert, so each event carries `cause_label` beside `kind`: **Likely cause** (outage), **What the flaws are** (CISA), **Reason given** (State travel advisory), **Subject** (bill). "No explanation found yet" is for outages without a stated cause.
- Every IODA drop the filter lets through is logged with the values that let it through and where it landed on the page: `filter-log.json`, carried in the memory between runs, kept 35 days. **Review it two weeks after the schedule is switched on; no limit changes before then.** It only grows while runs happen.

Seen on real data and **not** changed (for the two-week review):
- Repeated short dips in three Venezuelan states took 6 of 13 signal places on 12-23; each is a separate time span, as the overlap rule says. The page now shows one row per country with every span inside it; the data and the log still hold each span.
- Many active-probing drops sit between 70% and 79% of normal, just under the 80% line.
- In the mock-up data several of eight signals looked like noise (Hong Kong, Laghouat in Algeria, two Argentine provinces).
- ~~A NetBlocks post merges with any drop in that country that is still open, however old.~~ Changed after the code review: see the table above.


**Doubt is harmless (2026-12-23, after a test with made-up posts).** Word lists for "service came back" and for causes let the next new wording through, so the rules were turned round.
- A NetBlocks post is an outage only when its main statement positively says service is down or falling now. Clearly back is restored. Everything else about internet service is an "update": a fixed title, the post's first sentence as a quote, no cause, never merged, never counted as an outage, never ending one.
- A cause is read only when the clause after "amid", "after", "because of" and the like names something outside the internet service. A clause about time, service returning, or the shutdown itself is not one. With no cause, the entry shows the post's first sentence.
- A post is merged only when it is sure what it covers. A name we cannot place (a town, an operator), a part of a country we cannot place, or two countries: two entries, "Possibly the same event". With two countries a drop seen in one of them would otherwise mark both as confirmed. When the unplaced name is a part of the country, the entry says so and shows the post's words.
- Measured on the 40 saved real posts: two read differently. The Omega Telecom drone attack post is now an update (before: not shown). The North Korea post no longer has a cause, because its clause is about the country's websites going out of reach, which is the outage itself. 16 of the 40 are now never merged with a measured drop, most because they name a town, an operator or an unlisted region.
- Measured on 36 sentences written after the rules were committed: 22 right on the first run, 26 after fixing what it showed. Both harmful misses were fixed (an ended shutdown read as an outage; an operator whose name starts the sentence merged with a country drop). The ten left err on the safe side: "working again", "bounced back", "is over" and the like become updates or are not shown, so they end no outage; posts that name only an app or a mobile operator, without "internet" or "network", are not shown. The writer of the sentences also wrote the rules, so this is weaker than a stranger's test.
- The rules read English sentence shapes. A shape they do not know becomes an update, which is visible but not counted.

**Veto and law.** For a vetoed bill the run also asks for the bill's "laws" field and calls it law when one is given. Known limit: built from Congress.gov's documentation and tried only on a stand-in; no key, and the public demo key was over its limit.

**Fields for the next layout.** data.json also has each flaw's maker link (the first address in CISA's notes that is not CISA's or the NVD's), `advisories.since` and `checked`, `dips` (count, countries, still open), `bill.title`, the advisory's `country`, and for posts `said` and `narrower`.

**A link and a publisher on every item.** For a layout that lists everything on a topic, each event, report, flaw, related headline and military headline in data.json carries `link`, `publisher` and `time`. A flaw links to its maker's page when CISA's notes give one, else to CISA's catalog.

**Coverage measured on real posts (2026-12-23).** 400 NetBlocks posts (2025-06-28 to 2026-12-21) were fetched from the public Mastodon API and kept outside the repository. Every post not read as an outage, and a random 60 of those that were, were labelled by hand. The rules were tuned on the older 200 only, frozen, and scored once on the newer 200. Changes made while building:
- A blackout that "enters its 60th day", app restrictions and similar continuing wordings are outages. A cause in a later sentence counts only when that sentence speaks of the outage itself.
- Found on the newer half after scoring, and then fixed: a comparison ("the second longest ... after the January protests"), a clause that belongs to the text before it ("amid reports of a buildup, network data show ...") and footage used to check a report are not causes. A post saying a recovery is "now evident" is an update, not a current outage.
- NetBlocks' spellings of some IODA regions were added (Odesa, Donetsk, Azad Jammu and Kashmir and others). No operator names were added: none recurred often enough to change an outcome, and a named operator only ever merges with itself.
- Updates are not counted as alerts. `updates.count` in data.json is the number listed, and the summary line never says "No alerts." while there is one.

**What NetBlocks posted afterwards (2026-12-23).** Since most recovery posts read as updates, "no report that it is over" could be untrue while NetBlocks had already posted "restored".
- An outage carries `later_posts`: NetBlocks posts after it about the same country, and the same region or network where one is named. Each has the time, the exact first sentence and the link; newest first, at most 3. A post naming no region fits any region of its country. A later post does not end the outage, gives no cause, and is not also counted in `updates.count`.
- `no_report_allowed` is true only with no later post and a successful NetBlocks read in the last run. Otherwise, after a failed read, `unchecked_since` gives the last successful one.
- A country named only in an "As ..." or "While ..." opening is not where the outage is. It is left out of the places, or, where the rest of the sentence names none of them, the post is an update. This turns one real post about Iran's own blackout into an update with no place, which is a miss and not an error.
- An outage known only from NetBlocks leaves the page 7 days after its post. One that joins a measured drop still open stays longer, in `long_running`; on the current page that list is now closed until opened.

**A news file listed but answering 404 (2026-12-23).** Hand-started runs on GitHub got a 404 for GDELT files the list named, always among the newest. The same runs read the list, and in some cases other files, so GitHub's address was not being refused. From another machine the list named files that were already there: each is written about 10 minutes before the time in its name, and about a minute before it is listed. On GDELT's named address a "not found" is marked `public, max-age=3600`, so a shared cache may keep handing it out for an hour after the file exists. GitHub's runs got refusals that said they were 1,795 and 2,119 seconds old, which fits that. Not explained: who asks for a file before it exists, and why three different files were once refused with the same age.
- The files are now fetched from the same store's direct address, `storage.googleapis.com/data.gdeltproject.org/`, where a "not found" is marked `private, max-age=0`. The list still comes from the named address. The number of requests is unchanged.
- A missing file is not asked for twice in a run. It is asked for again in the next run.
- While a file at most 30 minutes older than the listed one has been read, now or earlier, a 404 is no fault. Other kinds of failure are treated as before.
- The log names the listed file, the newest one used, those read and those missing.

## 1. Stack
**Chosen: Python, standard library only, writing plain HTML.** One command fetches, matches, ranks and writes a folder; GitHub Actions publishes that folder. No packages to update, so there is little to break when nobody looks at it for a year. A small hand-written script in the page handles time display, preferences and the "this page is old" warning.

**Not chosen: Node with a static site generator such as Astro.** Nicer for a complex page, but brings hundreds of packages and regular breaking updates.

- Schedule: `22,52 * * * *`. GitHub [warns](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) that runs at the top of the hour can be late or dropped, so any single run may still be missed.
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
| `reported_by` | who reported it, by name |
| by kind | `count`, `makers`, `products`, `due`, `flaws` (each with its due date and required action); `level`, `previous_level`, `advisory_date`; `document`; `bill`; `networks` |

**Cause rule.** Only four pieces of code may fill `cause`, each copying from one named field:
- Cloudflare: `outageCause` (not UNKNOWN), with `linkedUrl`
- NetBlocks: the exact clause from the post
- State: the "due to ..." sentence
- CISA: `shortDescription`, labelled "What the flaw is", not "cause"

`quote`, `said_by` and `link` are all required or the build fails. Otherwise the page says "We have found no reported cause yet"; for a drop it says that a measurement does not show why. A cyber attack has the line "Who did it?" instead, and a military event only when that is not known.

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

 {"id":"congress:119-s-1744","kind":"congress",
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
2. Same country, the same region (or neither names one) and the same networks (or neither names one).
3. Start times within 12 hours, or one falls inside the other. In testing IODA and NetBlocks times differed by 3 to 12 hours for the same outage. A post never merges with a drop that began more than 24 hours before it.

Reports that are near but fail these are listed separately as "Possibly the same event".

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
| **Base** | Reported outage 40. Bill became law, sent to the President or vetoed 30; passed a chamber 15. National security presidential document 30, other 5. Exploited flaws 25. Outage signal 20. Advisory *changed* to Level 4: 30, Level 3: 25, Level 2: 10, Level 1: 5 |
| **Extent** | Whole country 20, several regions 10 |
| **Depth** | 25% of normal or less 15; 50% or less 10 |
| **Urgency** | Fix due within 3 days 5; known ransomware use 10 |
| **Agreement** | Multiple sources 15 |
| **Fresh** | Started in the last 24 hours 20; in the last 72 hours, or still going, 10 |

After 7 days an item leaves the list unless still going (national security presidential documents: 14 days after publication); long-running ones move to their own short list. Items under 20 are not shown, except a change of advisory level (decided 2026-12-23). If signals share the main list they are capped at 45. Each alert has a "Why is this here?" line showing its sum.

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
| **Read back the published site** (chosen) | No commits, no write access to the repository, visible to anyone | A bad publish could damage it |
| **Actions cache** (chosen as the spare) | Simple | [Removed after 7 days unused](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching) |
| Artifacts | Kept up to 90 days | More steps to find the last good one |
| Force-pushed data branch | Easy to inspect | The job that reads untrusted feeds would need write access to the code |

The site publishes `state.json`: advisory levels, open outages, items seen, last success per source. All of it is public data. It is checked before use, and a run that cannot read it uses the cached copy.

**If both are lost:** the run records today as the new starting point, reports no advisory "changes", and says on the page "History was reset on (date)". The first run ever does the same.

## 7. Failures and staleness
- Each source runs alone: 30 seconds a request, one retry, about 60 seconds in all. If it fails, its last good data stays, marked with its age.
- A source is also treated as failed if it answers with nothing or an unexpected shape.

| Source | Warn when last success is older than |
|---|---|
| Cloudflare, IODA, NetBlocks, GDELT, military news | 3 hours |
| State, CISA, Federal Register, Congress | 24 hours |
| The whole page | 2 hours |

- The whole-page warning is worked out in the reader's browser, so it appears even if GitHub has stopped running the job. It uses words and a symbol, not only colour.
- "Quiet" is not "broken": NetBlocks posts 3 to 4 times a week, so its newest post date is shown separately from its last successful check.
- **Telling the owner:** when a source passes its limit, the job opens one GitHub issue and closes it on recovery. That gives one email, not 48 a day. If three runs in a row do not publish the page, one issue says so. If the whole job fails, GitHub can [email](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs) the person who created the schedule, if those notifications are on.
- **60 days:** GitHub [turns off schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) in public repositories after 60 days without activity. A separate job commits a one-line date file twice a month, so that one run can be missed: 24 tiny commits a year. It reads no feeds. If it fails, it opens an issue too.

## 8. Security
- All feed text is escaped on output. No feed HTML is ever used. Hidden and direction-changing characters are removed and lengths are capped.
- Links: `https` only (and `http` for news articles), with a real host name; anything else becomes plain text. Links open with `rel="noopener noreferrer"`.
- Content security policy: own files only, no inline script, no outside requests. GitHub Pages cannot set headers, so it goes in a `meta` tag, which cannot block other sites from framing the page.
- Keys: GitHub Secrets, given only to the fetch step. Both are sent as request headers, never in an address (tested for Congress.gov with `X-Api-Key`), and error messages are cleaned before logging.
- Workflow permissions start at read-only. Only the publish job gets `pages: write` and `id-token: write`; only the notice job gets `issues: write`; only the keepalive job gets `contents: write`.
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
- **Cause:** no alert without a quote, name and link; `UNKNOWN` must show "We have found no reported cause yet"; news must never fill it.
- **False alarms:** the saved 62-country IODA burst must produce no alerts and one notice.
- **Failed sources:** each source in turn raises a simulated timeout, returns 403, returns nothing, or returns broken data; the page must still publish. A request that really hangs (a local server that never answers) is tested for the time budget, the news files and the bill lookups.
- **Notices:** one issue per failure, closed on recovery, a stranger's issue left alone. Tested against a stand-in for `gh`; no real issue has been opened or closed yet. The notice about a page that is not published has not run on GitHub yet either.
- **Stale data:** a page built with old times must warn, including with the schedule stopped.
- **State:** missing, damaged and first-run state must not create false advisory changes.
- **Time:** both daylight saving changes, and date-only items.
- **Safety:** hostile headlines (`<script>`, `javascript:` links, reversed text) must appear as harmless text; the offline test builds with stand-in keys and searches its own output and log for them. It does not read a real workflow log.
- **Reading:** keyboard use, 200% zoom, and no meaning carried by colour alone.

## 12. Changes made while building the chosen design (2026-12-23)
- The mock-up's hand-written "What happened" row is left out: filling it would mean writing summaries, which the plan rules out.
- A place is drawn on the map only if Natural Earth has a point for it (4541 of 4560 regions). A region without one is not moved to the middle of its country.
- A source is called out of date only some hours after it starts failing, so a try where every source failed showed "No alerts" with no warning. The warning box now says that no source answered.
- There is no "new since your last visit" mark, because the mock-up has none.
- Warnings share one box, one line each, only for what the reader should not miss: a source out of date, no source answered, the whole page old. The history reset (7 days) and the IODA measurement problem (48 hours after the faulty minute) are notes in the Sources section, with one line at the top pointing there.
- Places of one signal or alert whose markers would overlap on a computer screen share one marker at their middle. The word list still names each.

## 13. The big-map page with plain wording (2026-12-23)
Replaces the layout section 12 describes. The warning box, the Sources section and the shared marker of section 12 are gone.
- One screen: a headline, the map, four topic rows and one quiet tile for unexplained dips. Each topic, alert, marker and dip leads to a list of everything on that topic, every item with a link.
- Every sentence is a fixed template in `words.py`. Nothing summarizes an article or names a cause no source stated.
- A product in the hand-kept table gets a plain name, who it is for and an update link. Any other shows the name CISA gives it. "Install the latest update" shows only under the table's conditions.
- A place without a known position has no marker; rows and lists still name it. "Washington" means the state only when the post says so ("western Washington" not followed by D.C., "Washington state", "state of Washington"). A bare "Washington" gives no place.
- A Cloudflare note that names no place was dropped before. It is now kept, shows as "place not given" and gets no marker.
- "We cannot check Congress right now" shows while Congress is off or its last read failed.
- Where the built page differs from the layout reference: markers for every known place of an alert, not only the first; a label may sit under or to the other side of its marker so crowded names both show; source notes, the `data.json` link and an owners line are added under About; the dip score reads "how deep the drop".

## 14. US and Russia, our own guess, and Congress fixes (2026-12-23)
- A fifth topic, one box in every opened alert, and a score list. The checklist is `world_events/checklist.py`, the tested study file, version 5 (sections 14a and 18); section 14a says what changed from version 3. A government or court statement replaces the guess. An advisory that names a security hole does so only when a person has recorded, in `data/confirmed.json`, the sentence that says Russian hackers used it; otherwise it is linked and changes nothing, and the checklist's line for it is not used. Tying a statement to an outage or a dip is done by hand, in `data/statements.json`: no fixed rule can tell which outage a statement is about (see section 15).
- Six new sources, one request each per run: GOV.UK search, the Justice Department's press release feed (title "Russian"), CISA's advisories, Microsoft, Google and ESET. Left out because they refuse automated readers or do not open: they are named under About. Russia's own government is not read.
- Corrections found while building: CISA's `all.xml` is mostly industrial control notices that pushed the state-actor advisories out, so the advisories-only feed is read. Microsoft's main security feed missed its own threat intelligence posts within days, so the topic feed is read. Google's feed holds the text "<!DOCTYPE" inside posts, so a declared document type is refused by the XML parser, not by a text search.
- The guesses are copied to `data/guesses.json` by the keepalive commit, which is switched off while the repository is private. A lost state file costs the guesses since the last copy.
- Congress: a partly read list is not a silent source ("We have not read every bill yet"). Bills that only name or honor something are left out of the count and listed below; the title decides, and only when it consists of the naming. A shown bill's official title is fetched once, shown word for word, and read by the checklist too. The washington row says what happened to the bills.
- Congress.gov lets about 40 to 60 lookups through in a run's 60 seconds, not 100, so a first read takes several runs.

## 14a. Checklist version 4 (2026-12-24)
- Version 3 called an attack "Possible" as soon as a source used a word such as "cyberattack" about an allied country. In two sealed tests it wrongly suspected 12 of the 44 cases that were not shown to be part of the struggle. Version 4 suspected none of them, and found fewer of the real ones: 3 instead of 5 of the 16 in the second test. It says "we cannot tell" more often: for 38 instead of 17 of the 47 guesses on the page of 2026-12-23.
- "Likely" needs Russia named as the one who did it, or the US acting against something Russian. "Possible" needs a source that suspects Russia, or an attack on Ukraine. An attack that nobody is named for is "we cannot tell".
- Changed after the study: the study file took "Russian hackers shut down US water utility" for the US acting against Russia, and "Russia was hacked" for Russia attacking. Both now look at who acts. On the study's cases no answer changes.
- Tightened against false "Likely" guesses: Russian government sites, firms or "cyber threats" are no longer read as Russian attackers; denials, negations, sentences broken at "U.S.", Russian accusations against the US, and "may" or "could" plans no longer trigger "Likely"; "disrupted in the US" and "US targets" as a noun are not read as the US acting; and bare "FSB", "GRU" airport codes, and US towns named Moscow no longer count as Russian intelligence or Russia.
- The answers in the score list stay as they were given and say which rules gave them. `v` in a record is the version of the latest answer, `b` that of the first when it was an older one.

## 15. Four fixes before going public (2026-12-23)
- Silence is claimed only as far as it is checked: "we know of no", with how the check works beside it. Security holes are looked up in CISA's advisories by number, and a mere mention is told as one. Outages and dips are not matched: a government statement that names the same country, speaks of internet, power or cables, and is dated after the alert began is shown as "may be about this; read it", and no such box says that nobody has spoken. The match is by words only, so it can point at a statement about something else.
- Line 5 for security holes is applied in `guess.py`, because the checklist code is given only CISA's words for a hole and is not edited. A Microsoft, Google or ESET item counts only when one sentence names a state group as the user of exactly that hole and the whole item names no other group or country. Anything less is shown as a link and the step stays. ESET's feed carries only a short description, so most of its ties cannot be seen.
- One publisher's same headline on one day is one entry with a second link (the Justice Department releases a sentencing on its own page and a district office's).
- The Justice Department stamps every release noon UTC. It is a date, marked `date_only` in the data and shown without a time. CISA's advisories, the company feeds and GOV.UK carry real times; the Federal Register and Congress were already dates.

## 16. More in each alert, and the same targets (2026-12-23)
The first screen, the checklist, the guess, the order, the map and the counts are unchanged.
- The points line is gone from Details. The points still decide the order.
- Outage: the start day and the levels by place come from NetBlocks' own description of its chart. The description's sentence is quoted whole, and no clock time is made from it.
- Four second places, each in `world_events/facts/` and each failing on its own: IODA's past 30 days for a dip, the maker's page for a security hole, the bill's file at govinfo.gov, and the Federal Register's plain text for an order. None needs a key. They are listed under Sources, but "Every connected source answered" is only about the places alerts come from. All four together get 30 seconds, one gets 15. An answer is kept and asked again only when the item changed or after a day; a failed one after an hour. A refusal or a time-out ends that place's turn for the run.
- A dip's count is shown only when IODA answered for both halves of the 30 days, for every place of the dip, within the last 48 hours. It counts the days IODA marked a drop, which is not the time a place was down.
- Maker's pages are read only at the link CISA gives, only for the products shown in their own box, and only for Apple, Cisco, Mitel and Palo Alto Networks, whose pages were seen to hold such a sentence. Who found the hole is read only from Apple's pages, in Apple's words. Adobe refuses automated readers; Google's, Fortinet's, Drupal's and Veeam's pages tried did not hold a sentence that could be told apart.
- "Changed since it was first written" is read from the words of the bill's actions ("as amended", "with an amendment").
- The same targets: 34 cases and five ways in, picked and checked by hand, in `world_events/data/threads.json`. Nothing adds to it by itself. A line under a statement fires only on a whole group name from that file.
- Corrections: the named-group line also fires on a bare "GRU" or "FSB", which the study's count did not include, and not on "FSB" where it means the Financial Stability Board. The page adds that Russia's own government sites and channels are not read.
- Recheck of the cases (2026-12-23): every sentence is to be covered by one of the case's links, so a case or a way in may hold further ones under `also`, each with the words relied on. The Justice Department's `/archives/` pages answer a script with a browser check; their words were read through the department's public API.
- What the recheck changed: a doubt its source states is kept in our own words (the Kyivstar attack, ESET on Poland, the June 2026 attack in Britain). A claim by Russia counts for neither side and is labelled as a claim. Words no link said were dropped: that the UK reported no damage, that Kyivstar is the largest, that NotPetya spread from Ukraine, the month of the 2018 operation, that we had found no proof.
- 25 cases added (2026-12-23), with two folds: rail, parcels and warehouses, and cases not tied to one target (without it a case outside the American list would show nowhere). Read against their sources, two are filed under Russia and not "no country blamed": California's correction says the Russian scanning hit another state network, and CrowdStrike names Russian military intelligence. The Leipzig case gives only the year, as its source does. The line above the folds no longer says "checked by hand": quotes were matched by a script and the pages read.

## 17. Small repairs (2026-12-24)
- The words under "Possible" and in "How to read this page" describe the same rules, checklist version 4 as it was live then (section 14a). Both sealed tests were run again with the live file: 75 cases, 31 of them part of the struggle. It marked 12 of the 31 "Possible" or "Likely", called 7 "Unlikely" or "Very unlikely" and could not tell for 12. None of the other 44 was marked "Possible" or "Likely".
- Guesses are counted apart by the rules that made them (`guess.tally`, `usru.tally` in the data). The first guess on an alert decides, so one first made with version 3 and answered again with version 4 stays among the older ones. The changes made within version 4 kept its number and cannot be told apart.
- The Sulina entry says who is blamed and by whom: Romania's president called the drones "undoubtedly Russian" (quoted by Türkiye Today). "Who did it?" stays "Not known yet": Marine Insight writes that Romanian officials did not formally state where the drones came from and that Russia has repeatedly denied such attacks. We found no Russian statement on these three ships that could be quoted, and a reporter's own sentence is article text, so the denial is not on the page. Added in the second round: the general denial as Marine Insight, which the entry already linked, words it: "Russia has repeatedly denied that it is targeting the neighbouring countries of Ukraine with such attacks." It is not an answer about these three ships, for which we still know of none.

## 18. Second small repairs (2026-12-24)
- `app.js` and `style.css` are asked for with a mark in the address (`app.js?v=...`) that is worked out from the file. GitHub Pages lets a browser keep a file for ten minutes; without the mark a new page could run with the script of the page before. The files keep their names, so a page saved to disk and older links still work.
- **Checklist version 5.** Four misses of version 4 are gone: Russians who were robbed ("North Korean hackers steal tools from Russian hackers"), what the US did when only Russian media say so ("..., TASS reports"), the town in "in Moscow, Washington", and a claim that a later sentence takes back. A denial by Russia takes nothing back. An attack that is left without a doer is "we cannot tell".
- How it was judged: 77 examples of our own, written in two rounds before the sealed cases were opened for this change. Then the sealed cases, once: of 27 (full text and headline) and 48, every answer is the same as with version 4, so the numbers in section 17 and on the page still hold.
- From now on every change of the rules gets a new number. A test holds the number and the file together. Guesses first made with version 4 now count among the older ones.
- Still not seen: "in Moscow, Washington" when the sentence goes on without a comma ("hospital in Moscow, Washington closes"); a claim taken back in words that are not in the list.
- The printed cyber topic says, under the heading of the closing list, that the list is not printed and where it is.
- On a very small screen with large text (a small iPhone enlarged to 200%, up to 277 pixels at Largest) the words of the title block shrink until they stand inside the frame; date and button not below their size at Normal.
- "How to read this page" prints in two columns at every text size: 3 pages each (it was 4 at Large and 7 at Largest), with letters larger than at Normal.
