"""The fixed rule for GDELT's titles: thousands of outlets, many of them printing the same agency story. No AI.
Made on 2026-10-15 to 2026-11-07 and frozen before it was scored on the days after. Standard library only.

1. Keep titles with words for an attack (rule_v1, rule_v2). Take the site's name off. Copies of one wording are one unit.
2. Titles of the last few days that share two telling words (big_words.txt says how common a word is) are one story.
3. Count the outlets that have a headline of their OWN: each wording counts once and each outlet once.
4. Large: enough such outlets. Fewer will do when the headlines name a public body or service, or many dead.
5. Later news goes to the entry that is already there, unless it is suddenly far more than that entry ever had."""
import re,math,collections,itertools,pathlib,datetime as dt
from . import rule_v1 as R, rule_v2 as R2
I=re.I
_SEP=re.compile(r"\s+(?:[|\u2013\u2014\u2022-]|::|\u00bb)\s+|\s*\|\s*")
def plain(s): return re.sub(r"[^a-z0-9]","",R.fold(s))
def bare(title,outlet):
    """The headline without the site's name before or after it."""
    host=plain(outlet.rsplit('.',1)[0]); t=title.strip()
    for _ in range(3):
        m=list(_SEP.finditer(t))
        if not m: break
        a,b=t[:m[-1].start()].strip(),t[m[-1].end():].strip(); p=plain(b)
        words=b.split(); name=len(words)<=5 and all(w[:1].isupper() or w[:1].isdigit() or w.lower() in('and','of','the','&','|') for w in words)
        if len(a)>=20 and (not p or p in host or host in p or name or ('|' in m[-1].group() and len(b)<=60)): t=a; continue
        a,b=t[:m[0].start()].strip(),t[m[0].end():].strip(); p=plain(a)
        if len(b)>=20 and (p in host or host in p): t=b; continue
        break
    return t
_W=re.compile(r"[a-z0-9]+")
def wording(h): return frozenset(_W.findall(R.fold(h)))
def alike(a,b): return len(a&b)>=.7*len(a|b)
def own(rows):
    """How many outlets have a headline of their own: wordings that are not copies, each with a different outlet."""
    by={}
    for r in rows: by.setdefault(r['c'],set()).add(r['o'])
    owner={}
    def place(c,seen):
        for o in sorted(by[c]):
            if o in seen: continue
            seen.add(o)
            if o not in owner or place(owner[o],seen): owner[o]=c; return True
        return False
    return sum(place(c,set()) for c in sorted(by,key=lambda c:(len(by[c]),c)))

COMMON=R.COMMON|{'europe','india','indian','america','american','chinese','north','south','west','east','united','kingdom','bank','school','hospital','city','county','university','health','police','crypto','department'}
class Rarity:
    LEAST=20      # words seen less often than this are not in the table and count as this rare
    def __init__(s,path=pathlib.Path(__file__).parent.parent/'data'/'big_words.txt'):
        L=path.read_text(encoding='utf-8').split('\n'); s.n=int(L[1]); s.df={}
        for l in L[2:]:
            if l: w,c=l.split(' '); s.df[w]=int(c)
    def w(s,t):
        a=math.log(s.n/s.df.get(t,s.LEAST))
        return a*(.5 if t in COMMON else 1)
def units(rows,rar):
    """Copies put together: one unit per wording and stretch of days."""
    U=[];ix=collections.defaultdict(list)
    for r in sorted(rows,key=lambda r:(r['t'],r['o'],r['h'])):
        ws=wording(r['h']); keys=sorted(ws,key=lambda t:(-rar.w(t),t))[:5]; d=dt.date.fromisoformat(r['d']); hit=None
        for i in {i for t in keys for i in ix[t]}:
            u=U[i]
            if (d-u['last']).days<=3 and (ws==u['ws'] or alike(ws,u['ws'])): hit=u; break
        if hit is None:
            hit=dict(ws=ws,k=R.T(r['h']),d=r['d'],last=d,rows=[],i=len(U)); U.append(hit)
            hit['W']=sum(rar.w(t) for t in hit['k'])
            for t in keys: ix[t].append(hit['i'])
        hit['last']=max(hit['last'],d); hit['rows'].append(dict(r,c=hit['i']))
    return U
PLACES={*R.CC}|{'korea','korean','africa','african','european','europe','asia','asian','arab','german','italian','swiss','irish','turkish','egyptian','kurdish','nigerian','kenyan','indian','chinese','america','american','london','california','florida','texas','york','jersey','washington','trump','putin','netanyahu','britain','kyiv','cuban','venezuelan','syrian','lebanese','palestinian','canada'}
MORE=re.compile(r'\bcyber ?-?(security )?(issue|event|outage|disruption|problem)\b',I)
def cyber_rows(rows):
    A=[]
    for r in rows:
        h=r['h']; hole=bool(R.HOLE.search(h))
        if (R2.WORDS.search(h) or MORE.search(h) or hole) and not R.CHARD.search(h):
            A.append(dict(r,weak=bool((R.CNOISE.search(h) and not hole) or not(R2.WORDS.search(h) or MORE.search(h) or hole))))
    return A
STOP=set('''across action affected affecting agency agent alert among app apps attempt behind business businesse but ceo chain check chief city compromised control crime critical cybersecurity dark detail device down employee expert exploit face file financial find flaw following found fund giant global here incident internet investigate investigating investigation issue know launche law leak leaked linked malware man model money nearly need network open police potential powered probe public record response reveal rise risk safe server should show site software stopper store supply suspected target targeted targeting tech theft threat through tool update used user vulnerability vulnerabilitie warning web your account asked put pull immediate denie operator worldwide platform suspend likely driven flag several infrastructure infrastructural finance ministry minister base raid wave warned largest biggest shutdown patch pause identitie thousand million billion hundred claim confirm confirmed say said saying report reported official attack attacked cyberattack cyber hack hacked hacker hacking breach data security after over from with into amid new says system service customer information personal company companie group government state national online website digital week day year month time first last people countrie country major massive huge possible apparent hit struck disrupt disrupted disruption offline outage caused cause causing due victim stolen steal stole ransomware ransom gang group latest live video watch update top key what when where why how who will would could may might been being have has had were was are its their his her they that this these those than then more most many some any all every other another about against under between during before while without within since still back out off not only just even also now next here there help say urge urged expose exposed exposing exposure impact impacted impacting notify notified notification resolve restore restored recover recovery possible ongoing local federal international foreign former senior plan call calls called take taken taking make made get got give given use using see seen look set return start end stop keep part number least half two three four five six seven eight nine ten one'''.split())
def core(rows,rar,top=5,share=.2):
    H=list({frozenset(R.T(r['h'])) for r in rows})
    c=collections.Counter(t for h in H for t in h if t not in STOP)
    n=len(H); s=sorted(((k/n*rar.w(t),t) for t,k in c.items() if k>=max(2,share*n)),reverse=True)
    return [t for _,t in s[:top]]
def pairs(k,rar,p):
    m=sorted(t for t in k if t not in STOP and (t in PLACES or rar.w(t)>=p['mid']))
    return [c for c in itertools.combinations(m,2) if not(c[0] in PLACES and c[1] in PLACES) and rar.w(c[0])+rar.w(c[1])>=p['both']]
def events(U,rar,p,test):
    byday=collections.defaultdict(list)
    for u in U:
        u['a']=pairs(u['k'],rar,p); u['days']=collections.defaultdict(list)
        for r in u['rows']: u['days'][r['d']].append(r)
        for d in u['days']: byday[d].append(u)
    M={u['i']:u for u in U}; E=[]
    for day in sorted(byday):
        D=dt.date.fromisoformat(day); win=[(D-dt.timedelta(days=n)).isoformat() for n in range(p['win'])]
        now={}
        for d in win:
            for u in byday.get(d,()): now.setdefault(u['i'],(u,[]))[1].extend(u['days'][d])
        idx=collections.defaultdict(set); word=collections.defaultdict(set)
        for i,(u,rs) in now.items():
            for t in u['k']: word[t].add(i)
            for a in u['a']: idx[a].add(i)
        G=[]
        for a,ids in idx.items():
            rs=[r for i in ids for r in now[i][1]]
            if len({r['o'] for r in rs})<p['seed']: continue
            G.append([len(ids),a,set(ids)])
        G.sort(key=lambda g:(-g[0],g[1])); T=[]
        for _,a,ids in G:                       # pairs that name the same story become one topic
            t=next((t for t in T if len(ids&t['u'])*2>=len(ids) or a in t['pairs'] or (len(set(a)&set(t['c'][:3]))==2)),None)
            if t: t['u']|=ids; t['pairs'].add(a); 
            else: T.append(t:={'u':set(ids),'pairs':{a}})
            t['c']=core([r for i in t['u'] for r in now[i][1]],rar)
        for t in T:                             # a headline that has two of the story's main words belongs to it too
            top=set(t['c'][:4])
            for w in top:
                for i in word[w]:
                    if i not in t['u'] and len(top&now[i][0]['k'])>=2: t['u'].add(i)
            t['c']=core([r for i in t['u'] for r in now[i][1]],rar)
            c=t['c']; old=None
            for e in E:
                if (D-e['last']).days>p['alive']: continue
                ov=len(t['u']&e['u'])*3>=len(t['u'])
                sh=[w for w in c if w in e['c']]
                if ov or (len(sh)>=2 and any(w not in PLACES for w in sh)) or (sh and (sh[0]==c[0]==e['c'][0] ) and sh[0] not in PLACES): old=e;break
            rs=[r for i in t['u'] for r in now[i][1]]; n=own([r for r in rs if not r['weak']])
            if old and (D-old['start']).days>=p['fresh'] and n>=2*old['peak'] and n>=p['jump'] and test(rs,n): old['last']=min(old['last'],D-dt.timedelta(days=p['alive']+1)); old=None  # much larger than it ever was: news of its own
            if old:
                old['peak']=max(old['peak'],n)
                old['u']|=t['u']; old['last']=D; old['c']=core([r for i in old['u'] for r in M[i]['rows'] if r['d']<=day],rar); continue
            if not test(rs,n): continue
            E.append(dict(start=D,peak=n,day=day,last=D,u=set(t['u']),c=c,n=n))
    for e in E:
        e['m']=sorted((r for i in e['u'] for r in M[i]['rows'] if r['d']<=e['last'].isoformat() and (dt.date.fromisoformat(e['day'])-dt.date.fromisoformat(r['d'])).days<=p['win']),key=lambda r:(r['t'],r['o'])); e['first']=e['m'][0]['d']
    return E

CYBER=dict(mid=3.8,both=9.5,win=3,seed=3,alive=7,fresh=7,jump=8)
MILITARY=dict(mid=3.8,both=9.5,win=2,seed=4,alive=7,fresh=5,jump=20)
NOTYET=re.compile(r"\b(hoax\w*|threats?|threatens?|warns?)\b",I)
def military_rows(rows): return [dict(r,weak=False) for r in rows if R.kind(r['h'])=='military' and not NOTYET.search(r['h'])]
def large_cyber(rs,n):
    st={r['h'] for r in rs if not r['weak']}; body=sum(bool(R2.attacked(h)) for h in st)
    sc=sum(bool(R.SCALE.search(h) or R2.attacked(h)) for h in st)
    millions=any(float(x)*(1000 if u.lower() in('billion','bn') else 1)>=1 for x,u in R.BIGN.findall(' ; '.join(st)))
    return n>=8 or n>=4 and sc*3>=len(st) or n>=3 and sc*2>=len(st) and (millions or body*2>=len(st))
def dead(rs):
    c=collections.Counter(v for h in {r['h'] for r in rs} for v in {int(a or b) for a,b in R.DEAD.findall(h)} if v<1900)
    return max([v for v,k in c.items() if k>=2] or [0])
def large_military(rs,n): return n>=20 or n>=5 and dead(rs)>=50

NAME='GDELT rule'
AREAS=('cyber','military')
def find(rows,days=None,areas=AREAS):
    """rows: dicts with o (the outlet's domain), d (day), t (time), h (title as GDELT has it), u (link). Same answer as rule_v1.find."""
    rar=Rarity(); rows=[dict(r,h=bare(r['h'],r['o']),row=r) for r in rows]; out=[]
    for a,keep,p,test in (('cyber',cyber_rows,CYBER,large_cyber),('military',military_rows,MILITARY,large_military)):
        if a in areas: out+=[dict(area=a,day=e['day'],first=e['first'],n=e['n'],c=e['c'],m=e['m']) for e in events(units(keep(rows),rar),rar,p,test)]
    return out
