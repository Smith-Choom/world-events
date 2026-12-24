"""Version 1 of the fixed rule: headlines in, large events out. No AI. Standard library only.

Kept as it was frozen in the study, so it can be compared with it line by line. Two things were added: Rolling
takes the days that were well read, and find() at the end, which is all the rest of the program knows about a rule.
"""
import re,math,json,collections,datetime as dt,unicodedata
CYBERPRESS={'BleepingComputer','The Record','CyberScoop','TechCrunch'}
I=re.I
CYB=re.compile(r"\bcyber ?-?(attacks?|incident|heist|breach|operation|assault|criminals)|\bcyber\b(?=.*\b(outage|offline|disrupt|shut))|\bhack(s|ed|er|ers|ing)?\b|\bransomware\b|\bdata (breach|leak|theft)\b|\bbreach(es|ed)?\b(?=.*\b(data|customer|record|system|account|security|million|patient)s?\b)|\b(data|security|system|network)s?\b.*\bbreach|\bmalware\b|php2shell|\bstole(n)?\b.*\b(data|records|crypto)",I)
CNOISE=re.compile(r"\b(sentenced|jailed|arrest\w*|charged|extradit\w*|pleads?|guilty|indict\w*|lawsuit|sues?|settle\w*|fined?|bounty|life ?hacks?|growth hack|review|podcast|webinar|how to|what to know|what we know|opinion|years? (ago|later)|hackathon|biohack\w*|patch(es|ed)?|flaws?|zero[- ]days?|vulnerabilit\w*|bugs?|exploits?|phishing|botnet|spyware|warns? (of|that)|bill|legislation|insurance|stocks?|shares|startups?|raises|funding|tips|quiz|movie|film|book|contract|antitrust|ceasefire|truce|border|treaty)\b",I)
MIL=re.compile(r"\b(air ?strikes?|strikes?|struck|missiles?|drones?|shell(ing|ed)|bomb(s|ed|ing|ings)?|attack(s|ed)?|offensive|invasion|invade[sd]?|troops|soldiers|warships?|tankers?|killed|kills?|massacre|seiz\w+|captur\w+|shot down|shoots down|peacekeepers?|ceasefire|truce)\b",I)
MHARD=re.compile(r"\b(air ?strikes?|missiles?|drones?|bomb(s|ed|ing|ings)?|warships?|tankers?|troops|soldiers|military|army|navy|rebels?|forces|houthis?|rsf|peacekeepers?|shell(ing|ed)|offensive|invasion|war|centcom|pentagon|irgc|hormuz|nato)\b",I)
MNOISE=re.compile(r"\b(police|shooting|gunman|shark|dog|teen|school shooting|trial|court|sentenced|charged|opinion|analysis|explained|explainer|what to know|what we know|why|how|who is|photos?|in pictures|anniversary|film|movie|game|review|stocks?|markets?|prices?|labor|union|workers|walkout|teachers|nurses|heart attack|panic|podcast|museum|ai|election|poll|list of key events|day \d+|recap|live|liveblog|crash|lightning|heat|hacke?\w*|cyber\w*)\b|\?",I)
POL=re.compile(r"\b(resign(s|ed|ation)?|steps? down|ousts?|ousted|impeach\w*|removed from office|toppled|coup|sworn in|re-?elected|wins? (the )?(\w+ )?(presidential|general|parliamentary|national)?\s?(re)?-?election|wins? (\w+ ){0,3}(presidency|vote|runoff)|concedes?|collapses?|no[- ]confidence|dissol\w+ parliament|state of emergency|emergency rule|martial law|diplomatic ties|(cuts?|severs?|breaks?) ties|expels?|sanctions|clos\w+ (its |the |all )?border|border clos\w+|treaty|trade deal|tariffs? (deal|cut|truce)|trade truce|nuclear (deterren\w+|umbrella|deal|pact)|convicted|declares? (independence|emergency)|snap election|new prime minister|pm confirmed|summit)\b",I)
PNOISE=re.compile(r"\b(opinion|analysis|explained|explainer|what to know|what we know|why|how|who is|could|might|may|poll|coach|ceo|football|club|university|mayor|sheriff|school|bishop|chief executive|minister of|governor|senator|house|congressman|photos?|podcast|live|liveblog|film|calls? (for|to)|urges?|mulls?|threatens?|considers?|weighs?|seeks?|board|editor|judge|police|league|fifa|olympic)\b|\?",I)
STOP=set("""the a an and or of in on at to for from by with as is are was were be been it its this that his her their our we you they he she has have had will would can not no new after over amid into up out off about more than under against during before says say said warns warn report reports reported officials official news world latest live first two three four five six seven eight nine ten dozens hundreds thousands million millions billion people year years day days week weeks month months us u.s uk eu government state states president minister prime leader country national international attack attacks attacked cyberattack cyberattacks cyber hack hacks hacked hacker hackers hacking breach breaches breached data security ransomware incident system systems customer customers stolen steal steals stole confirms confirm confirmed disrupts disrupt disrupted disruption hit hits service services online offline website websites company companies firm major massive killed kill kills dead death deaths strike strikes struck missile missiles drone drones war military army forces soldiers troops airstrike airstrikes ship ships election elections vote votes win wins results resigns resign resignation sanctions deal talks ties emergency parliament party what how why who where when which group claims claim claimed exposes exposed information personal accounts access just back still get gets make makes take takes takes may could top most been being one some all other others also only now near least between while around another part set help including big end call calls so do does""".split())
SCALE=re.compile(r"\b(hospitals?|patients?|water|power grid|electricity|energy|airports?|airlines?|banks?|banking|supermarkets?|grocery|government|governments?|federal|courts?|pentagon|military|states|nationwide|countries|billion|unemployment|benefits|pensions?|railway|fuel|refinery|city|county|ministry|agency|department)\b",I)
BIGN=re.compile(r"\b(\d+(?:\.\d+)?) ?(million|billion|m|bn)\b",I)
def fold(s): return unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()
def toks(h):
    out=[]
    for w in re.findall(r"[a-z0-9][a-z0-9.]*",re.sub(r"[’']s\b|[’']","",fold(h))):
        w=w.strip('.')
        if len(w)<3 or w in STOP or w.isdigit(): continue
        if len(w)>4 and w.endswith('s') and not w.endswith('ss'): w=w[:-1]
        if w not in STOP: out.append(w)
    return set(out)
ALIAS={'french':'france','australian':'australia','canadian':'canada','ottawa':'canada','british':'britain','polish':'poland','iranian':'iran','tehran':'iran','sudanese':'sudan','israeli':'israel','russian':'russia','moscow':'russia','ukrainian':'ukraine','saudi':'saudi','riyadh':'saudi','yemeni':'yemen','houthi':'yemen','fridge':'refrigerator','freezer':'refrigerator','refrigeration':'refrigerator','supermarket':'supermarket','grocery':'supermarket','grocer':'supermarket','japanese':'japan','serbian':'serbia','belgian':'belgium','colombian':'colombia','malaysian':'malaysia','philippine':'philippines','estonian':'estonia','danish':'denmark','brazilian':'brazil','paraguayan':'paraguay','mongolian':'mongolia','ethiopian':'ethiopia','bangladeshi':'bangladesh','iraqi':'iraq','kuwaiti':'kuwait','polands':'poland','irans':'iran','sudans':'sudan','yemens':'yemen','ethiopias':'ethiopia','pakistans':'pakistan','serbias':'serbia','saudis':'saudi','israels':'israel','russias':'russia','ukraines':'ukraine','perm':'russia','spanish':'spain','swedish':'sweden','thai':'thailand','dutch':'netherlands'}
US=re.compile(r"\b(US|U\.S\.|midterms?|democrats?|republicans?|senate|trump)\b|^us ",I)
def T(h): return {ALIAS.get(t,t) for t in toks(h)}
CHARD=re.compile(r"\b(sentenced|jailed|extradit\w*|pleads?|guilty|lawsuit|sues?|bounty|life ?hacks?|review|podcast|webinar|how to|opinion|hackathon|biohack\w*|insurance|stocks?|shares|startups?|raises|funding|tips|quiz|movie|film|book|antitrust|ceasefire|truce|treaty|dies|fake|briefing)\b",I)
HOLE=re.compile(r"\b(critical|emergency|widespread|php\w*)\b.*\b(flaws?|vulnerabilit\w*|patch\w*|bug)\b|php2shell|\bvulnerabilit\w*\b.*\b(internet|websites?|millions)",I)
CC='afghanistan albania algeria argentina armenia australia austria azerbaijan bahrain bangladesh belarus belgium bolivia bosnia brazil britain bulgaria cambodia canada chile china colombia congo croatia cuba cyprus czech denmark ecuador egypt estonia ethiopia eritrea finland france georgia germany ghana greece guinea haiti honduras hungary iceland india indonesia iran iraq ireland israel italy japan jordan kenya korea kosovo kuwait latvia lebanon libya lithuania malaysia mali mexico moldova mongolia morocco myanmar nepal netherlands dutch nicaragua niger nigeria norway pakistan palestinian panama paraguay peru philippines poland portugal qatar romania russia rwanda saudi senegal serbia singapore slovakia somalia spain spanish sudan sweden swedish switzerland syria taiwan tanzania thailand thai tunisia turkey uganda ukraine uruguay uzbekistan venezuela vietnam yemen zambia zimbabwe icc eu'.split(); CC=set(CC)
LEAD=re.compile(r"\b(president|prime minister|premier|pm|chancellor|government|king|parliament|coalition)\b",I)
FALL=re.compile(r"\b(resign(s|ed|ation)?|quits?|steps? down|ousts?|ousted|impeach\w*|remov(ed|es)|toppled|coup|sworn in|collapses?|no[- ]confidence|confirm(s|ed)|convicted)\b",I)
ELECT=re.compile(r"\b(re-?election|election|runoff|presidency|vote)\b.*\b(win|wins|won|victory|concedes?|defeat(s|ed)?|results?|loses?|beats?|exit polls?)\b|\b(win|wins|won|victory|concedes?|defeat(s|ed)?|results?|loses?|beats?|exit polls?)\b.*\b(re-?election|election|runoff|presidency|vote)\b|\bsnap election\b|\bmidterms?\b.*\b(win|wins|won|flip|control|majority|results?)\b|\b(win|wins|won|flip|control|majority)\b.*\b(midterms?|house|senate|congress)\b",I)
ACT=re.compile(r"\b(state of emergency|emergency rule|martial law|(diplomatic|breaks?|cuts?|severs?) (diplomatic )?(ties|relations)|expels? .*(ambassador|diplomat)|clos\w+ .*border|border clos\w+|sanctions package|(imposes?|new|issues) .*sanctions|sanctions (international|rwanda|russia|china|iran)|treaty|trade (deal|truce|agreement)|tariff (deal|cut|cuts|truce)|nuclear (deterren\w+|umbrella|pact))\b",I)
PHARD=re.compile(r"\b(opinion|analysis|podcast|photos?|coach|ceo|football|club|university|mayor|sheriff|school|bishop|tennessee|ambassador|vice president|governor|ecb|central bank|transport|police|film|calls? (for|to)|urges?|mulls?|threatens?|weighs?|seeks?|editor|judge|primary|state house|what time|how|why|test|fifa|olympic|waives?|eases?)\b|\?",I)
def politics(h,k):
    c=bool(k&CC) or bool(re.search(r"\b(u\.?s\.?|american|trump|democrats|republicans)\b",h,I))
    if PHARD.search(h) and not re.search(r"\b(duterte|impeach\w*)\b",h,I): return False
    return c and bool((LEAD.search(h) and FALL.search(h) and k&CC) or ELECT.search(h) or ACT.search(h))
MEXTRA=re.compile(r"\b(ships?|tankers?|vessels?)\b.*\b(hit|struck|attacked|sunk)\b.*",I)
MHARDNO=re.compile(r"\b(bomb threats?|sale|sell|mother of all bombs|tests?|north korea fires|base fire|fire at|cancels?)\b",I)
def kind(h,o=''):
    if (CYB.search(h) or HOLE.search(h)) and not CHARD.search(h): return 'cyber'
    if (MIL.search(h) and MHARD.search(h) or MEXTRA.search(h)) and not MNOISE.search(h) and not MHARDNO.search(h): return 'military'
    if politics(h,T(h)): return 'politics'
class IDF:
    """How common a word is. It counts at most CAP times a day, so a huge story cannot make its own name look common."""
    CAP=2
    def __init__(s,heads):
        d=collections.Counter((h['d'],t) for h in heads for t in h['k']); s.c=collections.Counter(); s.n=len(heads); s.up=0.
        for (_,t),n in d.items(): s.c[t]+=min(n,s.CAP)
    def w(s,t): return math.log((s.n+1)/(s.c[t]+1))+s.up
class Rolling:
    """The same, but on each day it knows only the 45 days up to that day, as a live run would."""
    def __init__(s,heads,back=45,days=None):
        by=collections.defaultdict(list)
        for h in heads:
            if days is None or h['d'] in days: by[h['d']].append(h)
        s.by=by; s.back=back; s.cache={}
    def at(s,day):
        if day not in s.cache:
            lo=(dt.date.fromisoformat(day)-dt.timedelta(days=s.back)).isoformat()
            s.cache[day]=IDF([h for d,v in s.by.items() if lo<=d<=day for h in v])
            s.cache[day].up=math.log(max(1,s.back/max(1,sum(lo<=d<=day for d in s.by))))  # short history: same scale
        return s.cache[day]
P={'cyber':dict(span=2,sim=.3,one=7.4,frac=.2),'military':dict(span=2,sim=.4,one=7.4,frac=.35),'politics':dict(span=1,sim=.5,one=6.8,frac=.2)}
COMMON={'france','britain','russia','ukraine','iran','israel','china','yemen','saudi','sudan','trump','bank'}
def group(rows,idf,p):
    """A report joins a group only when it fits a good part of the group, not one member of it."""
    W={}
    def w(t):
        if t not in W: W[t]=idf.w(t)*(.5 if t in COMMON else 1)
        return W[t]
    G=[]; roll=idf if isinstance(idf,Rolling) else None; now=None
    for r in sorted(rows,key=lambda r:(r['d'],r['o'],r['h'])):
        if roll and r['d']!=now: now=r['d']; idf=roll.at(now); W.clear()
        best=None;bs=0;d=dt.date.fromisoformat(r['d']); a=sum(w(t) for t in r['k'])
        for g in G:
            if (d-g['last']).days>p['span'] or not (r['k']&g['all']): continue
            fit=0;top=0
            for m in g['m']:
                sh=r['k']&m['k']
                if not sh: continue
                ws=sum(w(t) for t in sh); sc=ws/max(min(a,m['w']),1)
                if (len(sh)>=2 and sc>=p['sim']) or (max(w(t) for t in sh)>=p['one'] and sc>=.2): fit+=1; top=max(top,sc)
            f=fit/len(g['m'])
            if f>=p['frac'] and f*top>bs: best,bs=g,f*top
        r['w']=a
        if best is None: best={'m':[],'last':d,'all':set()}; G.append(best)
        best['m'].append(r); best['all']|=r['k']; best['last']=max(best['last'],d)
    return G
DEAD=re.compile(r"\b(?:kills?|killed|killing|dead|deaths?)\b(?:\W+\w+){0,4}?\W+(\d{2,4})\b|\b(\d{2,4})\b(?:\W+\w+){0,4}?\W+(?:killed|dead|die)\b",I)
def passes(area,m,q):
    """The size test, on the reports held so far."""
    o={x['o'] for x in m}; gen=o-CYBERPRESS; txt=' ; '.join(x['h'] for x in m)
    if area=='cyber':
        strong=[x for x in m if not x['weak']]; so={x['o'] for x in strong}; st=' ; '.join(x['h'] for x in strong)
        big=any(float(n)*(1000 if u.lower() in('billion','bn') else 1)>=q['mil'] for n,u in BIGN.findall(st))
        return len(so-CYBERPRESS)>=q['gen'] or (len(so)>=q['all'] and (bool(SCALE.search(st)) or big)) or len(gen)>=q['weakgen'] and bool(so)
    if area=='military':
        dead=max([int(a or b) for a,b in DEAD.findall(txt) if int(a or b)<1900] or [0])
        return len(gen)>=q['gen'] or (len(gen)>=2 and dead>=q['dead'])
    return len(gen)>=q['gen']
Q={'cyber':dict(mil=5,gen=2,all=2,weakgen=3),'military':dict(gen=3,dead=50),'politics':dict(gen=2)}
def run(H,area,q=None,p=None,idf=None,days=2):
    q=q or Q[area]; p=p or P[area]; rows=[h for h in H if h['a']==area]
    G=group(rows,idf or IDF(H),p); out=[]
    for g in G:
        m=g['m']; shown=None
        for day in sorted({r['d'] for r in m}):
            win=[r for r in m if 0<=(dt.date.fromisoformat(day)-dt.date.fromisoformat(r['d'])).days<=days]
            if passes(area,win,q): shown=day; break
        if shown: out.append({'day':shown,'first':m[0]['d'],'m':m,'area':area})
    out.sort(key=lambda e:e['day'])
    if area!='politics': return out
    # Politics: the same country again within 4 days is a new report on the same matter, not a new entry.
    kept=[]
    for e in out:
        c=collections.Counter(t for m in e['m'] for t in (m['k']&CC)|({'US'} if ELECT.search(m['h']) and US.search(m['h']) else set())); e['c']={t for t,n in c.items() if n*2>=len(e['m'])}
        old=next((k for k in kept if k['c']&e['c'] and (dt.date.fromisoformat(e['day'])-k['until']).days<=4),None)
        if old: old['m']+=e['m']; old['until']=dt.date.fromisoformat(e['day'])
        else: e['until']=dt.date.fromisoformat(e['day']); kept.append(e)
    return kept


NAME='version 1'
NEEDS=45        # days of headlines it compares a word with
OUTLETS=('New York Times','Al Jazeera','CNN','CBS News','The Guardian','France 24','BleepingComputer','The Record','CyberScoop','TechCrunch')
AREAS=('cyber','military','politics')
def find(rows,days=None,areas=AREAS):
    """rows: dicts with o (outlet), d (day), h (headline), u (link). days: the days read well enough to count words on,
    or None for every day that has a row. areas: which kinds are wanted. Returns [{'area','day','first','m': rows}], each row as it came in."""
    H=[dict(r,k=T(r['h']),a=kind(r['h']),weak=bool(CNOISE.search(r['h']) or not CYB.search(r['h']))) for r in rows]
    R=Rolling(H,days=days); out=[]
    for a in areas: out+=run(H,a,idf=R)
    return out
