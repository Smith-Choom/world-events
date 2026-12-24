"""Fixed checklist, version 5. decide(item) -> dict(step, basis, rule, points_to, against). No AI, no network."""
import re
BLOC=set("US CA GB IE FR DE IT ES PT NL BE LU DK NO SE FI IS EE LV LT PL CZ SK HU RO BG GR HR SI AL ME MK TR CY MT AT JP KR AU NZ RU UA BY MD GE".split())
I=re.I
NEG=(r"(?:\b(?:nothing|nobody|no one|none)\b|\bno (?:Russian )?(?:evidence|signs?|indications?|links?|connections?|ties?|proof|involvement)\b"
 r"|\b(?:not|\w+n['’]t|never) (?:a |an |the (?:result|work) of |(?:(?:believed|thought|suspected) to be |been |be |have )?(?:caus\w+|relat\w+|link\w+|tied?|attribut\w+|blam\w+|originat\w+|behind|responsible|involved|from|backed|sponsored|conduct\w+|carr\w+ out|hack\w*|attack\w*|breach\w*|target\w*|disrupt\w*|seiz\w*|t(?:ake[n]?|ook) down|dismantl\w*|shut(?:ting)? down|knock\w*|launch\w*|come from)\b)"
 r"|\brul(?:e[sd]?|ing) out\b|\bden(?:y|ies|ied|ying)\b|\b(?:dismiss(?:es|ed|ing)?|reject(?:s|ed|ing)?|refut(?:e[sd]?|ing)|unrelated|unlinked)\b)")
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
_USST=(r"(?:AL|AK|AR|AZ|CA|CO|CT|DE|FL|GA|HI|IA|ID|IL|IN|KS|KY|LA|MA|MD|ME|MI|MN|MO|MS|MT|NC|ND|NE|NH|NJ|NM|NV|NY|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VA|VT|WA|WI|WV|WY"
 r"|Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|West Virginia|Wisconsin|Wyoming"
 r"|Ala\.|Ariz\.|Ark\.|Calif\.|Colo\.|Conn\.|Del\.|Fla\.|Ill\.|Ind\.|Kan\.|Ky\.|La\.|Md\.|Mass\.|Mich\.|Minn\.|Miss\.|Mo\.|Mont\.|Neb\.|Nev\.|N\.H\.|N\.J\.|N\.M\.|N\.Y\.|N\.C\.|N\.D\.|Okla\.|Ore\.|Pa\.|R\.I\.|S\.C\.|S\.D\.|Tenn\.|Tex\.|Vt\.|Va\.|Wash\.|W\.Va\.|Wis\.|Wyo\.|Ontario|Scotland)")
# "Moscow, Washington" after "in", "near" or "at" is a town, unless the sentence goes on with both capitals: "in Moscow, Washington and Kyiv", "in Moscow, Washington says".
_TOWN=r"(?!(?:(?<=\bin )|(?<=\bnear )|(?<=\bat ))Moscow,\s*(?-i:Washington)(?:\s*[.;:!?]|$| (?-i:state)\b|,\s+(?-i:[a-z])))"
_M=_TOWN+r"Moscow(?!,\s*(?-i:"+_USST+r")\b)"
_INTEL=r"(?:GRU|FSB|SVR)"
STATE=re.compile(r"\b(?:(?i:Russian[- ](?:(?:state|government|military|intelligence)[- ])*(?:backed|linked|sponsored|aligned|nexus|supported|hackers?|spies|spy|agents?|operatives?)"
 r"|Russian[- ](?:(?:state|government|military|intelligence)[- ])+(?:actors?|groups?|units?|officers?)"
 r"|Russian[- ]cyber[- ]?(?:attacks?|operations?|espionage|warfare|campaigns?|actors?|groups?|units?|operatives?)"
 r"|(?:working for|came from|blam(?:es?|ed|ing)(?: \w+){0,4} on|attribut(?:es?|ed|ing)(?: \w+){0,4} to|blames?|accus(?:es?|ed|ing)|suspects?|points? to|on behalf of|hired by|linked to|tied to) (?:Russia(?:['’]s (?-i:"+_INTEL+r"))?|"+_M+r"|the Kremlin|(?:the )?Russian (?:government|state|military)|(?:the )?Russia(?:n|['’]s)(?: military)? intelligence|(?:the )?(?-i:"+_INTEL+r"))"
 r"|(?:Russia(?:n)?|Russia(?:n|['’]s)(?: military)? intelligence|(?:the )?Kremlin) (?:was |is |likely |probably )*(?:behind|responsible|(?:blamed|accused)(?=\s*(?:$|[,.;:!?]|(?:for|of|in|over|after|by)\b)))"
 r"|(?:Russia|Russia(?:n|['’]s)(?: military)? intelligence|(?:the )?Kremlin) (?:likely |probably )*(?:conducted|carried out|attacked|targets|targeted|hacked)(?! (?:by|in|with)\b)"
 r"|(?:Russia|Kremlin|"+_M+r")[- ](?:linked|backed|aligned|nexus|sponsored))"
 r"|(?<!\()"+_INTEL+r"[- ](?i:linked|backed|aligned|sponsored|hackers?|officers?|operatives?|agents?|units?|actors?|groups?|cyber[- ]?(?:attacks?|operations?|espionage|units?|groups?|actors?)|malware|spyware|wiper|botnet|(?:was |is |likely |probably )*(?:behind|responsible|(?:blamed|accused)(?=\s*(?:$|[,.;:!?]|(?:for|of|in|over|after|by)\b))|linked to|tied to|(?:conducted|carried out|attacked|targeted|hacked|breached|hit|disrupted)(?! (?:by|in|with)\b)))"
 r"|(?i:exploited|used|conducted|carried out|launched|hacked|attacked|breached|targeted|disrupted|caused|run|operated) by (?:the |Russia(?:['’]s|n) )?"+_INTEL+r"(?!\))"
 r"|Fancy Bear|Cozy Bear|Sandworm|APT ?2[89])\b")
# The US acting on something Russian: a US body and a word for the act in one sentence, and Russia in the words or as the place.
USBODY=re.compile(r"\b(?:U\.?S\.?|United States|Justice Department|Department of Justice|DOJ|FBI|Cyber Command|Secret Service|NSA|CIA)(?![\w])")
USACT=re.compile(r"\b(?:seiz(?:e[sd]?|ing|ure)|t(?:ook|ake[ns]?|aking) down|takedown|dismantl\w+|disrupt(?:s|ed|ing)?|shut(?:s|ting)? down|knock(?:s|ed) \w+ offline|cyber campaign|hacked into|(?<=US )targets|(?<=U\.S\. )targets)\b",I)
HIT=re.compile(r"\s*(?:$|[,.:;!?]|(?:by|after|as|amid|in|for|when|because|due|following|during|over|ahead|before|while|across|with|without|under|near|despite|until|since|from)\b)",I)   # what follows when the US side was hit
RUS=re.compile(r"\b(?:Russia\w*|Kremlin|"+_M+r"|(?<!\()(?:(?<!\bat )GRU(?!\s*(?:airport|terminal|flights?|international)\b)|FSB|SVR))\b")
SOFT=re.compile(r"\b(?:could|may|might|possibl[ey]|suspect\w*|whether|fears?|worr\w+|concerns?|weigh(?:s|ed|ing)?|consider(?:s|ed|ing)?|mull(?:s|ed|ing)?|debat(?:es?|ed|ing)|explor(?:es?|ed|ing)|plan(?:s|ned|ning)? to|prepar(?:es?|ed|ing) to|threaten(?:s|ed|ing)? to|poised to)\b",I)
MODAL=re.compile(r"\b(?:may|might|could|would|should|whether|weigh(?:s|ed|ing)?|consider(?:s|ed|ing)?|mull(?:s|ed|ing)?|debat(?:es?|ed|ing)|explor(?:es?|ed|ing)|plan(?:s|ned|ning)? to|prepar(?:es?|ed|ing) to|threaten(?:s|ed|ing)? to|poised to|looks? to|seeks? to|(?:asked|urged|told|wants?|hopes?|vow(?:s|ed)|fail(?:s|ed)|refuse[sd]?) to|if)\b",I)
RUCLAIM=re.compile(r"\b(?:(?:Russia(?:['’]s)?|Moscow|(?:the )?Kremlin|Putin|Lavrov|FSB|SVR|Russian (?:officials?|authorities|government|ministry|foreign ministry|diplomats?|state media|media|agency|intelligence|lawmakers?))(?: (?:foreign ministry|ministry|officials?|authorities|FSB|SVR|intelligence|media|agency))? (?:claims?|claimed|alleges?|alleged(?! to\b)|says?|said|asserts?|asserted|accuses?|blames?|charges?|(?:accused|blamed|charged|warns? (?:of|that)|warned (?:of|that)) (?:the )?(?:U\.?S\.?|United States|CIA|NSA|FBI|Washington|America|Cyber Command|Pentagon))|according to (?:Russia\w*|Moscow|(?:the )?Kremlin|the FSB))\b",I)
SPEECH=re.compile(r"[;:]|\b(?:hackers?|hacktivists?|attackers?|outages?)\b|\b(?:says?|said|warns?|warned|reports?|reported|confirms?|confirmed|blames?|accuses?|claims?|alleges?)\b(?! (?:it|they|its)\b)",I)
VICT=re.compile(r"\b(?:Ukrain\w+|North Korean|Chinese|Iranian|Anonymous) (?:hackers?|hacktivists?)\b(?! (?:hit|targeted|attacked|breached) by\b)([^,;:]*)$",I)   # somebody else's hackers, and Russia only in what they hit
# Russians as the ones who were robbed or hacked: "North Korean hackers steal tools from Russian hackers".
ROBBED=re.compile(r"\b(?:steals?|stole|stolen|stealing|cop(?:y|ies|ied)|leak(?:s|ed)?|t(?:akes?|aken|ook)|obtain(?:s|ed)?)\b(?:(?!\b(?:c[ao]mes?|coming|originat\w*|by|says?|said)\b)[^,.;:])* from (?:the |a )?$"
 r"|\b(?:hackers?|spies|agents|operatives) (?:have |had )?(?:hack(?:ed)?|breach(?:ed)?|attack(?:ed)?|infiltrated?|spied on) (?:into )?(?:the |a )?$",I)
SPIED=re.compile(r"\b(?:attack\w*|target\w*|interfer\w*|saw|seen|caught|watch\w*|learn\w*)\b",I)   # they hacked the Russian hackers and saw whom those attack
# Russian news outlets as the only voice for what the US did.
_RUMEDIA=r"(?:(?-i:TASS|RIA|RT)|Interfax|Sputnik|Izvestia|Russian (?:state )?(?:media|TV|television|news agenc(?:y|ies)|newspapers?))"
RUMEDIA=re.compile(r"\b"+_RUMEDIA+r"(?: Novosti)?(?::|,? (?:reports?|reported|says?|said|claims?|claimed|writes?|wrote|quotes?|quoted|cites?|cited)\b)|\b(?:according to|told) "+_RUMEDIA+r"\b",I)
# A later sentence that takes the claim back, or clears Russia. Russia's own denial does not count: that is no answer from whoever made the claim.
_CLAIM=r"(?:claims?|accusations?|allegations?|attribution|statements?|reports?)"
_RU=r"(?:Russia\w*|Moscow|Kremlin)"
BACK=re.compile(r"\b(?:withdr(?:ew|awn)|withdraws|retract(?:s|ed)|t(?:ook|akes|aken) back|walk(?:s|ed) back) (?:the|its|their|that|this|his|her|those) "+_CLAIM+r"(?=\s*(?:[.,;!]|$)|(?: \w+)? on (?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day\b(?!['’])| (?:later|last|this|yesterday|today)\b|[^.;]{0,40}\b"+_RU+r"\b)"
 r"|(?:^|\b(?:the|its|their|that|this|his|her|those) )"+_CLAIM+r" (?:(?:was|were|is|are|has|have|been|later|since|then) )*(?:withdrawn|retracted|taken back|(?:false|wrong|untrue|incorrect|mistaken)(?=\s*(?:[.,;!]|$)))"
 r"|\bwrong(?:ly)? (?:about|to (?:blame|accuse)|blamed|accused) (?:the )?"+_RU+r"\b"
 r"|\b"+_RU+r"(?: (?:state|military|government|intelligence|hackers?|spies|agents|services?)){0,3} (?:(?:was|were|is|are)(?: \w+ly)? not|(?:was|were|is|are)n['’]t|had no|played no|had nothing|has nothing) (?:involved|behind|responsible|to blame|part|role|hand|involvement|to do with)\b"
 r"|\bno (?:evidence|signs?|indications?|proof)\b[^.;]{0,30}\b"+_RU+r"(?: \w+)? (?:involvement|role|link|hand|was (?:involved|behind|responsible))\b"
 r"|\b(?:no (?:links?|ties?|connections?)|not (?:linked|tied|connected)) (?:to|with) (?:the )?"+_RU+r"\b"
 r"|\bruled out (?:the )?"+_RU+r"(?: \w+)? ?(?:involvement|role|link|hand|attack|sabotage)?\b"
 r"|\bno longer (?:believes?|thinks?|suspects?|blames?|accuses?)\b[^.;]{0,30}\b"+_RU+r"\b",I)
NOTBACK=re.compile(r"\b(?:Russia\w*|Moscow|Kremlin|Putin|Lavrov|Peskov|Zakharova)(?:['’]s)?(?: [\w-]+){0,3} (?:says?|said|den(?:y|ies|ied)|reject(?:s|ed)|dismiss(?:es|ed)|call(?:s|ed)|claim(?:s|ed)|insist(?:s|ed)|told|repeat(?:s|ed)|maintain(?:s|ed))\b"
 r"|(?:, (?:said|says)|\baccording to) (?:the )?(?:Russia\w*|Moscow|Kremlin|Putin|Lavrov|Peskov|Zakharova)\b|\b(?:whether|if|earlier (?:attacks?|incidents?|outages?|breach\w*)|(?:another|separate|different|previous) \w+)\b",I)
BG=re.compile(r"\b(?:ahead of|before|amid (?:fears|concerns|worries|tensions|warnings|talks)|during (?:a |the )?(?:Russia\w*|Moscow|Kremlin) (?:summit|talks|visit|meeting))\b[^,.;]*",I)
OTHER=re.compile(r"\b(?:ransomware|criminals?|gang|anarchists?|(?:far|extreme|left|right)[- ](?:left|right|wing)[\w-]* (?:extremists?|groups?|activists?|militants?)|Houthis?|Iran\w*[- ](?:state|linked|backed|hackers)|Chin\w+[- ](?:state|linked|backed|hackers)|North Korea\w*|Lazarus)\b",I)
def sents(t): return re.split(r"(?<!\b[A-Z]\.)(?<=[.!?;])\s+",t)
def back(s): return BACK.search(s) and not NOTBACK.search(s) and not RUMEDIA.search(s)
def not_a_doer(s,m,later):
    """The words name Russians, but as those who were robbed, as a news outlet, or in a claim that is taken back."""
    return ROBBED.search(s[:m.start()]) and not SPIED.search(s[m.end():]) or re.match(r"\s+"+_RUMEDIA+r"\b",s[m.end():]) or back(s) or any(map(back,later))
def said(rx,t):
    """The words found, unless the same sentence says it was not that."""
    rx=re.compile(rx,I) if isinstance(rx,str) else rx
    S=sents(t)
    for i,s in enumerate(S):
        m=rx.search(s)
        if m and rx is STATE and not_a_doer(s,m,S[i+1:]): continue
        v=VICT.search(s[:m.start()]) if m and rx is STATE else None
        if m and not re.search(NEG,s,I) and not (v and not re.search(r"\b(?:says?|said|warns?|blames?|by|from|after)\b",v.group(1),I)): return m.group(0)
def us_acts(t,countries):
    ru="RU" in countries; S=sents(t)
    if not (RUS.search(t) or ru): return None
    for i,s in enumerate(S):
        if re.search(NEG,s,I) or RUCLAIM.search(s) or RUMEDIA.search(s) or any(map(back,S[i+1:])): continue
        near=ru or any(RUS.search(BG.sub("",o)) for o in S[:i]+S[i+1:])   # Russia as the place, or named in another sentence
        for a in USBODY.finditer(s):
            for b in USACT.finditer(s):
                if us_did(s,a,b,near): return f"{a.group(0)} … {b.group(0)}"
def us_did(s,a,b,ru=False):
    """True when the US is the one who acts: "FBI seizes ...", "... seized by the FBI". Not "Russian hackers shut down a US utility"."""
    if MODAL.search(s[:b.start()]): return False
    if b.start()>=a.end():
        mid=s[a.end():b.start()]
        if b.group(0).lower()=="targets" and not re.search(r"(?:^|[,:;]|\b(?:the|says?|said|that|and|but|while|as))\s*$",s[:a.start()],I): return False
        if RUS.search(mid) or SPEECH.search(mid) or OTHER.search(mid) or STATE.search(s[:a.start()]) or HIT.match(s,b.end()): return False
        return ru or bool(RUS.search(BG.sub("",s[b.end():])))
    return bool(re.fullmatch(r"\s+(?:\w+ ){0,3}by (?:the |an? )?",s[b.end():a.start()])) and (ru or bool(RUS.search(s[:b.start()])))
def soft(t):
    """True when every sentence that names Russia as the doer only suspects it."""
    S=[s for s in sents(t) if STATE.search(s)]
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
