"""Fixed checklist, version 4. decide(item) -> dict(step, basis, rule, points_to, against). No AI, no network."""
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
HACK=re.compile(r"\b(?:cyber[- ]?attacks?|cyber (?:incident|operation|event)|hack(?:ed|ers?|ing)|malware|botnet|cyber[- ]?espionage|DDoS|denial[- ]of[- ]service|wiper)\b",I)
DELIB=re.compile(r"\b(?:sabotage\w*|deliberate\w*|arson\w*|bomb attack|jamm(?:ed|ing)|spoofing|intentionally|explosives?[- ]laden)\b",I)
# Russia named as the one who did it: its state, its spies and soldiers, its hackers, or the known names of its hacking groups.
STATE=re.compile(r"\b(?:(?i:Russian[- ](?:state|government|military|intelligence|spies|spy|agents?|operatives|hackers|cyber|backed|linked|sponsored|aligned)[\w-]*"
 r"|(?:working for|came from|blam(?:es?|ed|ing)(?: \w+){0,4} on|blames?|accus(?:es?|ed|ing)|suspects?|points? to|on behalf of|hired by|linked to|tied to) (?:Russia|Moscow|the Kremlin)"
 r"|Russia(?:n)? (?:was |is |likely |probably )*(?:behind|responsible)"
 r"|Russia (?:likely |probably )*(?:conducted|carried out|attacked|targets|targeted|hacked)(?! (?:by|in)\b)"
 r"|(?:Russia|Kremlin)[- ](?:linked|backed|aligned|nexus|sponsored))|GRU|FSB|SVR|Fancy Bear|Cozy Bear|Sandworm|APT ?2[89])\b")
# The US acting on something Russian: a US body and a word for the act in one sentence, and Russia in the words or as the place.
USBODY=re.compile(r"\b(?:U\.?S\.?|United States|Justice Department|Department of Justice|DOJ|FBI|Cyber Command|Secret Service|NSA|CIA)(?![\w])")
USACT=re.compile(r"\b(?:seiz(?:e[sd]?|ing|ure)|t(?:ook|ake[ns]?|aking) down|takedown|dismantl\w+|disrupt(?:s|ed|ing)|shut(?:s|ting)? down|knock(?:s|ed) \w+ offline|cyber campaign|hacked into|(?<=US )targets|(?<=U\.S\. )targets)\b",I)
HIT=re.compile(r"\s*(?:$|[,.:;!?]|(?:by|after|as|amid|in|for|when|because|due|following|during|over)\b)",I)   # what follows when the US side was hit
RUS=re.compile(r"\b(?:Russia\w*|Kremlin|Moscow|GRU|FSB|SVR)\b")
SOFT=re.compile(r"\b(?:could|may|might|possibl[ey]|suspect\w*|whether|fears?|worr\w+|concerns?)\b",I)
OTHER=re.compile(r"\b(?:ransomware|criminals?|gang|anarchists?|(?:far|extreme|left|right)[- ](?:left|right|wing)[\w-]* (?:extremists?|groups?|activists?|militants?)|Houthis?|Iran\w*[- ](?:state|linked|backed|hackers)|Chin\w+[- ](?:state|linked|backed|hackers)|North Korea\w*|Lazarus)\b",I)
def said(rx,t):
    """The words found, unless the same sentence says it was not that."""
    rx=re.compile(rx,I) if isinstance(rx,str) else rx
    for s in re.split(r"(?<=[.!?;])\s+",t):
        m=rx.search(s)
        if m and not re.search(NEG,s,I): return m.group(0)
def us_acts(t,countries):
    if not (RUS.search(t) or "RU" in countries): return None
    for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z‘“\"'])",t):
        if re.search(NEG,s,I): continue
        for a in USBODY.finditer(s):
            for b in USACT.finditer(s):
                if us_did(s,a,b): return f"{a.group(0)} … {b.group(0)}"
def us_did(s,a,b):
    """True when the US is the one who acts: "FBI seizes ...", "... seized by the FBI". Not "Russian hackers shut down a US utility"."""
    if b.start()>=a.end():
        return not RUS.search(s[a.end():b.start()]) and not STATE.search(s[:a.start()]) and not HIT.match(s,b.end())
    return bool(re.fullmatch(r"\s+(?:\w+ ){0,3}(?:by|in) (?:the |an? )?",s[b.end():a.start()]))
def soft(t):
    """True when every sentence that names Russia as the doer only suspects it."""
    S=[s for s in re.split(r"(?<=[.!?;])\s+",t) if STATE.search(s)]
    return bool(S) and all(SOFT.search(s) for s in S)
def decide(x):
    """x: kind (outage|dip|hole|paper|travel), text, countries, sources (count), official, gov_hole, ransomware, by_state"""
    t=x.get("text") or ""; bloc=any(c in BLOC for c in x.get("countries",[])); n=x.get("sources",1)
    to,ag=[],[]; R=lambda s,b,r:dict(step=s,basis=b,rule=r,to=to,against=ag)
    if x.get("official"): return R("Official statement","solid",1)
    some="solid" if n>1 else "some"
    if x["kind"]=="dip": return R("Cannot tell","thin",3)
    if x["kind"]=="hole":
        s=said(STATE,t)
        if s: to.append(f"a named source points to Russia: “{s}”"); return R("Likely",some,5)
        if x.get("gov_hole"): to.append("a government warning names this hole"); return R("Possible","some",7)
        if x.get("ransomware"): ag.append("criminal use on record"); return R("Very unlikely","some",8)
        return R("Cannot tell","thin",13)
    if x["kind"] in("paper","travel"):
        if re.search(r"\bRussia",t): return R("Official statement","solid",10)
        if x["kind"]=="travel" and re.search(r"\b(?:crime|terroris\w+|unrest|health|disaster|kidnap\w*)\b",t,I): ag.append("ordinary reason"); return R("Very unlikely","some",10)
        return R("Unlikely","thin",10)
    u=us_acts(t,x.get("countries",[]))
    if u: to.append(f"a named source says the US acted against something Russian: “{u}”"); return R("Likely",some,11)
    war=any(c in("UA","RU") for c in x.get("countries",[])) or not bloc
    w=said(WAR,t) if war else None
    if w: ag.append(f"open fighting: “{w}”"); return R("Unlikely",some,2)
    m=NOATT.search(t)
    if m: ag.append(f"a named source says it was not an attack: “{m.group(0)}”"); return R("Very unlikely",some,2)
    h,d,s,o=said(HACK,t),said(DELIB,t),said(STATE,t),said(OTHER,t)
    if s and (h or d):
        to.append(f"a named source points to Russia: “{s}”")
        return R("Possible" if soft(t) else "Likely",some,5)
    if o: ag.append(f"somebody else: “{o}”"); return R("Unlikely",some,4)
    if h or d:   # an attack, but nobody named: an ordinary word such as “snowy” or “election” does not settle it
        if "UA" in x.get("countries",[]): to.append(f"an attack on Ukraine: “{h or d}”"); return R("Possible",some,6)
        if bloc: return R("Cannot tell","thin",12)
        ag.append("place"); return R("Unlikely",some,6)
    for name,rx in ORD:
        w=said(rx,t)
        if w: ag.append(f"{name}: “{w}”"); return R("Very unlikely",some,2)
    if bloc: return R("Cannot tell","thin",9)
    ag.append("place"); return R("Unlikely","thin",9)
