# Entries for large events: the file and its rules

Large events reach the page through one file, `world_events/data/big_entries.json`. (A fixed rule that finds them in news headlines is built too, and switched off.) This page describes that file, for whoever or whatever writes it. `docs/big-entries-example.json` shows it with **made-up data**.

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

All fields must be there. (Only `language` and `english`, below, may be missing.)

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

**Another language:** a source and a quote may also have

| Field | What | Limit |
|---|---|---|
| `language` | the language of the original, by its code: `es`, `nl`, `ja` … (the list is `LANGUAGES` in `world_events/big/listed.py`). `en` says that somebody looked and it is English | one of the list |
| `english` | our own translation of the `headline` or the `text` | only with a `language` other than `en`; a headline 300, a quote 600; at most four times the original and 40 letters more |

The original stays word for word. The translation is ours, made by a person beforehand; nothing on the page translates, and headlines from feeds get none. Translate literally: "amenaza" is "threat", "intento" is "attempt". **No translation may say more than its original;** where two readings are honest, take the weaker one. Have it checked by somebody who has not been told what you think it says. A translation belongs to its own headline: when a source is dropped, its translation goes too.

The page shows our English for the headline first, without quotation marks, and right under it: "Our translation. In Spanish: “…”". For a quote the original comes first. With a `language` and no `english` it says "The headline is in Spanish." A test (`tests/test_english.py`) fails when a headline or quote in the file looks foreign and has no `english`; the page itself is still built. The test knows a foreign line by its letters and small words, so it can miss a very short one.

**`not_known`:** `who` (who did it), `when` (when it happened), `taken` (what was taken), `claim` (whether the attackers' claim is true), `back` (when service returns). The page has one fixed sentence for each. With `who` and `claim` together, "Who did it?" says that somebody claims to have done it and that we know of nobody who has confirmed the claim. It gives a name only when the entry has a quote with the side `attacker`.

**Links:** `https` only, no name or password in them, no spaces, 1000 letters at most, each only once in an entry.

**Text:** one line, no `<` or `>`, no hidden characters, no spaces at the ends.

There is no field for a summary, a cause or a note, on purpose. The page shows only an outlet's own headline, links, a date, a place, and quotes with their link; and our marked translation where these are not in English.

## Which outlets

An entry may cite any outlet except those we know refuse: the ones in `world_events/data/refusing_outlets.json`, and those listed as `refused` in [BIG-OUTLETS.md](BIG-OUTLETS.md) (`world_events/data/big_outlets.json`). An outlet nobody has checked may show, and comes off when it asks.

A source from a refusing outlet is dropped, together with quotes that link to it; the next source's headline takes its place. An entry with no dated source left is dropped too.

## What happens to a bad entry

It is left out and counted, with the reason in the run's log, and the page is built without it. Of two entries with one `id`, the first counts. Two entries that share a name and are at most 7 days apart are one event: the one added by hand stays and gains the other's sources. If the whole file cannot be read, the page has only what the rule found, and says in its data that the list could not be read.

## What the page says about how an entry was found

| `found_by` in the page's data | Label |
|---|---|
| `rule` | Found by our fixed rule |
| `search` | Found by our search, approved by us |
| `hand` | Added by hand |

When the rule found the same event, there is one entry with both labels.

On the map, a country has one marker for its large cyber attacks (and one for military events). With several it says how many, and it opens the newest.
