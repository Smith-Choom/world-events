"""Fixed checklist. decide(item) -> dict(step, basis, rule, points_to, against). No AI, no network."""
import re
BLOC=set("US CA GB IE FR DE IT ES PT NL BE LU DK NO SE FI IS EE LV LT PL CZ SK HU RO BG GR HR SI AL ME MK TR CY MT AT JP KR AU NZ RU UA BY MD GE".split())
I=re.I
NEG=r"(?:\bno (?:evidence|sign|signs|indication|indications)\b|\bnot (?:a |an |the result of |caused by |related to )|\bruled? out\b|\bdenie[sd]\b)"
NOATT=re.compile(r"\b(?:not|no|rules? out|ruled out|non-malicious)\b[^.;]{0,60}\b(?:cyber[- ]?attack|malicious|targeted attack|foul play|cybersecurity incident|software issue|to do with cyber)\b",re.I)
ORD=[("weather or a natural disaster",r"\b(?:storms?|hurricane|typhoon|cyclone|flood\w*|earthquake|quake|snow\w*|rain\w*|winds?|landslide|volcan\w+|eruption|tornado|wildfires?)\b"),
("a government order or exams",r"\b(?:exams?|examinations?|baccalaureate|government[- ]imposed|imposed by|regulator|authorities (?:have )?(?:ordered|restrict\w*|cut|block\w*)|crackdown|curfew|internet shutdown|censorship|order(?:ed)? (?:by|to))\b"),
("protests or politics at home",r"\b(?:protests?|demonstrations?|unrest|riots?|elections?|coup|opposition|rall(?:y|ies))\b"),
("a power cut",r"\b(?:power (?:outages?|cuts?|blackouts?|failures?|grid)|blackout of electricity|electricity|power shutdowns?|voltage|tripped lines|grid (?:failure|collapse)|national grid)\b"),
("a technical fault",r"\b(?:technical (?:fault|issue|problem|failure)s?|software (?:update|bug|fault|issue|error)s?|backbone issue|stray bullet|(?:recent|faulty) [\w ]{0,20}update|configuration|misconfigur\w+|maintenance|equipment failure|router (?:failure|issue)|(?:cable|fib(?:re|er)) (?:fault|failure)|substation|fire at|accident(?:al|ally)?|fishing)\b")]
WAR=re.compile(r"\b(?:airstrikes?|air strikes?|strikes?|shelling|missiles?|drones?|bomb\w*|war|(?:UAV|aerial|Russian|Ukrain\w+) attacks?|bombardment|armed conflict|offensive|invasion|fighting|clashes|troops)\b",I)
HACK=re.compile(r"\b(?:cyber[- ]?attacks?|cyber (?:incident|operation|event)|hack(?:ed|ers?|ing)|malware|DDoS|denial[- ]of[- ]service|wiper)\b",I)
DELIB=re.compile(r"\b(?:sabotage\w*|deliberate\w*|jamm(?:ed|ing)|spoofing|intentionally|explosives?[- ]laden)\b",I)
STATE=re.compile(r"\b(?:Russian[- ](?:state|government|military|intelligence|backed|linked|sponsored|aligned)[\w-]*|(?:working for|came from|blamed?s?|suspects?|points? to) Russia|Russia[- ](?:linked|backed|aligned|nexus)|GRU|FSB|SVR|US (?:state|government|military|intelligence)[- ]?(?:backed|sponsored)?|NSA|CIA|Cyber Command)\b")
OTHER=re.compile(r"\b(?:ransomware|criminals?|gang|Iran\w*[- ](?:state|linked|backed|hackers)|Chin\w+[- ](?:state|linked|backed|hackers)|North Korea\w*|Lazarus)\b",I)
def said(rx,t):
    """The words found, unless the same sentence says it was not that."""
    rx=re.compile(rx,I) if isinstance(rx,str) else rx
    for s in re.split(r"(?<=[.!?;])\s+",t):
        m=rx.search(s)
        if m and not re.search(NEG,s,I): return m.group(0)
def decide(x):
    """x: kind (outage|dip|hole|paper|travel), text, countries, sources (count), official, gov_hole, ransomware, by_state"""
    t=x.get("text") or ""; bloc=any(c in BLOC for c in x.get("countries",[])); n=x.get("sources",1)
    to,ag=[],[]; R=lambda s,b,r:dict(step=s,basis=b,rule=r,to=to,against=ag)
    if x.get("official"): return R("Official statement","solid",1)
    some="solid" if n>1 else "some"
    if x["kind"]=="dip": return R("Cannot tell","thin",3)
    if x["kind"]=="hole":
        if x.get("gov_hole"): to.append("a government warning names this hole"); return R("Possible","some",7)
        if x.get("ransomware"): ag.append("criminal use on record"); return R("Very unlikely","some",8)
        return R("Unlikely","thin",8)
    if x["kind"] in("paper","travel"):
        if re.search(r"\bRussia",t): return R("Official statement","solid",10)
        if x["kind"]=="travel" and re.search(r"\b(?:crime|terroris\w+|unrest|health|disaster|kidnap\w*)\b",t,I): ag.append("ordinary reason"); return R("Very unlikely","some",10)
        return R("Unlikely","thin",10)
    war=any(c in("UA","RU") for c in x.get("countries",[])) or not bloc
    w=said(WAR,t) if war else None
    if w: ag.append(f"open fighting: “{w}”"); return R("Unlikely",some,2)
    m=NOATT.search(t)
    if m: ag.append(f"a named source says it was not an attack: “{m.group(0)}”"); return R("Very unlikely",some,2)
    s=said(STATE,t); hd=said(HACK,t) or said(DELIB,t)
    for name,rx in ([] if (s and hd) else ORD):
        if hd and name in("a power cut","a technical fault"): continue
        w=said(rx,t)
        if w: ag.append(f"{name}: “{w}”"); return R("Very unlikely",some,2)
    h,d,s,o=said(HACK,t),said(DELIB,t),said(STATE,t),said(OTHER,t)
    if o and not s: ag.append(f"somebody else: “{o}”"); return R("Unlikely",some,4)
    if s and (h or d): to.append(f"a named source points to a state: “{s}”"); return R("Likely",some,5)
    if h or d:
        to.append(f"a named source says: “{h or d}”")
        if bloc: return R("Possible",some,6)
        ag.append("place"); return R("Unlikely",some,6)
    if bloc: return R("Cannot tell","thin",9)
    ag.append("place"); return R("Unlikely","thin",9)
