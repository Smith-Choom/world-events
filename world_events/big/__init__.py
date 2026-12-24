"""Large events: entries from our search or added by hand, and cyber attacks found by a fixed rule on news headlines.

Politics is not among them: the study found the rule too loose there.

LISTED    the page shows the entries in data/big_entries.json: found by our search and approved by us, or added by hand.
          No outlet is asked and nothing is kept. With no entry the page is what it was.
ON        the fixed rule and the outlets' feeds beside the list. Off, as we decided; the code is kept to compare.
MILITARY  its own switch for large military events, from the rule and from the list.
RULE      which file is the rule. To change it, put rule_vN.py beside this file and name it here. A rule has NAME,
          NEEDS (days), OUTLETS (those it was tuned on) and find(rows, days, areas); rule_v1.py says what comes out.

feeds.py    the outlets that may be read, and their live feeds     store.py  the days of headlines kept between runs
entries.py  one large event as the page's own kind of event       listed.py  data/big_entries.json, checked and joined
run.py      one round of all that; `python3 -m world_events.big` does it without building the page
"""
LISTED = True
ON = False
MILITARY = True
RULE = "rule_v2"
