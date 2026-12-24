# Large events from GDELT's titles: what we found

December 23, 2026. World Events already downloads GDELT's article files every run. Could a fixed rule find large events in their titles, so that no outlet's feed is needed?

**Short answer: for cyber attacks, yes as a finder, not yet as a publisher.** It finds as many of the study's attacks as the ten outlets did, but about one entry in three is not news of a new attack. For military events it is not good enough.

## Result

The rule was made on October 15 to November 7, frozen (commit `c2be40d`), then run once on November 8 to December 23 (46 days).

| | GDELT rule | Version 2 on ten outlets | Version 2 on GDELT's titles |
|---|---|---|---|
| Study's cyber attacks found, of 15 | 8 | 7 | not usable |
| Five more US government attacks | 3 | 3 | not usable |
| Entries a week | 10.5 | 4.1 | 143 |

Version 2 also had Woolworths, five days late and without the name in its headlines, so the study's list did not count it. Its ten outlets are mostly ones that refuse our use, so that column cannot be run.

- **Found:** CIA, the UK benefits department, the US Air Force cloud, Canada, Woolworths Australia (4 days late), Australia Post (inside the Woolworths entry), the unemployment systems, UK blames Russia; and the US Agriculture Department, the FBI database and the State Department payment tool.
- **Missed:** the Polish government site, Los Angeles water and power, US water plants, Omaha, CSG billing, Orlen, the Bangladesh banks; and FinCEN and USPS.
- **Not clean:** USPS, Omaha and CSG were known to be in GDELT before the test. The rule missed all three anyway.
- **Why missed:** no title at all (Los Angeles), one title (Poland, CSG), one agency story copied 60 times (water plants), or only a few outlets with their own words, some writing "USPS" and some "Postal Service".

### The 69 cyber entries, sorted from their headlines

| | Entries | A week | Version 2's 27, sorted the same way |
|---|---|---|---|
| Real and large | 29 | 4.4 | 17 |
| Real, but small or one company | 18 | 2.7 | 6 |
| Same event again | 7 | 1.1 | 2 |
| Not a new attack: denials, warnings, politics, a prison release | 15 | 2.3 | 2 |

On 16 quiet days (picked at random from the 28 days without a cyber attack on the study's list, before scoring) there were 20 entries: 8 real and large, 7 small, 1 repeat, 4 not a new attack. Six of the 16 days had none.

### Military

28 entries in 46 days. Six of the study's 11 events got an entry that is mainly about them; version 1 on ten outlets found 8. Long wars run together into one entry. We should not use it.

## How the rule counts

- An agency story copied by fifty papers counts once.
- Each outlet counts once, and only with a headline of its own.
- Four such outlets are enough when a public body or service is named, three when the headlines give a million or more or mostly name an attacked public body, eight otherwise.

## Limits of this test

- Only every second file was read (on the hour and the half hour), because all of them would have been about 36 GB. A live run must use the same half: on December 22, all files gave 6 entries where half gave 2.
- The list of attacks and version 2's results were known before the rule was made. No titles from the scored days were read before the freeze, apart from the December 22 ones named in the request.
- One reader sorted the entries, from headlines only, after seeing the scores.
- The time on GitHub's machines was not measured; the times below are from our Mac.

## Cost per run

- **Downloads:** none extra. The titles come out of files that are already in memory.
- **Time:** about 0.07 s per file, and 1.2 s for the rule on 10 days of cyber titles.
- **Store:** about 200 KB for 10 days. The rule does not need 45 days, because how common each word is comes from a fixed table (`world_events/data/big_words.txt`, 262 KB). With 10 days held, the daily results were the same as with all days, except in the last two days, where 10 days gave 3 more entries.
- **After a gap:** today's reader catches up at most 2 hours. Older files stay available, so a longer gap can be filled: a day is 48 files, about 200 MB.
- **First fill:** 10 days is about 480 files and 2 GB. At 20 extra files a run that takes about 12 hours. 45 days would work too (about 9 GB) but is not needed.
- Hours not yet filled must show as not read.

## Terms

[GDELT's terms](https://www.gdeltproject.org/about.html) say:

> all datasets released by the GDELT Project are available for unlimited and unrestricted use for any academic, commercial, or governmental use of any kind without fee.

> You may redistribute, rehost, republish, and mirror any of the GDELT datasets in any form. However, any use or redistribution of the data must include a citation to the GDELT Project and a link to this website (https://www.gdeltproject.org/).

- **What this settles:** we may use the files, keep titles and links from them, and show them, with credit and a link to GDELT. The page has that link today.
- **What it does not settle:** GDELT can speak for its data, not for the outlets that wrote the headlines. An outlet that refuses reuse of its headlines has not agreed because GDELT lists them. This is our plain reading, not legal advice.

**Recommendation, the same for "Possibly related" and large events:** never show a headline from an outlet that [refuses](BIG-OUTLETS.md); show another outlet's headline for the same event. Outlets whose terms we have not read may show as a title and link from GDELT, and come off if they ask. This costs little: refusing outlets wrote 2% of the titles in the 69 entries, and every entry has a headline from someone else. "Possibly related" does not do this today.
