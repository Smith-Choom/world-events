# World Events

One page of public-source events: internet outages, exploited software flaws, travel advisory changes, presidential documents, national security bills and what governments, courts and security companies say about Russian hacking and sabotage, with the reason **only when a named source states it**, in that source's own words and with a link. Military news is a separate list of headlines, with community items folded away.

What is built: NetBlocks posts, IODA measurements, GDELT headlines for "possibly related", CISA's list of exploited flaws, State Department advisories (only a level that changed between our checks), Federal Register presidential documents (4 to 7 days behind), Congress.gov bills (needs a key), and USNI, Navy and Air Force headlines. An opened alert also reads, where it applies, IODA's past 30 days, the maker's own page, the bill's file at govinfo.gov and the order's text (`world_events/facts/`; no keys). Cloudflare Radar outages need a key and stay off without it. The plan is in [docs/PROPOSAL.md](docs/PROPOSAL.md), what each source returns in [docs/SOURCES.md](docs/SOURCES.md).

**US and Russia.** A fifth topic lists what the UK government, the US Justice Department, CISA, Microsoft, Google and ESET have said. Each alert also carries our own guess, made by a fixed checklist (`world_events/checklist.py`, tested as it stands, so do not edit it) and never by AI. A government or court statement replaces the guess; an advisory that only names a security hole does not (see [Record an advisory](#record-an-advisory-that-says-who-used-a-hole)). To tie a statement to one alert by hand, add a row to `world_events/data/statements.json` with `alert`, `who`, `date`, `link`, `quote` and `says` (`russia`, `us` or `other`). Every guess is kept in the state file, and the keepalive workflow copies them to `data/guesses.json`.

**The page:** <https://smith-choom.github.io/world-events/>, rebuilt about every 30 minutes.

## Run it
```sh
./run
```
Builds `out/index.html` from live sources and opens it. The memory between runs is kept in `.state/`. Python standard library only.

Python 3.9 and newer work, with one exception: macOS's own 3.9 cannot connect to GDELT (no TLS 1.3), so `./run` uses a newer Python when there is one.

Keys are optional. Without its key a source says "Off: waiting for its key". Bills need `CONGRESS_API_KEY` ([free](https://api.congress.gov/sign-up/)) in `.env`. To try Cloudflare, put `CLOUDFLARE_API_TOKEN` there (see `.env.example`; `.env` is never committed), then compare the first answer with `docs/samples/cloudflare-outage-from-docs.json`.

## Test
```sh
python3 -m unittest discover -s tests -t tests
```
Offline, on trimmed real records. The check that the rule for large events gives exactly the study's results needs the study's folder in `BIG_EVENTS_STUDY` and is skipped without it. The check of the page's "old page" script needs `node` and is skipped without it.

## Record an advisory that says who used a hole
The program finds CISA advisories about Russian hackers that name a hole on the page. It cannot tell "they used it" from a mere mention, so it only links the advisory and leaves our guess and the score alone. When you have read it yourself:

1. Open the advisory and find the sentence that says Russian hackers used that hole. No such sentence: record nothing.
2. Add a record to `world_events/data/confirmed.json`. All six fields are needed:

```json
{
 "hole": "CVE-2025-66376",
 "link": "https://www.cisa.gov/news-events/cybersecurity-advisories/aa26-204a",
 "sentence": "The exact sentence, word for word.",
 "who": "CISA and partners",
 "date": "2026-07-23",
 "read": "2026-12-23"
}
```

`date` is the advisory's release date, `read` the day you read it. When the sentence ends in a list of holes, copy the sentence and the list as far as this hole. One record for each hole.

3. Run `./run`. A record with a missing field is left out, and the log says which: `confirmed holes: record 4 ignored, missing or not readable: sentence`.

The record then replaces our guess on that hole. It counts in "How good are our guesses?" only when the advisory is not older than our guess.

## Take an outlet off when it asks
Add a row to `world_events/data/refusing_outlets.json`: its name, its domains (each covers its subdomains), the page or message where it refuses, today's date, one short reason.
Commit and push. From the next run nothing of theirs shows, in "Possibly related" or in large events; another outlet's headline takes the place, or none.

## Going public
Done here on 2026-12-23. For a copy of this repository, do these in order. Actions run logs become public with the repository.

1. Repository **Settings > General > Change visibility > Public**.
2. **Settings > Pages > Build and deployment > Source: GitHub Actions**.
3. In `.github/workflows/publish.yml`, remove the `# ` in front of `schedule:` and `- cron:`.
4. Do the same in `.github/workflows/keepalive.yml`.
5. Commit and push.
6. **Actions > Publish page > Run workflow**, then open `https://<account>.github.io/world-events/`. The first build says "History was reset"; that is expected.
7. Optional: **Settings > Secrets and variables > Actions**, add `CLOUDFLARE_API_TOKEN` and `CONGRESS_API_KEY`.
8. To hear about failures: turn on email for failed Actions runs, and watch the repository's issues. One issue opens per source that has not answered for a day, and one when three runs in a row did not publish the page. Each closes when it is over.

To switch off again, put the `# ` back, then **Settings > Pages > Unpublish site**.

## Layout
| Path | What |
|---|---|
| `world_events/sources/` | one adapter per source; add a file and list it in `__init__.py` |
| `world_events/refusing.py` | outlets that refuse, `data/refusing_outlets.json`; nothing of theirs is shown |
| `world_events/big/` | large events. The page shows the entries in `data/big_entries.json` (`LISTED`); the rule that searches headlines is **off** (`ON`). Entries and their rules: `docs/BIG-EVENTS-ENTRIES.md`, outlets: `docs/BIG-OUTLETS.md`, study of GDELT's titles: `docs/BIG-GDELT.md` |
| `world_events/match.py` | same event, possibly related, score |
| `world_events/state.py` | memory between runs, lost and damaged |
| `world_events/render.py` | builds the page from the events: which sentence, list and marker shows |
| `world_events/words.py` | every sentence on the page, the table of products, plain region names |
| `web/template.html`, `web/style.css` | the frame of the page and its looks |
| `web/app.js` | the "this page is old" warning, opening a topic or an alert, text size and colors; the content needs no script |
| `world_events/worldmap.py`, `web/land.txt` | the map: where a known place goes, and the Natural Earth outlines |
| `tools/build_map.py` | rebuilds the outlines and place points from downloaded Natural Earth files |
| `tools/probe.py` | asks each source once; run on GitHub by the Probe workflow |

Output: `index.html`, `data.json` (the events), `state.json` (the memory; public data only), `filter-log.json` (each measured drop the filter let through, and why; review it two weeks after going public).

## Credits
Outage reports: [NetBlocks](https://netblocks.org/) (short quotes and links). Outage signals and place list: [IODA, Georgia Tech](https://ioda.inetintel.cc.gatech.edu/). News matching and country codes: [the GDELT Project](https://www.gdeltproject.org/). Outage records: Cloudflare Radar, [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/), so the site must stay free of ads. Flaws: CISA (CC0). Advisories: U.S. Department of State. Documents: Federal Register. Bills: Congress.gov and govinfo.gov, with summaries by the Congressional Research Service. Statements: GOV.UK ([Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)), the US Justice Department, CISA, and short quotes from Microsoft, Google and ESET, who own their words. News headlines: USNI News, U.S. Navy, U.S. Air Force, each linking to the publisher.
