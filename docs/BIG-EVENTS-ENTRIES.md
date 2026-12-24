# Entries for large events: the file and its rules

Large events reach the page in two ways: a fixed rule finds them in news headlines, or they stand in one file, `world_events/data/big_entries.json`. This page describes that file, for whoever or whatever writes it. `docs/big-entries-example.json` shows it with **made-up data**.

Everything here is checked by `world_events/big/listed.py`. To check a file before handing it over (exit code 0: every entry is good; 1: some are left out, with the reasons; 2: the file cannot be used):

```sh
python3 -m world_events.big.listed path/to/file.json
```

## The file

UTF-8 JSON, at most 256 KB and 100 entries. Unknown fields are refused, here and everywhere below.

| Field | What |
|---|---|
| `version` | the number `1` |
| `searched_at` | when our search last finished, also when it found nothing: `2026-12-23T18:00:00Z`; `null` if no search writes this file |
| `entries` | the list; `[]` is fine |

Write the whole file each time, to a new name first, then rename it. A search changes only its own entries: those with `found` = `hand` are copied over as they are. The program cannot see who wrote an entry, so a search must always write `search`. The file is in a public repository: nothing private goes in. An entry may stay after it is old: the page stops showing it 7 days after its newest dated source.

## One entry

All fields must be there.

| Field | What | Limit |
|---|---|---|
| `id` | our name for it, never changed later: `usps-2026-12` | small letters, digits, single dashes; 60 |
| `found` | `search`: our search found it. `hand`: one of us added it. Nothing else; `rule` belongs to the rule | |
| `area` | `cyber` or `military` | |
| `date` | the day it was found or made known, not a guess at when it began | `YYYY-MM-DD`, not in the future |
| `place` | as a source gives it: `Los Angeles, California`; else `null` | 80 letters |
| `names` | what headlines call the one attacked (cyber), or the place or forces (military). Not shown; used only to see that the rule found the same event | 1 to 8 names, 3 to 60 letters each |
| `sources` | where it was reported, best one first: its headline becomes the title | 1 to 10 |
| `quotes` | word for word, or `[]` | up to 6 |
| `not_known` | words from the fixed list below, or `[]` | |

**A source:** `outlet` (80), `headline` (220, exactly as published), `link`, `date`. The date is the page's own. It may be `null` when the page carries none, but not for the first source.

**A quote:** `text` (400, word for word), `who` (80: who says it), `side`, `link` (one of the entry's own source links). `side` is `victim` (the one attacked), `attacker` (the one who says they did it), or `other`. What an attacker claims never goes under `victim`: the page keeps "claimed" and "confirmed" apart by this field alone.

**`not_known`:** `who` (who did it), `when` (when it happened), `taken` (what was taken), `claim` (whether the attackers' claim is true), `back` (when service returns). The page has one fixed sentence for each.

**Links:** `https` only, no name or password in them, no spaces, 1000 letters at most, each only once in an entry.

**Text:** one line, no `<` or `>`, no hidden characters, no spaces at the ends.

There is no field for a summary, a cause or a note, on purpose. The page shows only an outlet's own headline, links, a date, a place, and quotes with their link.

## Which outlets

An outlet is used only after its terms were read. The reading is in [BIG-OUTLETS.md](BIG-OUTLETS.md), the list the program uses in `world_events/data/big_outlets.json`. An entry may cite:

- outlets listed as `allowed` or `unclear`;
- websites of organizations that were attacked or cut off by an attack, once one of us has put them in `own_sites` in that list. A search cannot add one: it can only report the address to us.

A source from any other address, or from an outlet listed as `refused`, is dropped, together with quotes that link to it. An entry with no dated source left is dropped too.

## What happens to a bad entry

It is left out and counted, with the reason in the run's log, and the page is built without it. Of two entries with one `id`, the first counts. If the whole file cannot be read, the page has only what the rule found, and says in its data that the list could not be read.

## What the page says about how an entry was found

| `found_by` in the page's data | Label |
|---|---|
| `rule` | Found by our fixed rule |
| `search` | Found by our search |
| `hand` | Added by hand |

When the rule found the same event, there is one entry with both labels.
