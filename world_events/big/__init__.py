"""Large events: cyber attacks found by a fixed rule on news headlines, and entries from our search or added by hand.

Switched off until its look and its final rule are chosen.

ON        the main setting. Off: nothing here is imported, asked or written, and the page is what it was.
MILITARY  large military events too, from the rule and from the list. Cyber works without it.
RULE      which file is the rule. To change it, put rule_vN.py beside this file and name it here. A rule has NAME,
          NEEDS (days), OUTLETS (those it was tuned on) and find(rows, days, areas); rule_v1.py says what comes out.

feeds.py    the outlets that may be read, and their live feeds     store.py  the days of headlines kept between runs
entries.py  one large event as the page's own kind of event       listed.py  data/big_entries.json, checked and joined
run.py      one round of all that; `python3 -m world_events.big` does it without building the page
"""
ON = False
MILITARY = False
RULE = "rule_v2"
