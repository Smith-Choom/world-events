"""Version 2 of the fixed rule, for cyber attacks only. Made AFTER the results of version 1 were seen: its score is not a clean test.
Three general changes:
1. A public body or essential service known by its own name counts as "large", but only when it is the one attacked.
2. How rare a word is no longer depends on how many outlets are read (version 1 lost cases when one outlet was left out).
3. "Cybersecurity incident" and "cybersecurity breach" count as words for an attack. Version 1 knew only "cyber incident"."""
import re,math,datetime as dt
from . import rule_v1 as rule
from .rule_v1 import *
# Written from general knowledge of the countries the sources cover, not from the list of misses.
NAMES=r"""usps|postal service|post office|royal mail|canada post|australia post|la poste|deutsche post|japan post|postnl|poste italiane|correos|postnord|an post|new zealand post|swiss post
fbi|cia|nsa|odni|irs|dhs|cisa|fema|faa|tsa|nasa|noaa|epa|usda|fda|cdc|nih|doj|dod|hhs|atf|secret service|coast guard|national guard|us marshals|fincen|treasury|state (?:department|dept)|(?:agriculture|commerce|defense|education|energy|homeland security|interior|justice|labor|transportation|veterans affairs) (?:department|dept)|(?:department|dept|ministry) of \w+|homeland security|social security administration|medicare|medicaid|federal reserve|white house|congress|supreme court|census bureau|air force|space force
nhs|hmrc|dwp|dvla|home office|foreign office|cabinet office|ministry of defence|companies house|met police|scotland yard|legal aid agency|bank of england|network rail|transport for london|tfl|national grid|thames water
rcmp|cra|canada revenue agency|service canada|csis|elections canada|hydro[- ]quebec|via rail
australian tax(?:ation)? office|services australia|centrelink|my ?gov|australian federal police
france travail|cnam|urssaf|sncf|ratp|edf|assurance maladie|elysee|gendarmerie|french (?:interior|finance|defence|defense|foreign|justice|health) ministry
bundestag|bundeswehr|bundesbank|deutsche bahn|bundesagentur|european (?:commission|parliament|central bank|space agency)|europol|eurocontrol|frontex|interpol|nato|united nations|world bank|imf|icc|international criminal court
amtrak|aadhaar|uidai|knesset|kremlin|gosuslugi|diia|ukrzaliznytsia|national police agency|digital agency""".replace('\n','|')
BODY=rf"(?:{NAMES})(?:['’]s)?"
HARM=r"(?:cyber ?-?(?:attacks?|incident|breach|security incident)|cybersecurity incident|hack(?:s|ed|ers|ing)?|breach(?:es|ed)?|ransomware|data (?:breach|leak|theft)|intrusion)"
GAP=r"(?:\W+[\w’'.-]+){0,%d}?\W+"
OWN=r"(?:systems?|database|data|networks?|cloud|platform|servers?|websites?|site|portal|tool|app|accounts?|records|email|emails|files|staff|employees?|customers?)"
VICTIM=[re.compile(p,re.I) for p in (
 # the body, then what happened to it
 rf"\b{BODY}\W+(?:(?:{OWN}|unclassified|classified|crime|police|payment|information)\W+){{0,4}}(?:(?:was|were|is|been|reportedly|allegedly|again|has|have|had|says? it(?:s| was)?)\W+){{0,4}}(?:hacked|breached|hit by|hit in|targeted (?:by|in)|attacked|compromised|knocked offline|taken offline|goes? offline|shuts? down|{HARM}\b)",
 rf"\b{BODY}{GAP%2}?(?:confirms?|confirmed|discloses?|disclosed|admits?|admitted|investigat(?:es|ed|ing)|reports?|suffers?|suffered|says it|says its)\W+(?:[\w’'.-]+\W+){{0,5}}?{HARM}\b",
 # the attack, then the body it was aimed at
 rf"\b{HARM}{GAP%3}?(?:on|at|against|of|hits?|hitting|targets?|targeting|disrupts?|affects?|affecting|exposes?|from|into)\W+(?:[\w’'.-]+\W+){{0,3}}?{BODY}\b(?!\W+(?:says?|warns?|alerts?|links?|blames?|agents?|director|chief|boss))",
 rf"\bhackers?\W+(?:[\w’'.-]+\W+){{0,2}}?(?:breach(?:ed)?|hit|hack(?:ed)?|target(?:ed)?|attack(?:ed)?|access(?:ed)?|stole|steal)\W+(?:[\w’'.-]+\W+){{0,4}}?{BODY}\b(?!\W+(?:says?|warns?|alerts?))")]
def attacked(h): return any(p.search(h) for p in VICTIM)
_old=rule.passes
def passes(area,m,q):
    if _old(area,m,q): return True
    if area!='cyber': return False
    s=[x for x in m if not x['weak']]
    return len({x['o'] for x in s})>=2 and any(attacked(x['h']) for x in s)

NREF=11278   # headlines in 45 days with all ten outlets, the size version 1 was tuned on
WORDS=re.compile(rule.CYB.pattern+r"|\bcyber ?-?security (incident|breach|attack)",re.I)
class Rolling2(rule.Rolling):
    def at(s,day):
        new=day not in s.cache; x=super().at(day)
        if new:
            lo=(dt.date.fromisoformat(day)-dt.timedelta(days=s.back)).isoformat(); days=sum(lo<=d<=day for d in s.by)
            x.up+=math.log(NREF/(x.n*(s.back+1)/max(1,days)))
        return x

NAME='version 2'
NEEDS,OUTLETS=rule.NEEDS,rule.OUTLETS
def find(rows,days=None,areas=rule.AREAS):
    """Cyber by version 2, the other two areas by version 1. rule_v1's names are put back whatever happens."""
    rest=[a for a in areas if a!='cyber']; out=rule.find(rows,days,rest) if rest else []
    if 'cyber' not in areas: return out
    cyb,pas=rule.CYB,rule.passes
    try:
        rule.CYB,rule.passes=WORDS,passes
        H=[dict(r,k=rule.T(r['h']),a=rule.kind(r['h']),weak=bool(rule.CNOISE.search(r['h']) or not rule.CYB.search(r['h']))) for r in rows]
        return rule.run(H,'cyber',idf=Rolling2(H,days=days))+out
    finally: rule.CYB,rule.passes=cyb,pas
