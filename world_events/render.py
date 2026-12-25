"""Data to the page. Markup is built here and in web/template.html; every value from the data is escaped here.

Each sentence comes from words.py or is a word-for-word quote with its source.
"""
import base64
import hashlib
import html
import os
import re
import shutil
import string

from . import threads, words, worldmap
from .facts import bills
from .big import listed
from .match import LABELS
from .sources import said
from .util import EASTERN, MONTHS, parse_time, safe_url, when as full_date

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
LIST_SHOWN = 8   # items of an "Everything on ..." list before "Show all"
LATER_SHOWN = 3
LEAD_DAYS = 2    # the newest large attack is the top line on the day it was made known and the day after
NATURAL_EARTH = "https://www.naturalearthdata.com/about/terms-of-use/"
CLOUDFLARE_LICENCE = "https://creativecommons.org/licenses/by-nc/4.0/"
CHECK_MARK = '<svg class="chk" viewBox="0 0 20 20" aria-hidden="true"><path d="M3 11l5 5 9-12"/></svg>'


class Markup(str):
    """Markup that is already safe."""


def e(value):
    return value if isinstance(value, Markup) else Markup(html.escape(str(value), quote=True))


def m(*parts):
    return Markup("".join(e(part) for part in parts))


def w(ident, **fields):
    """A sentence from words.py with its fields escaped."""
    return Markup(str(e(words.T[ident])).format(**{key: e(value) for key, value in fields.items()}))


def tag(name, body="", **attrs):
    out_attrs = ""
    for key, value in attrs.items():
        if value is None or value == "":
            continue
        out_attrs += ' %s="%s"' % ("class" if key == "cls" else key.replace("_", "-"), e(value))
    return Markup("<%s%s>%s</%s>" % (name, out_attrs, e(body), name))


def p(body, cls=None):
    return tag("p", body, cls=cls)


def strong(body):
    return tag("strong", body)


def out(text, url):
    """A link that leaves the page, or nothing when the address is not an ordinary web link."""
    safe = safe_url(url, allow_http=True)
    if not safe:
        return Markup("")
    return tag("a", m(text, Markup('<span class="ext" aria-hidden="true">&nbsp;↗</span>'
                                   '<span class="vh"> (opens in a new tab)</span>')),
               href=safe, target="_blank", rel="noopener noreferrer")


def go(text, ident):
    """A link that opens another part of the page."""
    return tag("a", text, href="#" + ident, data_open=ident)


def join(items):
    items = [e(item) for item in items]
    if len(items) < 2:
        return Markup("".join(items))
    return Markup(", ".join(items[:-1]) + " and " + items[-1])


def the(name, start=True):
    """"The Federal Register", but "CISA"."""
    return ("The " if start else "the ") + name if name in words.THE else name


def count(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else many or one + "s")


# ---- times

def _day(t):
    return "%s %d" % (MONTHS[t.month - 1], t.day)


def clock(t):
    local = t.astimezone(EASTERN)
    return "%d:%02d %s" % (local.hour % 12 or 12, local.minute, "AM" if local.hour < 12 else "PM")


def dd(text, date=False, zone=True):
    """"Dec 21 at 11:22 AM Eastern", or only the day. A source's date is never converted."""
    t = parse_time(text)
    if t is None:
        return "an unknown date"
    if date or len(text) == 10:
        return _day(t)
    local = t.astimezone(EASTERN)
    return "%s at %s%s" % (_day(local), clock(t), " Eastern" if zone else "")


def utc(text):
    t = parse_time(text)
    return "an unknown time" if t is None else "%s, %02d:%02d UTC" % (_day(t), t.hour, t.minute)


def _stamped(name, text, date, body):
    """A span the script fills with "2 days ago". An unreadable time gets no span."""
    if parse_time(text) is None:
        return e(body)
    return tag("span", body, **{"data_" + name: text[:10] if date else text})


def ago(text, date=False):
    return _stamped("ago", text, date, "")


def when(text, date=False):
    return _stamped("when", text, date, "on " + dd(text, date))


def stamp(text, date=False):
    return m(dd(text, date, zone=False), _stamped("after", text, date, ""))


def length(start, end):
    minutes = (parse_time(end) - parse_time(start)).total_seconds() / 60
    if minutes < 55:
        return "%d minutes" % (max(1, round(minutes / 10)) * 10)
    return "1 hour" if minutes < 90 else "%d hours" % round(minutes / 60)


def precise(event):
    """True when only the day is known."""
    return event.get("time_precision") == "date"


# ---- places

def place_name(place):
    """A plain name that is not read as something else: "Washington state, US"."""
    country, region, name = place.get("country"), place.get("region"), place.get("name", "")
    if (country, region) in words.REGIONS:
        return words.REGIONS[(country, region)]
    if not region:
        return name
    if country == "US":
        return "%s, US" % region
    if region.casefold() in words.COMPASS:
        return "%s region, %s" % (region, country_of(place))
    return name


def country_of(place):
    return place.get("name", "").split(", ")[-1]


def brief(name):
    """For a list of places in one line: "Lagos (Nigeria)"."""
    if name == words.REGIONS[("US", "Washington")]:
        return "Washington state"
    head, comma, rest = name.partition(", ")
    return "%s (%s)" % (head, rest) if comma else head


def places(event):
    return [place_name(place) for place in event.get("places", [])]


def _ident(prefix, event):
    """A page address for an event that stays the same between builds and holds no feed text."""
    return "%s-%s" % (prefix, hashlib.sha256(event["id"].encode("utf-8", "replace")).hexdigest()[:10])


def _moved(travel):
    level, before = travel.get("level"), travel.get("previous_level")
    if not level or not before or level == before:
        return 0
    return 1 if level > before else -1


def _newest(items, key="started"):
    return sorted(items, key=lambda item: item[key], reverse=True)


def _official(travel):
    return travel.get("level_words") or words.LEVELS.get(travel.get("level"), "")


def _product(flaw):
    for row in words.PRODUCTS:
        if flaw["what"].startswith(row[0]):
            return row
    return None


def _named(flaw):
    """CISA's own name for a product that is not in the table."""
    return ("%s %s" % (flaw.get("maker", ""), flaw.get("product", ""))).strip()


class Page:
    def __init__(self, data):
        self.data = data
        self.sources = {s["name"]: s for s in data["sources"]}
        events = _newest(data["events"])

        def kind(name):
            return [ev for ev in events if ev["kind"] == name]

        self.outages, self.updates = kind("outage"), kind("update")
        self.long = [ev for ev in data["long_running"] if ev.get("confidence") != "signal_only"]
        self.dips = data["signals"] + [ev for ev in data["long_running"] if ev.get("confidence") == "signal_only"]
        self.travel, self.orders = kind("advisory"), kind("presidential")
        # A bill that only puts a name on something is listed apart and counted nowhere.
        self.bills = [ev for ev in kind("congress") if not ev["bill"].get("naming")]
        self.named = [ev for ev in kind("congress") if ev["bill"].get("naming")]
        self.guesses, self.usru = data.get("guesses", {}), data.get("usru")
        self.flaws = [dict(flaw, event=ev, row=_product(flaw))
                      for ev in _newest(kind("exploited_flaw")) for flaw in ev["flaws"]]
        self.raised = [ev for ev in self.travel if _moved(ev) == 1]
        self.security = [ev for ev in self.orders if ev["document"].get("national_security")]
        # Large attacks and large military events, newest first; of one day, first the one more sources report.
        large = sorted((data.get("big") or {}).get("events", []),
                       key=lambda ev: (ev["started"][:10], ev["outlets"], ev["id"]), reverse=True)
        self.attacks = [ev for ev in large if ev["area"] == "cyber"]
        self.forces = [ev for ev in large if ev["area"] == "military"]
        self.ids, self.by_id, self.lists = {}, {}, set()
        for prefix, group in (("o", self.outages + self.long), ("u", self.updates), ("t", self.travel), ("b", large)):
            for ev in group:
                self.ids[ev["id"]] = _ident(prefix, ev)
        for ev in self.dips:
            self.ids[ev["id"]] = "dip-" + ev["places"][0]["country"]
        for ev in self.outages + self.long + self.updates + self.dips:
            self.by_id[ev["id"]] = ev
        groups = {}
        for ev in _newest(self.dips):
            groups.setdefault(ev["places"][0]["country"], []).append(ev)
        self.groups = sorted(groups.values(), key=lambda g: not any(ev["open"] for ev in g))

    # ---- sources

    def source(self, name):
        return self.sources.get(name) or {"name": name, "label": LABELS.get(name, name), "home": "", "enabled": False,
                                          "stale": False, "error": None, "last_success": None, "note": ""}

    def down(self, name):
        s = self.source(name)
        return bool(name in self.sources and s["enabled"] and (s["stale"] or (s["error"] and not s["last_success"])))

    def off(self, name):
        return name in self.sources and not self.sources[name]["enabled"]

    def silent(self, name):
        s = self.source(name)
        if s["last_success"]:
            return w("row.unsure", org=the(s["label"]), date=dd(s["last_success"]))
        return w("row.unsure.never", org=the(s["label"]))

    # ---- shared pieces

    def missed(self, *names):
        """The places whose last try failed, though not yet for long: when each was last read."""
        out_ = []
        for s in (self.source(n) for n in names):
            if s["enabled"] and s["error"]:
                once = s["last_success"] and not s["stale"]
                out_.append(m(" ", w("row.unsure.once", org=the(s["label"]), date=dd(s["last_success"])) if once
                              else self.silent(s["name"])))
        return m(*out_)

    def quiet(self, value, line, *names):
        """A row with nothing new. It has a check mark only when the last try to read each of these places worked."""
        missed = self.missed(*names)
        return value, "even" if missed else "calm", m(line, missed)

    def title(self, x):
        where = join(places(x)[:3]) if x.get("places") else None
        if x["kind"] == "update":
            org = x["said"]["said_by"]
            return w("update.title", org=org, place=where) if where else w("update.title.noplace", org=org)
        if x.get("confidence") == "signal_only":
            return w("dip.title", country=country_of(x["places"][0]))
        return w("outage.title", place=where) if where else w("outage.title.noplace")

    def same(self, x):
        return [self.by_id[i] for i in x.get("possibly_same", []) if i in self.by_id]

    def same_count(self):
        return sum(1 for x in self.outages if any(y in self.outages for y in self.same(x)))

    def same_words(self):
        n = self.same_count()
        return w("status.same", n=n) if n < len(self.outages) else w("status.same.all")

    def n_updates(self):
        return count(len(self.updates), "update")

    def later(self, x):
        return [q for q in x.get("later_posts") or [] if q.get("quote") and safe_url(q.get("link"))][:LATER_SHOWN]

    def over(self, x, short=False):
        if x.get("ended"):
            return w("outage.open.over", ago=ago(x["ended"], precise(x)), date=dd(x["ended"], precise(x)))
        if x.get("open"):
            return w("outage.open.still")
        posts = self.later(x)
        if posts and short:
            return w("status.later", org=posts[0]["said_by"], when=when(posts[0]["time"]))
        if x.get("unchecked_since"):
            return w("outage.open.unchecked", date=dd(x["unchecked_since"]))
        if x.get("no_report_allowed") and not posts:
            return w("outage.open.unknown")
        return Markup("")

    def report_links(self, x):
        seen, links = set(), []

        def add(words_id, org, url):
            if url and url not in seen:
                seen.add(url)
                link = out(w(words_id, org=org), url)
                if link:
                    links.append(link)

        for r in x.get("reports", []):
            label = r.get("org") or self.source(r["source"])["label"]
            add({"ioda": "link.chart", "cloudflare": "link.record"}.get(r["source"], "link.post"), label, r.get("link"))
        add("link.back", self.source("netblocks")["label"], x.get("restored"))
        cause = x.get("cause")
        if x["kind"] == "outage" and cause:
            add("link.evidence", cause["said_by"], cause.get("link"))
        return links

    def rows(self, rows):
        return tag("dl", m(*[tag("div", m(tag("dt", name), tag("dd", value))) for name, value in rows]))

    def details(self, body, label="Details"):
        return tag("details", m(tag("summary", label), tag("div", body)), cls="det")

    def back(self, ident):
        return p(go(w("all.go", topic=words.TOPICS[ident]), ident + "-all"), "nojs")

    def article(self, ident, heading, lead, rows, links=(), extra="", under=""):
        links = [link for link in links if link]
        return tag("article", m(
            tag("h3", heading), p(under, "soft") if under else "", p(lead, "lead"), self.rows(rows) if rows else "",
            p(m(*links), "links") if links else "", extra), cls="item", id=ident, tabindex="-1")

    def same_row(self, x):
        same = self.same(x)
        if not same:
            return []
        entries = [w("outage.same.item", title=go(self.title(y), self.ids[y["id"]]), orgs=join(y["reported_by"]))
                   for y in same]
        return [("Possibly the same event", w("outage.same", entry=join(entries)))]

    # ---- opened alerts

    def how_bad(self, chart):
        places, kind = chart["places"], chart["kind"]
        first, rest = places[0], places[1:3]
        levels = join([w("outage.bad.first", name=first["name"], low=first["low"])]
                      + [w("outage.bad.next", name=r["name"], low=r["low"]) for r in rest])
        items = [tag("li", m(tag("strong", r["name"]), tag("span", w("outage.bad.row", low=r["low"], then=r["then"]))))
                 for r in places]
        return m(w("outage.bad", n=len(places), kind=kind, levels=levels),
                 self.details(m(p(w("outage.bad.note")), tag("ul", m(*items), cls="lv")),
                              w("outage.bad.all", n=len(places), kind=kind)))

    def outage(self, x):
        cause, org, date = x.get("cause"), x["reported_by"][0], precise(x)
        when_id = "outage.when.reported" if x.get("start_kind") == "reported" else "outage.when.started"
        later = [p(m(w("outage.later", org=q["said_by"], date=dd(q["time"]), quote=q["quote"]), " ",
                     out(w("link.post", org=q["said_by"]), q["link"])), "later") for q in self.later(x)]
        where = join(places(x)) if x.get("places") else w("outage.where.none")
        if x.get("places") and x.get("narrower"):
            where = w("outage.where.narrower", place=where)
        if not cause:
            likely = w("outage.cause.none")
        elif cause["said_by"] == "Cloudflare Radar":
            likely = w("outage.cause.listed", org=cause["said_by"],
                       quote=cause["quote"].replace("_", " ").capitalize())
        else:
            likely = w("outage.cause", org=cause["said_by"], quote=cause["quote"])
            if "amid " in cause["quote"].casefold():
                likely = m(likely, p(w("outage.cause.amid"), "soft"))
        sure = (w("sure.one", org=words.ORGS.get(org, org)) if x.get("confidence") == "single_source"
                else w("sure.many", n=len(x["reported_by"]), orgs=join(x["reported_by"])))
        chart = x.get("chart") or {}
        began = chart.get("began")
        told = m()
        if began and when_id == "outage.when.reported":
            when_id = "outage.when.posted"
            told = m(w("outage.chart.shows" if began["shows"] else "outage.chart.says", quote=began["quote"]), " ")
        rows = [("Where", where),
                ("When", m(w(when_id, ago=ago(x["started"], date), date=dd(x["started"], date)), " ",
                                 told, self.over(x), *later))]
        if chart.get("places"):
            rows.append(("How bad", self.how_bad(chart)))
        rows += [("What caused it?", likely), ("How do we know?", sure)] + self.same_row(x)
        n = len(x.get("related_news", []))
        if n:
            see = go(w("outage.related.see" if n > 1 else "outage.related.see.one"), "outages-rel")
            rows.append(("Possibly related", w("outage.related", n=n, see=see) if n > 1
                         else w("outage.related.one", see=see)))
        rows.append(("Do I need to do anything?", w("outage.do")))
        said = x.get("said")
        tech = m(p(m(strong("%s’s own words:" % said["said_by"]), " “", said["quote"], "”")) if said else "",
                 p(m(strong("Exact time of the report:"), " ",
                     dd(x["started"], True) if date else utc(x["started"]))))
        return self.article(self.ids[x["id"]], self.title(x), w("outage.what", org=org), rows, self.report_links(x),
                            m(self.guess(x["id"]), self.details(tech), self.back("outages")))

    def update(self, x):
        said = x["said"]
        rows = [("Where", join(places(x)) if x.get("places") else w("update.where.none")),
                ("When", w("update.when", ago=ago(x["started"]), date=dd(x["started"]))),
                ("What the post says", w("update.words", org=said["said_by"], quote=said["quote"])),
                ("How do we know?", w("update.sure", org=words.ORGS.get(said["said_by"], said["said_by"])))]
        rows += self.same_row(x) + [("Do I need to do anything?", w("outage.do"))]
        tech = p(m(strong("Exact time of the post:"), " ", utc(x["started"])))
        return self.article(self.ids[x["id"]], self.title(x), w("update.what"), rows, self.report_links(x),
                            m(self.guess(x["id"]), self.details(tech), self.back("outages")))

    # ---- large attacks and large military events

    def found(self, x, which="found"):
        """How it got on the page: by our search, by hand or by the rule."""
        ours = ".ours" if which == "lead" and x.get("english") else ""
        return Markup(" ".join(w("big.%s.%s" % (which, how) + (ours if how != "rule" else ""), language=self.language(x))
                               for how in x["found_by"]))

    def language(self, row):
        return listed.LANGUAGES.get(row.get("language"), "")

    def original(self, row, text):
        """The publisher's or speaker's own words, marked with their language, so that they are read aloud correctly."""
        code = row.get("language")
        if code not in listed.LANGUAGES:
            return e(text)
        return tag("span", text, lang=code, dir="rtl" if code in listed.RIGHT_TO_LEFT else None)

    def big_title(self, x):
        """What an entry is called: the publisher's headline in quotation marks, or our English for it without any."""
        return e(x["english"]) if x.get("english") else w("big.title", headline=self.original(x, x["title"]))

    def big_original(self, x):
        """What belongs right under big_title when the headline is not in English; else nothing."""
        if x.get("english"):
            return w("big.ours", language=self.language(x), headline=self.original(x, x["title"]))
        return w("big.foreign", language=self.language(x)) if self.language(x) else ""

    def big_said(self, x):
        """The headline inside a name that is only read aloud: such a name can hold one language."""
        if x.get("english"):
            return w("big.ours.said", english=x["english"])
        return w("big.foreign.said", language=self.language(x)) if self.language(x) else x["title"]

    def big_line(self, x):
        fields = dict(org=x["publisher"], headline=self.original(x, x["title"]), found=self.found(x),
                      stop="" if x["title"][-1:] in ".!?" else ".")
        if x.get("english"):
            return w("big.ours.row", english=x["english"], language=self.language(x), **fields)
        return m(w("big.row", **fields), " " if self.language(x) else "", self.big_original(x))

    def big_links(self, x):
        """Two reports of one publisher get a number, so that no two links have the same name."""
        seen, links = {}, []
        for r in x["reports"]:
            n = seen[r["publisher"]] = seen.get(r["publisher"], 0) + 1
            links.append(out(w("link.read" if n == 1 else "link.read.again", org=r["publisher"], n=n), r["link"]))
        return links

    def big_all(self, entries, topic):
        """One entry stands open. Several are a closed list, newest first, so that all of them are seen at once."""
        if len(entries) < 2:
            return [self.big_article(x, topic) for x in entries]
        return [p(w("big.list." + topic, n=len(entries)), "lead"), *[self.big_article(x, topic, True) for x in entries]]

    def big_article(self, x, topic, fold=False):
        """The headline and its links at once; quotes when somebody added them, confirmed apart from claimed."""
        rows = [("Where", x.get("place_text") or join(places(x)) or w("big.where.none")),
                ("When", w("big.when", ago=ago(x["started"], True), date=dd(x["started"], True)))]
        for side in ("victim", "attacker", "other"):
            quotes = [tag("span", m("“", self.original(q, q["text"]), "” ", self.quote_english(q), tag("span", w("big.who", who=q["who"]), cls="soft"), " ",
                                    out(w("link.read", org=self.outlet(x, q["link"])), q["link"])), cls="ot")
                      for q in x["quotes"] if q["side"] == side]
            if quotes:
                rows.append((w("big.says." + side), m(*quotes)))
        doer, told = self.doer(x, topic)
        rows += doer
        rows += self.gaps(x, told)
        orgs = x["reported_by"]
        sure = w("big.sure.one", orgs=orgs[0]) if len(orgs) == 1 else w("big.sure", n=len(orgs), orgs=join(orgs))
        if x["standing"] and not x["standing"]["confirmed"]:
            sure = m(sure, " ", w("big.unconfirmed"))
        rows.append(("How do we know?", sure))
        ident, heading, extra = self.ids[x["id"]], self.big_title(x), m(self.guess(x["id"]), self.back(topic))
        if not fold:
            return self.article(ident, heading, self.found(x, "lead"), rows, self.big_links(x), extra, self.big_original(x))
        under = self.big_original(x)
        head = m(tag("h3", heading, cls="t"), tag("span", under, cls="st own") if under else "", tag("span", w("big.fold", place=rows[0][1], date=dd(x["started"], True)), cls="st"))
        body = m(p(self.found(x, "lead"), "lead"), self.rows(rows), p(m(*self.big_links(x)), "links"), extra)
        return tag("details", m(tag("summary", head), tag("div", body)), cls="item dip big", id=ident)

    def quote_english(self, q):
        """Our English for a quote on its own line, or in which language it is; nothing for an English one."""
        if not self.language(q):
            return ""
        return m(tag("span", w("big.ours.quote", english=q["english"]) if q.get("english")
                     else w("big.foreign.quote", language=self.language(q)), cls="en"), " ")

    def outlet(self, x, link):
        return next((r["publisher"] for r in x["reports"] if r["link"] == link), "the source")

    def doer(self, x, topic):
        """Who did it, and which gaps that line has told already. An attack has somebody behind it, not a cause; a
        truce or a strike gets neither line. Nothing is implied. Only a quote of the attackers gives them a name."""
        nobody, claimed = (listed.NOT_KNOWN[k] in x["unknown"] for k in ("who", "claim"))
        if not nobody:
            return [("Who did it?", w("big.doer.see"))] if topic == "cyber" else [], ()
        if not claimed:
            return [("Who did it?", w("big.doer.unknown"))], ("who",)
        named = [q["who"] for q in x.get("quotes") or [] if q["side"] == "attacker"]
        return [("Who did it?", w("big.doer.named", who=named[0]) if named else w("big.doer.claimed"))], ("who", "claim")

    def gaps(self, x, told):
        line = join([w("big.not." + k) for k, said_so in listed.NOT_KNOWN.items()
                     if k not in told and said_so in x["unknown"]])
        return [("What else is not known" if told else "What is not known", m(line[0].upper(), line[1:], "."))] if line else []

    def big_listed(self, x):
        under = self.big_original(x)
        return (self.big_title(x), m(under, Markup("<br>") if under else "", w("big.all", date=stamp(x["started"], True), orgs=join(x["reported_by"]), found=self.found(x))),
                self.links_line(self.big_links(x)))

    def lead(self):
        """The newest large attack while it is new enough to be the top line, or None."""
        if not self.attacks:
            return None
        today = parse_time(self.data["built_at"]).astimezone(EASTERN).date()
        day = parse_time(self.attacks[0]["started"]).date()
        return self.attacks[0] if (today - day).days < LEAD_DAYS else None

    # ---- our own guess

    def guess_box(self, body, step):
        return tag("div", m(tag("h4", w("guess.title")), body), cls="guess", data_step=step)

    def said_box(self, lines):
        """A statement, or a document's own words, in place of a guess."""
        return self.guess_box(m(*[m(p(line, "ans"), p(link, "links") if link else "") for line, link in lines]),
                              "statement")

    def statement_line(self, st, cve=None):
        fields = {"who": st["who"], "date": full_date(st["date"], "date"), "quote": st["quote"]}
        ident = "guess.said.used" if st.get("used") else "guess.said.hole"
        line = w(ident, cve=cve, **fields) if cve else w("guess.said", **fields)
        return line, out(w("link.statement"), st["link"])

    def guessed(self, g, basis, to, against, change, extra=""):
        answer = w("guess.cannot") if g["step"] == "Cannot tell" else w("guess.answer", step=g["step"].lower())
        rows = [(w("guess.have"), basis), (w("guess.to"), to or w("guess.nothing")),
                (w("guess.against"), against or w("guess.nothing")), (w("guess.change"), change)]
        return self.guess_box(m(p(m(strong(answer), " ", w("guess.label")), "ans"), extra,
                                self.details(self.rows(rows), w("guess.why"))), g["step"])

    def maybe_note(self, found):
        links = [out(f["headline"], f["link"]) for f in found]
        return tag("div", m(p(w("guess.maybe", country=join(list(dict.fromkeys(f["country"] for f in found))))),
                            p(m(*links), "links")), cls="maybe")

    def guess(self, key):
        g = self.guesses.get(key)
        if not g:
            return ""
        if g.get("statement"):
            return self.said_box([self.statement_line(g["statement"])])
        if g["step"] == "Official statement":
            return self.said_box([(w("guess.named", words=g.get("title") or g["words"]),
                                   out(w("link.document"), g.get("link")))])
        kind, rule, tag_ = g["kind"], g["rule"], g["tag"]
        note = self.maybe_note(g["maybe"]) if g.get("maybe") else ""
        see = w("guess.maybe.see") if note else ""
        if kind == "dip":
            return self.guessed(g, w("guess.basis.dip"), see, "", w("guess.change.why"), note)
        if kind == "paper":
            return self.guessed(g, w("guess.basis.title"), "",
                                m(w("guess.title.no"), " ", out(w("link.document"), g.get("link"))),
                                w("guess.change.title"))
        if kind == "travel":
            against = w("guess.travel.ordinary" if tag_ == "ordinary reason" else "guess.travel.no")
            return self.guessed(g, w("guess.basis.warning"), "",
                                m(against, " ", out(w("link.document"), g.get("link"))), w("guess.change.title"))
        # An outage, or a post about one.
        orgs, cause = g.get("orgs") or [], g.get("cause")
        org = cause["said_by"] if cause else orgs[0] if orgs else "A named source"
        quoted = g["words"]
        post = out(w("link.read" if g.get("article") else "link.post", org=org), (cause or {}).get("link") or g.get("link"))
        line = lambda ident, text=quoted: m(w(ident, org=org, words=text), " ", post)
        if len(orgs) > 1:
            basis = w("guess.basis.many", n=len(orgs), orgs=join(orgs))
        else:
            basis = w("guess.basis.one", org=org)
        to, against, change, extra = see, "", w("guess.change.statement"), ""
        if tag_ == "open fighting":
            against = line("guess.war")
        elif tag_.startswith("a named source says it was not"):
            against, change = line("guess.noattack"), w("guess.change.cause")
        elif rule == 2:
            if len(orgs) < 2:
                basis = w("guess.basis.cause", org=org)
            said_it = cause and quoted.casefold() in cause["quote"].casefold()
            against = line("guess.ordinary", cause["quote"].strip(" .") if said_it else quoted)
            change = w("guess.change.cause")
        elif rule == 4:
            against = line("guess.other")
        elif rule == 6 and not quoted:  # an attack outside the alliances
            against = w("guess.place")
        elif rule == 12:
            basis, change = w("guess.basis.attack", org=org), w("guess.change.who")
        elif rule in (5, 6, 11):
            suspected = g["step"] == "Possible"
            to = line({5: "guess.suspects" if suspected else "guess.state", 6: "guess.ukraine", 11: "guess.us"}[rule])
            against = see if note else w("guess.nobody")
            change = m(w("guess.change.statement"), " ", w("guess.change.lower"))
            if suspected:
                extra = p(w("guess.possible"), "soft")
        else:
            basis = w("guess.basis.quiet")
            against = "" if g["bloc"] else w("guess.place")
        return self.guessed(g, basis, to, against, change, m(note, extra))

    def hole_guess(self, flaws):
        """One box for the holes told together: statements first, then the highest guess among the others."""
        found = [(f["cve"], self.guesses.get("cve:" + f["cve"])) for f in flaws]
        found = [(cve, g) for cve, g in found if g]
        said_of = [self.statement_line(g["statement"], cve) for cve, g in found if g.get("statement")]
        boxes = [self.said_box(said_of)] if said_of else []
        rest = [(cve, g) for cve, g in found if not g.get("statement")]
        if rest:
            order = ("Very unlikely", "Unlikely", "Cannot tell", "Possible", "Likely")
            cve, g = max(rest, key=lambda r: order.index(r[1]["step"]))
            common = m(w("guess.hole.common"), " ", out(w("link.cisalist"), words.KEV))
            to, against = "", common
            mentioned = [(c, x["mention"]) for c, x in rest if x.get("mention")]
            if g["rule"] == 8 and g["step"] == "Very unlikely":
                basis, against = w("guess.basis.ransom"), m(w("guess.hole.ransom"), " ", common)
            else:
                basis = w("guess.basis.hole" if len(rest) == 1 else "guess.basis.holes")
            if g["rule"] == 5 and not g.get("company"):
                basis, to = w("guess.basis.one", org=words.ORGS["CISA"]), w("guess.hole.state", cve=cve, words=g["words"])
                against = w("guess.hole.nogov")
            tied = [(c, firm) for c, x in rest for firm in x.get("company", [])]
            if tied:
                orgs = list(dict.fromkeys(firm["who"] for _, firm in tied))
                basis = (w("guess.basis.many", n=len(orgs), orgs=join(orgs)) if len(orgs) > 1
                         else w("guess.basis.one", org=orgs[0]))
                to = m(*[m(w("guess.company", org=firm["who"], cve=c, words=firm["quote"].strip(" .")), " ",
                           out(w("link.read", org=firm["who"]), firm["link"]), " ") for c, firm in tied], to)
                nobody = "" if g.get("mention") else m(w("guess.hole.nogov"), " ")
                against = m(nobody, w("guess.hole.ransom") if g.get("ransomware") else "")
            named = [(c, firm) for c, x in rest for firm in x.get("named", [])]
            extra = ""
            if named:
                extra = p(m(w("guess.hole.named"), " ",
                            *[out("%s, %s: %s" % (firm["who"], c, firm["headline"]), firm["link"])
                              for c, firm in named]), "soft")
            if mentioned:
                extra = m(*[p(m(w("guess.hole.mention") if len(rest) == 1 else w("guess.holes.mention", cve=c), " ",
                                out(w("link.statement"), x["link"])), "soft") for c, x in mentioned], extra)
            boxes.append(self.guessed(g, basis, to, against,
                                      w("guess.change.hole" if len(rest) == 1 else "guess.change.holes"), extra))
        return m(*boxes)

    def bill_guess(self):
        """One box for the bills: those that name Russia show their words, the others share a guess."""
        found = [(x, self.guesses.get(x["id"])) for x in self.bills]
        said_of, rest = [], []
        for x, g in found:
            if not g:
                continue
            link = out(w("link.document"), g.get("link"))
            if g.get("statement"):
                said_of.append(self.statement_line(g["statement"]))
            elif g["step"] == "Official statement":
                said_of.append((w("guess.named", words=g.get("title") or g["words"]), link))
            else:
                rest.append(g)
        if not said_of and not rest:
            return ""
        boxes = [self.said_box(said_of)] if said_of else []
        if rest:
            boxes.append(self.guessed(rest[0], w("guess.basis.title"), "", w("guess.title.no"),
                                      w("guess.change.title")))
        n = len(self.bills)
        heading = "Security bills" if n > 1 else "A security bill"
        lines = [self.policy_line(x, True) for x in _newest(self.bills)]
        items = tag("ul", m(*[tag("li", m(strong(name), tag("span", line), links)) for name, line, links in lines]),
                    cls="lst")
        follows = ""
        if any(x["bill"]["status"] == "sent" for x in self.bills):
            follows = self.rows([("What happens next?", m(w("bill.next"), " ",
                                                           out(w("bill.next.link"), words.CONSTITUTION)))])
        return tag("article", m(tag("h3", heading), p(self.bills_sentence(), "lead"), follows,
                                self.details(items, "Which bills"), *boxes), cls="item", id="bills", tabindex="-1")

    # ---- US and Russia

    def spoken(self):
        """How many of today's alerts have a statement. An advisory that only names a hole is none."""
        return sum(1 for g in self.guesses.values() if g.get("statement"))

    def unread(self):
        return [u for u in self.usru.get("unread", []) if u["side"] == "government"]

    def unread_words(self, missing):
        one = missing[0]
        if not one.get("since"):
            return w("usru.lead.never", org=join(the(u["label"], False) for u in missing))
        return w("usru.lead.unread", org=join(the(u["label"], False) for u in missing),
                 date=dd(min(u["since"] for u in missing if u.get("since"))))

    def pointed(self):
        """Statements that may be about today's outages and dips, each once."""
        found = {}
        for g in self.guesses.values():
            for f in g.get("maybe", []):
                found.setdefault(f["link"], f)
        return list(found.values())

    def usru_row(self):
        n, missing = self.spoken(), self.unread()
        if n:
            return w("usru.row.some", n=n), "", w("usru.row.line")
        if missing:
            value = w("usru.row.unsure") if len(missing) == 1 else w("usru.row.unsure.many", n=len(missing))
            return value, "even", self.unread_words(missing)
        if self.pointed():
            return w("usru.row.maybe"), "even", w("usru.row.maybe.line")
        return w("usru.row.none"), "even", w("usru.lead.none")

    def statement_item(self, r):
        note = ""
        group = r.get("group")
        if group in said.MITRE and not r["quote"]:
            code, words_ = said.MITRE[group]
            note = tag("span", m(w("usru.mitre", group=group.title(), words=words_), " ",
                                 out(w("link.read", org="MITRE"), "https://attack.mitre.org/groups/" + code)))
        quote = tag("q", r["quote"]) if r["quote"] else ""
        earlier = self.earlier(r)
        if earlier:
            earlier = tag("span", earlier)
        also = self.links_line([out(w("usru.also"), link) for link in r["also"]]) if r.get("also") else ""
        return tag("li", m(tag("span", m(stamp(r["time"], r.get("date_only", False)), " · ", r["who"])),
                           out(r["headline"], r["link"]), quote, note, earlier, also))

    def earlier(self, statement):
        """Only under a statement that names a group in its own words."""
        data = self.usru.get("threads")
        found = data and threads.named(data, "%s\n%s" % (statement["headline"], statement.get("quote", "")))
        return w("thr.earlier", link=go(join(found), "threads")) if found else ""

    def thread_case(self, case):
        month = case["date"]
        if len(month) == 7 and month[4] == "-":
            month = "%s %s" % (MONTHS[int(month[5:]) - 1], month[:4])
        unit = case["unit"].replace("GRU 26165, 74455", "GRU units 26165 and 74455")
        unit = unit.replace("GRU 7", "GRU unit 7").replace("GRU 2", "GRU unit 2")
        if case.get("claim"):
            side = w("case.claim", who=case["claim"])
        elif case["side"] == "us":
            side = w("case.us", unit=unit)
        elif case["side"] == "none":
            side = w("case.nostate")
        else:
            side = w("case.russia") if unit == "Russia" else w("case.russia.unit", unit=unit)
        status = w("case." + case["status"], who=case.get("by", ""))
        said_so = [e(month), side] + ([status] if status != side else [])
        return tag("li", m(tag("span", Markup(" · ".join(said_so))), tag("span", case["text"], cls="ink"),
                           self.backing(case)))

    def backing(self, row):
        """Each sentence of a case is covered by one of these links."""
        return self.links_line([out(x["who"], x["link"]) for x in [row] + row.get("also", [])])

    def thread_fold(self, name, number, body):
        head = m(tag("span", name, cls="t"), tag("span", number, cls="st"))
        return tag("details", m(tag("summary", head), tag("div", body)), cls="thr")

    def thread_cases(self, cases):
        n = w("thr.cases", n=len(cases)) if len(cases) != 1 else w("thr.cases.one")
        return n, tag("ul", m(*[self.thread_case(c) for c in threads.newest_first(cases)]), cls="lst")

    def threads_article(self):
        data = self.usru["threads"]
        folds = []
        for thread in data["threads"]:
            n, listed = self.thread_cases([c for c in data["cases"] if c["thread"] == thread["id"]])
            folds.append(self.thread_fold(thread["name"], n, m(p(thread["what"] + ".", "soft"), listed)))
        ways = [tag("li", m(tag("strong", way["name"]), *[
            m(tag("span", row["text"], cls="ink"), self.backing(row))
            for row in way["rows"]])) for way in data["ways"]]
        folds.append(self.thread_fold(w("thr.how"), w("thr.how.n", n=len(ways)),
                                      m(p(w("thr.how.lead"), "soft"), tag("ul", m(*ways), cls="lst"))))
        n, listed = self.thread_cases([c for c in data["cases"] if c["side"] == "us"])
        folds.append(self.thread_fold(w("thr.us"), n, listed))
        return tag("article", m(tag("h3", w("thr.title")), p(w("thr.lead")), p(w("thr.rule"), "soft"),
                                p(w("thr.thin"), "soft"), *folds), cls="item", id="threads", tabindex="-1")

    def statement_list(self, rows):
        if not rows:
            return p(w("usru.none"), "soft")
        items, more = [], ""
        for i, r in enumerate(rows):
            item = self.statement_item(r)
            items.append(item if i < LIST_SHOWN else Markup(item.replace("<li>", '<li class="x" tabindex="-1">', 1)))
        if len(rows) > LIST_SHOWN:
            label = w("all.more", n=len(rows))
            more = tag("button", label, type="button", cls="more", aria_expanded="false", data_more=label)
        return m(tag("ul", m(*items), cls="lst"), more)

    def score(self):
        made_rows, cases = self.usru.get("made", []), self.usru.get("cases", [])
        if made_rows:
            lines = [(x["name"], m(w("score.said"), ": ", x["first"][1], " (", dd(x["first"][0], True), "). ",
                                   w("score.later"), ": ", x["outcome"]["who"], ", “", x["outcome"]["quote"], "”. ",
                                   w("score.result"), ": ", strong(x["result"]), ".",
                                   " " + w("score.earlier") if x.get("older") else "",
                                   " " + w("score.changed", step=x["latest"][1]) if x.get("latest") else ""),
                      self.links_line([out(w("score.source"), x["outcome"]["link"])])) for x in made_rows]
            made = self.topic_list(lines)
        else:
            made = p(w("score.made.none"))
        kept = self.usru.get("tally") or {}  # not there in data from before this was counted
        counted = [p(w("score.count." + rules, n=kept[rules])) for rules in ("new", "old") if kept.get(rules)]
        if kept.get("old") and not kept.get("new"):
            counted.insert(0, p(w("score.count.none")))
        body = [tag("h3", w("score.title")), p(w("score.lead"), "lead"), tag("h4", w("score.made")), *counted, made]
        if cases:
            russia = [c for c in cases if c["russia"]]
            others = [c for c in cases if not c["russia"]]
            up = lambda rows: sum(1 for c in rows if c["said"] in ("Possible", "Likely"))
            lines = [(m(c["name"], " (", c["year"], ")"),
                      m(w("score.said"), ": ", c["said"], ". ", w("score.later"), ": ", c["later"], ". ",
                        w("score.result"), ": ", strong(c["result"]), ". ", w("score.rules")),
                      self.links_line([out(w("score.report"), c["first"]), out(w("score.source"), c["link"])]))
                     for c in sorted(cases, key=lambda c: -int(c["year"]))]
            body += [tag("h4", w("score.tried", n=len(cases))),
                     p(w("score.summary", russia=len(russia), hit=up(russia), false=up(others), others=len(others))),
                     p(m(w("score.first"), " ", w("score.now", link=tag("a", "How to read this page", href="how.html#guess"))), "soft"),
                     self.topic_list(lines)]
        return tag("article", m(*body), cls="item", id="score", tabindex="-1")

    def usru_panel(self):
        n, missing = self.spoken(), self.unread()
        pointed = self.pointed()
        lead = (w("usru.lead.some", n=n) if n else self.unread_words(missing) if missing
                else w("usru.lead.maybe") if pointed else w("usru.lead.none"))
        look = ""
        if pointed:
            look = tag("ul", m(*[tag("li", m(tag("span", w("usru.maybe.item", country=f["country"], who=f["who"],
                                                          date=dd(f["date"], True))),
                                            out(f["headline"], f["link"]),
                                            tag("span", self.earlier(f)) if self.earlier(f) else ""))
                               for f in pointed]), cls="lst")
        holes = len(self.flaws)
        things = [count(k, one) for k, one in ((len(self.outages), "internet outage"), (holes, "security hole"),
                                               (len(self.dips), "internet drop")) if k]
        records = self.usru.get("statements", [])
        company_lost = [p(w("all.down", org=the(u["label"]), date=dd(u["since"])) if u.get("since")
                          else w("row.unsure.never", org=the(u["label"])), "soft") for u in self.usru.get("unread", [])]
        said_so = tag("article", m(
            tag("h3", w("usru.said.title")), p(w("usru.words")), p(w("usru.said.span"), "soft"),
            tag("h4", w("usru.gov")), self.statement_list([r for r in records if r["side"] == "government"]),
            tag("h4", w("usru.companies")), p(w("usru.companies.lead"), "soft"),
            self.statement_list([r for r in records if r["side"] == "company"]), *company_lost), cls="item")

        def sourced(sentence, label, url, head=""):
            return tag("li", m(tag("strong", head) if head else "", tag("span", sentence, cls="ink"),
                               tag("span", out(label, url))))

        zone = tag("article", m(tag("h3", w("usru.zone.title")), tag("ul", m(*[sourced(*row) for row in words.ZONE]),
                                                                     cls="lst")), cls="item")
        timeline = tag("article", m(tag("h3", w("usru.time.title")), tag("ul", m(*[
            sourced(text, label, url, date) for date, text, label, url in words.TIMELINE]), cls="lst")), cls="item")
        limits = tag("article", m(tag("h3", w("usru.limits.title")), p(w("usru.limits.1")), p(w("usru.limits.2"))),
                     cls="item")
        cases = self.usru.get("threads")
        return self.panel("usru", "US and Russia", m(
            p(strong(lead), "lead"),
            p(go(w("thr.link", n=len(cases["cases"])), "threads"), "links") if cases else "", look,
            p(w("usru.checked", things=join(things)), "soft") if things else "",
            p(w("usru.side")), self.details(p(w("usru.how")), w("usru.how.title")), said_so, self.threads_article() if cases else "", self.score(), zone, timeline, limits))

    # ---- "Everything on ..."

    def topic_list(self, items, empty="all.empty"):
        """items: (name, line, links)."""
        n = len(items)
        if not n:
            return p(w(empty))
        rows = [tag("li", m(strong(name), tag("span", line), links),
                    cls="x" if i >= LIST_SHOWN else None, tabindex="-1" if i >= LIST_SHOWN else None)
                for i, (name, line, links) in enumerate(items)]
        more = ""
        if n > LIST_SHOWN:
            label = w("all.more", n=n)
            more = tag("button", label, type="button", cls="more", aria_expanded="false", data_more=label)
        return m(p(w("all.count", n=n) if n > 1 else w("all.count.one"), "soft"), tag("ul", m(*rows), cls="lst"), more)

    def every(self, ident, topic, body, names, full):
        """The full list for a topic, what is missing from it, and the sources' own pages."""
        notes = []
        for name in names:
            s = self.source(name)
            if self.down(name):
                notes.append(p(w("all.down", org=the(s["label"]), date=dd(s["last_success"])) if s["last_success"]
                               else self.silent(name), "soft"))
            elif self.off(name):
                notes.append(p(w("all.off", org=s["label"]), "soft"))
        links = [out(text, self.source(name)["home"]) for name, text in full]
        return tag("section", m(tag("h3", w("all.title", topic=topic)), body, *notes, p(m(*links), "links full")),
                   cls="all", id=ident, tabindex="-1")

    def panel(self, ident, heading, body):
        topic = w("all.go", topic=words.TOPICS[ident]) if ident in words.TOPICS else None
        short = p(w("print.short"), "soft onpaper") if 'class="guess"' in str(body) and w("guess.why") in str(body) else ""
        return tag("section", m(tag("h2", heading, id=ident + "-h"), short, body), cls="panel", id=ident, tabindex="-1",
                   aria_labelledby=ident + "-h", data_topic=topic)

    def links_line(self, links):
        return tag("span", m(*links), cls="go2")

    def outage_line(self, x):
        if x["kind"] == "update":
            line = [w("all.update", date=stamp(x["started"]), org=join(x["reported_by"]))]
        else:
            line = [w("all.reported", date=stamp(x["started"], precise(x)), orgs=join(x["reported_by"]))]
        if x in self.long:
            line.append(w("all.long"))
        line += [w("all.same", entry=self.title(y)) for y in self.same(x)[:1]]
        newer = [out(w("link.newer", org=q["said_by"], date=dd(q["time"], zone=False)), q["link"])
                 for q in self.later(x)]
        return self.title(x), Markup(" ".join(line)), self.links_line(self.report_links(x) + newer)

    def related(self):
        found, seen = [], set()
        for x in self.outages + self.long:
            for story in x.get("related_news", []):
                if story["link"] not in seen:
                    seen.add(story["link"])
                    found.append((story, x))
        if not found:
            return ""
        items = [tag("li", m(out(story["headline"], story["link"]) or e(story["headline"]),
                             tag("span", w("rel.item", date=stamp(story["seen"]), outlet=story["outlet"],
                                           entry=self.title(x)))))
                 for story, x in sorted(found, key=lambda f: f[0]["seen"], reverse=True)]
        return tag("section", m(tag("h3", w("rel.title")), p(w("rel.lead")), tag("ul", m(*items), cls="lst")),
                   cls="rel", id="outages-rel", tabindex="-1")

    def outage_panel(self):
        everything = _newest(self.outages + self.long + self.updates)
        lead = ""
        if not everything:
            lead = (p(self.silent("netblocks"), "lead") if self.down("netblocks")
                    else p(m(strong("None reported."), " ", self.no_outage(), self.missed("netblocks", "cloudflare")), "lead"))
        aside = ""
        if self.dips:
            aside = p(go(w("dip.see", n=count(len(self.dips), "internet drop")), "dips"), "aside")
        return self.panel("outages", "Internet outages", m(
            lead, *[self.outage(x) for x in self.outages + self.long], *[self.update(x) for x in self.updates],
            self.every("outages-all", words.TOPICS["outages"],
                       self.topic_list([self.outage_line(x) for x in everything]), ["netblocks", "cloudflare"],
                       [("netblocks", "NetBlocks’ own site")]),
            self.related(), aside))

    # ---- dips

    def regions(self, x):
        found = []
        for place in x["places"]:
            region = place.get("region")
            # "Eastern district, Hong Kong" loses its country here: the sentence adds it.
            name = words.REGIONS.get((place.get("country"), region), region or "").partition(", ")[0]
            if region and name not in found:
                found.append(name)
        return found

    def charts(self, x):
        reports, org = [r for r in x["reports"] if safe_url(r.get("link"))], self.source("ioda")["label"]
        if len(reports) == 1:
            return out(w("link.chart", org=org), reports[0]["link"])
        seen, links = {}, []
        for r in reports:
            place = (r.get("places") or x["places"])[0]
            name = (self.regions({"places": [place]}) or [country_of(place)])[0]
            seen[name] = seen.get(name, 0) + 1
            links.append(out("%s (drop %d)" % (name, seen[name]) if seen[name] > 1 else name, r["link"]))
        if not links:
            return Markup("")
        return m(tag("span", w("link.charts", org=org), cls="lead2"), " ", *links)

    def dip(self, group):
        x = next((ev for ev in group if ev["open"]), group[0])
        country, date = country_of(x["places"][0]), precise(x)
        regions = join(self.regions(x)) if self.regions(x) else None
        it = "It" if len(group) == 1 else "The newest one" if x is group[0] else "The one still going"
        started = {"ago": ago(x["started"], date), "date": dd(x["started"], date)}
        if x["open"]:
            since = w("dip.when.open", It=it, **started)
        elif x.get("ended"):
            since = w("dip.when.over", It=it, length=length(x["started"], x["ended"]), **started)
        else:
            since = w("outage.when.started", **started)
        if len(group) > 1:
            first = parse_time(group[-1]["started"])
            since = m(since, " ", w("dip.more", n=len(group), date=_day(first.astimezone(EASTERN))))
        ratios = [r["values"]["ratio"] for r in x["reports"] if "ratio" in r.get("values", {})]
        size = w("dip.people")
        if ratios:
            size = m(w("dip.size", k=max(1, min(10, round((1 - min(ratios)) * 10)))), " ", size)
        rows = [("Where", m(regions, ", ", country) if regions else country), ("When", since),
                ("What caused it?", w("dip.cause.none"))] + self.same_row(x) + [
                ] + self.usual(x) + [("How big", size), ("How do we know?", w("sure.machine"))]
        spans = [tag("li", w("dip.span", title=ev["title"], start=utc(ev["started"]),
                             end=utc(ev["ended"]) if ev.get("ended") else "still going")) for ev in group]
        state = w("dip.going" if x["open"] else "dip.over")
        if len(group) > 1:
            state = m(state, " · ", w("dip.count", n=len(group)))
        lead = w("dip.what", regions=m(regions, ", ", country) if regions else country)
        body = m(p(lead, "lead"), self.rows(rows), p(self.charts(x), "links"), self.guess(x["id"]),
                 self.details(m(p(w("dip.measured")), tag("ul", m(*spans)))), self.back("dips"))
        head = m(tag("h3", w("dip.title", country=country), cls="t"), tag("span", state, cls="st"))
        return tag("details", m(tag("summary", head), tag("div", body)), cls="item dip",
                   id="dip-" + x["places"][0]["country"])

    def usual(self, x):
        """On how many of the past 30 days there was a drop here. Nothing without a count for every place."""
        history = x.get("history")
        if not history:
            return []
        counts = [days for _, days in history]
        if len(set(counts)) == 1:
            line = w("dip.days.each" if len(counts) > 1 else "dip.days", n=counts[0])
        else:
            country = x["places"][0].get("country")
            named = [(self.regions({"places": [{"country": country, "region": region}]}) or [country_of(x["places"][0])])[0]
                     for region, _ in history]
            line = w("dip.days.list", places=join([m(name, " ", days) for name, days in zip(named, counts)]))
        if min(counts) >= 10:
            line = m(line, " ", w("dip.days.common"))
        return [("Is this unusual here?", line)]

    def dips_heading(self):
        n = len(self.dips)
        return w("strip.dips", n=n) if n > 1 else w("strip.dips.one")

    def dip_panel(self):
        items = []
        for x in _newest(self.dips):
            name = country_of(x["places"][0])
            if self.regions(x):
                name = m(join(self.regions(x)), ", ", name)
            state = w("dip.going" if x["open"] else "dip.over")
            items.append((name, w("all.dip", date=stamp(x["started"], precise(x)), state=state,
                                  org=join(x["reported_by"])), self.links_line([self.charts(x)])))
        return self.panel("dips", self.dips_heading() if self.dips else w("dips.heading"), m(
            p(w("dips.lead") if self.dips else m(w("dips.lead.none"), self.missed("ioda")), "lead"), *[self.dip(g) for g in self.groups],
            self.every("dips-all", words.TOPICS["dips"], self.topic_list(items), ["ioda"],
                       [("ioda", "IODA’s own site")])))

    # ---- security holes

    def flaw_words(self, flaws):
        return tag("ul", m(*[tag("li", m(f["name"], " (", f["cve"], "): “", f["what"], "”")) for f in flaws]))

    def home_article(self, row, flaws):
        update_address = row[5]
        # "Install the latest update" only when every one of these flaws says so and points at an update page.
        install = bool(update_address) and all(
            (f.get("maker_link") or "").startswith(update_address) and f.get("required_action", "").startswith("Apply")
            for f in flaws)
        added = max(f["added"] for f in flaws)
        rows = [("When", w("cyber.when", ago=ago(added, True), date=dd(added, True)))] + self.attacked(flaws) + [
                ("Who is behind it?", w("cyber.who")),
                ("How do we know?", w("sure.one", org=words.ORGS["CISA"])),
                ("Do I need to do anything?",
                 strong(w("cyber.do.update" if install else "cyber.do.maker", product_or=row[3])))]
        links, seen = [], set()
        for f in flaws:
            if f.get("maker_link") and f["maker_link"] not in seen:
                seen.add(f["maker_link"])
                links.append(out(w("link.read", org=f["maker"]), f["maker_link"]))
        due = [f["due"] for f in flaws if f.get("due")]
        known = "known" if any(f.get("ransomware") for f in flaws) else "not known"
        tech = m(p(strong(w("cyber.words"))), self.flaw_words(flaws),
                 p(w("cyber.fixby", date=dd(min(due), True) if due else "not given", known=known)),
                 self.year(flaws))
        return self.article(None, w("cyber.title", product=row[1]), w("cyber.what"), rows, links,
                            m(self.hole_guess(flaws), self.details(tech)))

    def attacked(self, flaws):
        """The maker's own sentences on who was attacked, each said once."""
        found = {}
        for f in flaws:
            a = f.get("attack")
            if a:
                finders = found.setdefault((a["maker"], a["said"]), [])
                if a.get("finders") and a["finders"] not in finders:
                    finders.append(a["finders"])
        parts = []
        for (maker, said), finders in found.items():
            line = w("cyber.attacked", maker=maker, said=said)
            if finders:
                line = m(line, " ", w("cyber.credit", finders="; ".join(x.rstrip(". ") for x in finders)))
            parts.append(line)
        if not parts:
            return []
        return [("Who was attacked?", m(*[tag("span", part, cls="ot") for part in parts]) if len(parts) > 1
                 else parts[0])]

    def year(self, flaws):
        """How many holes CISA listed in the past year, and how many were these makers'."""
        newest = max(flaws, key=lambda f: f["added"])["event"].get("year")
        if not newest:
            return ""
        lines = [w("cyber.year", n=newest["total"])]
        counts = {}
        for f in flaws:
            counts.update(f["event"].get("year", {}).get("makers", {}))
        for maker in dict.fromkeys(f["maker"] for f in flaws):
            if maker in counts:
                lines.append(w("cyber.year.one" if counts[maker] == 1 else "cyber.year.many",
                               k=counts[maker], maker=maker))
        return p(Markup(" ".join(lines)))

    def rest_article(self, heading, lead, flaws):
        return self.article(None, heading, lead, [], (),
                            m(self.hole_guess(flaws),
                              self.details(self.flaw_words(flaws), w("cyber.words.these", n=len(flaws)))))

    def home_rows(self):
        found = []
        for f in self.flaws:
            if f["row"] and f["row"][4] == "home" and f["row"] not in found:
                found.append(f["row"])
        return found

    def cyber_panel(self):
        home = self.home_rows()
        articles = [self.home_article(row, [f for f in self.flaws if f["row"] == row]) for row in home]
        work = [f for f in self.flaws if f["row"] and f["row"][4] != "home"]
        if work:
            heading = w("cyber.rest.work.more" if home else "cyber.rest.work", n=len(work))
            articles.append(self.rest_article(heading, w("cyber.do.work"), work))
        other = [f for f in self.flaws if not f["row"]]
        if other:
            # Who uses these is not known, so nobody is said to.
            names = list(dict.fromkeys(_named(f) for f in other))
            either = names[0] if len(names) == 1 else "%s or %s" % (", ".join(names[:-1]), names[-1])
            articles.append(self.rest_article(w("cyber.rest.other", n=len(other)),
                                              w("cyber.do.maker", product_or=either), other))
        if not articles:
            articles = [p(self.silent("cisa") if self.down("cisa")
                          else m(strong(w("cyber.none")), " ", w("row.cyber.none"), self.missed("cisa")))]
        lines = [self.big_listed(x) for x in self.attacks]
        for f in self.flaws:
            cve = tag("span", f["cve"], cls="nb")
            link = (out(w("link.read", org=f["maker"]), f["maker_link"]) if f.get("maker_link")
                    else out(w("link.cisa"), f.get("link")))
            if f["row"]:
                line = w("all.flaw", what=f["row"][2], date=stamp(f["added"], True), cve=cve)
            else:
                line = w("all.flaw.unknown", date=stamp(f["added"], True), cve=cve)
            lines.append((f["row"][1] if f["row"] else _named(f), line, self.links_line([link])))
        head = p(w("cyber.intro"), "lead")
        if self.attacks:  # the security holes stand below them, under a heading of their own
            head = m(*self.big_all(self.attacks, "cyber"),
                     tag("div", m(tag("h3", w("big.holes")), p(w("cyber.intro"))), cls="lead holes"))
        return self.panel("cyber", w("big.attacks") if self.attacks else "Cyber threats", m(
            head, *articles,
            self.every("cyber-all", words.TOPICS["cyber"],
                       m(self.topic_list(lines), p(w("print.list", n=len(lines)), "onpaper") if len(lines) > 1 else ""), ["cisa"],
                       [("cisa", "CISA’s full list")])))

    # ---- travel

    def travel_since(self):
        since = self.data.get("advisories", {}).get("since")
        now, start = parse_time(self.data["built_at"]), parse_time(since)
        if not start:
            return Markup("")
        if (now - start).days > 7:
            return w("row.travel.week")
        return w("row.travel.none", since=_day(start.astimezone(EASTERN)))

    def travel_article(self, x):
        moved = _moved(x)
        heading = {1: "travel.title", -1: "travel.title.lowered", 0: "travel.title.changed"}[moved]
        if moved:
            lead = w("travel.what", country=x["country"], old=x["previous_level"], new=x["level"], official=_official(x))
        else:
            lead = w("travel.what.changed", country=x["country"], new=x["level"], official=_official(x))
        cause = x.get("cause")
        rows = [("When", w("travel.when", date=dd(x.get("advisory_date"), True), when=when(x.get("noticed")))),
                ("Reason given", w("travel.cause", quote=cause["quote"]) if cause else w("travel.cause.none")),
                ("Do I need to do anything?", w("travel.do"))]
        return self.article(self.ids[x["id"]], w(heading, country=x["country"]), lead, rows,
                            [out(w("link.read", org="the State Department"), x.get("link"))],
                            m(self.guess(x["id"]), self.back("travel")))

    def travel_panel(self):
        if self.travel:
            top = [self.travel_article(x) for x in self.travel]
        else:
            top = [p(self.silent("advisories") if self.down("advisories")
                     else m(strong(w("travel.none")), " ", self.travel_since(), self.missed("advisories")), "lead")]
        levels = tag("ul", m(*[tag("li", m(strong("Level %d" % k), tag("span", v))) for k, v in words.LEVELS.items()]),
                     cls="lv")
        items = []
        for x in _newest(self.travel):
            if x.get("previous_level"):
                name = w("travel.line", country=x["country"], old=x["previous_level"], new=x["level"])
            else:
                name = e(x["country"])
            items.append((name, w("all.travel", date=stamp(x.get("advisory_date"), True)),
                          self.links_line([out(w("link.read", org="the State Department"), x.get("link"))])))
        return self.panel("travel", "Travel warnings", m(
            *top, tag("article", m(tag("h3", w("travel.levels.title")), p(w("travel.levels")), levels), cls="item"),
            self.every("travel-all", words.TOPICS["travel"], self.topic_list(items, "travel.empty"), ["advisories"],
                       [("advisories", "The State Department’s full list of countries")])))

    # ---- White House, Congress, military

    def order_article(self, x):
        doc = x["document"]
        if doc.get("signed"):
            order = doc.get("type") == "Executive Order"
            key = "order.what.number" if order and doc.get("order") else "order.what" if order else "order.what.other"
            lead = w(key, date=dd(doc["signed"], True), **({"number": doc["order"]} if key == "order.what.number" else {}))
        else:
            lead = w("order.published", date=dd(doc.get("published"), True))
        heading = x["title"]
        rows = [("When was it published?", w("order.when", date=dd(doc.get("published"), True))),
                ("What does it say?", self.order_says(doc))]
        return self.article(None, heading, lead, rows,
                            [out(w("link.read", org="the " + x.get("publisher", "Federal Register")), x.get("link"))],
                            self.guess(x["id"]))

    def order_says(self, doc):
        """Its own headings and its length. No summary."""
        pages = doc.get("pages")
        if pages == 1:
            says = w("order.length.one")
        elif pages:
            says = w("order.length", n=words.PAGES.get(pages, pages))
        else:
            says = w("order.says")
        if doc.get("parts"):
            says = m(w("order.parts", headings=Markup(", ").join(m("“", h, "”") for h in doc["parts"])), " ", says)
        return says

    def bill_facts(self, bill):
        """The summary by Congress's researchers, the votes and the sponsor, when the bill's file was read."""
        found = bill.get("file")
        if not found:
            return []
        summary, lines = found["summary"], []
        if summary:
            lines.append(w("bill.summary", version=self.version(summary), words=summary["text"]))
        else:
            lines.append(w("bill.summary.none"))
        rest = [w("bill.vote." + v["how"], chamber=v["chamber"], date=self.bill_day(v["date"]),
                  final=w("bill.vote.final") if v["final"] else "",
                  **({"yeas": v["yeas"], "nays": v["nays"]} if v["how"] == "count" else {}))
                for v in found["votes"]]
        who = found["sponsor"]
        if who:
            rest.append(w("bill.sponsor", title=who["title"], name=who["name"], party=bills.PARTIES[who["party"]],
                          state=bills.STATES[who["state"]]))
        if rest:
            lines.append(Markup(" ".join(rest)))
        return lines

    def bill_day(self, date):
        """A vote can be a year old, so then the year is said."""
        t = parse_time(date)
        return m(_day(t), "" if t.year == parse_time(self.data["built_at"]).year else ", %d" % t.year)

    def version(self, summary):
        name = summary["ver"]
        if name.startswith("Introduced"):
            return w("bill.first.changed" if summary["changed"] else "bill.first.same")
        for start, key in (("Passed House", "house"), ("Passed Senate", "senate"), ("Reported", "committee"),
                           ("Public Law", "law")):
            if name.startswith(start):
                return w("bill.ver." + key)
        return w("bill.ver.other", name=name)

    def policy_line(self, x, full=False):
        if x["kind"] == "congress":
            bill = x["bill"]
            step = words.STEPS.get(bill["status"], "latest action")
            line = w("all.bill", Step=step[0].upper() + step[1:], date=stamp(bill["action_date"], True))
            official = bill.get("official")
            facts = self.bill_facts(bill) if full else []
            if facts:
                line = w("all.bill.short", Step=step[0].upper() + step[1:], date=stamp(bill["action_date"], True))
            if facts:  # the researchers' words say more than the official title
                line = m(line, *[tag("span", part, cls="ot") for part in facts])
            elif official and official != bill.get("title"):
                line = m(line, tag("span", w("bill.official", title=official), cls="ot"))
            return (bill.get("title") or bill["code"], line,
                    self.links_line([out(w("link.read", org="Congress.gov"), x.get("link"))]))
        doc = x["document"]
        kind = doc.get("type") or "Document"
        if doc.get("signed"):
            line = w("all.order", type=kind, date=stamp(doc["signed"], True))
        else:
            line = w("all.order.unsigned", type=kind, date=stamp(doc.get("published"), True))
        link = out(w("link.read", org="the " + x.get("publisher", "Federal Register")), x.get("link"))
        return x["title"], line, self.links_line([link])

    def military(self):
        items = _newest(self.data["military"], "time")
        lines = []
        for item in (i for i in items if not i["community"]):
            outlet = item["outlet"] if item["outlet"].startswith("USNI") else "the " + item["outlet"]
            lines.append((item["headline"], w("all.news", date=stamp(item["time"]), outlet=outlet),
                          self.links_line([out(w("link.read", org=outlet), item["link"])])))
        body = self.topic_list([self.big_listed(x) for x in self.forces] + lines)
        left = [i for i in items if i["community"]]
        if left:
            label = w("all.community", n=len(left)) if len(left) > 1 else w("all.community.one")
            body = m(body, self.details(tag("ul", m(*[tag("li", out(i["headline"], i["link"])) for i in left])), label))
        return self.every("military-all", words.TOPICS["military"], body, ["usni", "navy", "airforce"],
                          [("usni", "USNI News"), ("navy", "US Navy"), ("airforce", "US Air Force")])

    def washington_panel(self):
        if self.orders:
            top = [self.order_article(x) for x in self.orders]
        elif self.down("fedreg"):
            top = [p(self.silent("fedreg"), "lead")]
        else:
            top = [p(m(strong(w("order.none")), " ", w("row.wash.none"), " ", self.congress_words(), self.missed("fedreg")), "lead")]
        lines = [self.policy_line(x) for x in _newest(self.orders + self.bills)]
        listed = self.topic_list(lines)
        if self.named:
            n = len(self.named)
            left = [self.policy_line(x) for x in _newest(self.named)]
            listed = m(listed, self.details(
                tag("ul", m(*[tag("li", m(strong(name), tag("span", line), links)) for name, line, links in left]),
                    cls="lst"), w("all.naming", n=n) if n > 1 else w("all.naming.one")))
        if self.source("congress").get("partial"):
            listed = m(listed, p(w("row.wash.partial"), "soft"))
        if self.bills:
            top.append(self.bill_guess())
        return self.panel("washington", "White House, Congress, military", m(
            *self.big_all(self.forces, "washington"), *top,
            self.every("washington-all", words.TOPICS["washington"],
                       m(listed, p(w("order.delay"), "soft")), ["fedreg", "congress"],
                       [("fedreg", "All presidential documents at the Federal Register"),
                        ("congress", "Congress.gov")]),
            self.military()))

    # ---- about

    def source_state(self, s):
        if not s["enabled"]:
            return w("about.off")
        if not s["last_success"]:
            return w("about.never")
        if self.down(s["name"]):
            return w("about.down", date=dd(s["last_success"]))
        if s["error"]:
            return w("about.missed", time=dd(s["last_success"]))
        t = parse_time(s["last_success"])
        return w("about.working", time=clock(t) if t else "an unknown time")

    def working(self):
        """The whole list in one sentence, by the same test as the line of each source."""
        sources = self.data["sources"]
        good = sum(1 for s in sources
                   if s["enabled"] and s["last_success"] and not s["error"] and not self.down(s["name"]))
        return w("about.all" if good == len(sources) else "about.some", n=good, total=len(sources))

    def notice(self, n):
        if n["kind"] == "reset":
            return w("about.reset", date=dd(n["time"]))
        if n["kind"] == "ioda_problem":
            return w("about.ioda", date=dd(n["time"]), n=n["countries"])
        if n["kind"] == "stale":
            if not n.get("time"):
                return w("row.unsure.never", org=the(n["source"]))
            return w("row.unsure", org=the(n["source"]), date=dd(n["time"]))
        return Markup("")

    def about_panel(self):
        def article(heading, body):
            return tag("article", m(tag("h3", heading), body), cls="item")

        notes = [p(self.notice(n)) for n in self.data["notices"]]
        listed = []
        for s in self.data["sources"]:
            topic = words.SOURCE_TOPICS.get(s["name"], "")
            line = m(topic, ". " if topic else "", self.source_state(s), " " if s.get("note") else "",
                     s.get("note") or "")
            listed.append(tag("li", m(out(s["label"], s["home"]) or e(s["label"]), tag("span", line))))
        how = [p(w("about.how.%d" % n)) for n in (1, 2, 3)]
        how.append(p(w("about.how.guess")))
        how.append(p(w("about.left")))
        how.append(p(w("about.owners")))
        how.append(p(m("Map outlines: ", out("Natural Earth", NATURAL_EARTH), ", public domain.")))
        if self.source("cloudflare")["enabled"]:
            how.append(p(m("Outage records: Cloudflare Radar, ", out("CC BY-NC 4.0", CLOUDFLARE_LICENCE), ".")))
        how.append(p(tag("a", "For programmers: this page as a data file", href="data.json")))
        return self.panel("about", "About this page", m(
            article("Notes about today", m(*notes)) if notes else "",
            article("Where this comes from", m(p(self.working(), "lead"), tag("ul", m(*listed), cls="lst"))),
            article("How this page works", m(*how))))

    # ---- the first screen

    def status(self):
        outages, updates, lines = self.outages, self.updates, []
        bad = [name for name in words.TOP_SOURCES if self.down(name)]
        downs = []
        for name, what in words.MISSING.items():
            if not self.down(name):
                continue
            s = self.source(name)
            if s["last_success"]:
                downs.append(w("status.down.sub", org=the(s["label"]), date=dd(s["last_success"]),
                               what=what.replace("new ", "")))
            else:
                downs.append(self.silent(name))
        attack = self.lead()
        if attack:
            orgs = attack["reported_by"]
            orgs = join(orgs) if len(orgs) < 4 else w("big.many", org=orgs[0], n=len(orgs) - 1)
            sub = w("big.top", when=when(attack["started"], True), orgs=orgs, found=self.found(attack))
            own = self.big_original(attack)
            return tag("div", m(tag("h1", go(self.big_title(attack), self.ids[attack["id"]])),
                                p(own, "sub") if own else "", p(sub, "sub"),
                                *[p(line, "sub") for line in downs]), cls="status")
        used_update, to = False, ""  # to: what a click on the headline opens
        org = updates[0]["said"]["said_by"] if updates else ""
        if len(outages) == 1:
            x = outages[0]
            to = self.ids[x["id"]]
            head = (w("status.outage.one", place=join(places(x)[:3])) if x.get("places")
                    else w("status.outage.noplace"))
            key = "status.outage.sub" if x.get("start_kind") == "reported" else "status.outage.began"
            lines.append(w(key, when=when(x["started"], precise(x)), over=self.over(x, True)))
        elif outages:
            head, to = w("status.outage.many", n=len(outages)), "outages"
            if self.same_count():
                lines.append(self.same_words())
        elif self.raised:
            x = self.raised[0]
            head, to = w("status.travel", country=x["country"]), self.ids[x["id"]]
            lines.append(w("status.travel.sub", old=x["previous_level"], new=x["level"], official=_official(x)))
        elif bad:
            head = (w("status.unsure", what=words.MISSING[bad[0]]) if len(bad) == 1
                    else w("status.unsure.many", n=len(bad)))
            to = "about"
        elif len(self.flaws) == 1:
            head, to = w("status.cyber.one"), "cyber"
            lines.append(w("status.cyber.sub.one"))
        elif self.flaws:
            head, to = w("status.cyber", n=len(self.flaws)), "cyber"
            lines.append(w("status.cyber.sub"))
        elif self.security:
            x = self.security[0]
            head = w("status.order" if x["document"].get("signed") else "status.order.unsigned", title=x["title"])
            to = "washington"
        elif updates:
            used_update = True
            head, to = w("status.update"), self.ids[updates[0]["id"]]
            lines.append(w("status.update.sub", org=org, n_updates=self.n_updates(), when=when(updates[0]["started"])))
        else:
            head = w("status.none")
            asked = [s for s in self.data["sources"] if s["enabled"] and not s.get("extra")]
            # "Every connected source answered" only when it is so.
            if not any(s["stale"] or s["error"] for s in asked):
                built = self.data["built_at"]
                lines.append(w("status.none.sub", upd=tag("span", "on " + dd(built), data_upd=built)))
        if outages and self.raised:
            lines.append(w("status.travel.also", country=self.raised[0]["country"]))
        if updates and not outages and not used_update:
            lines.append(w("status.update.also", org=org, n_updates=self.n_updates()))
        subs = ([p(Markup(" ".join(lines)), "sub")] if lines else []) + [p(line, "sub") for line in downs]
        return tag("div", m(tag("h1", go(head, to) if to else head), *subs), cls="status")

    def outage_row(self):
        outages, updates = self.outages, self.updates
        if outages:
            where = [places(x)[0] if x.get("places") else w("row.outage.noplace") for x in outages]
            if len(outages) == 1:
                if not outages[0].get("places"):
                    line = m(where[0], ". ", w("outage.where.none"))
                else:
                    line = w("row.outage.one" if outages[0].get("cause") else "row.outage.nocause", place=where[0])
            else:
                shown = [x if isinstance(x, Markup) else brief(x) for x in where]
                if len(shown) > 3:
                    shown = shown[:3] + [w("row.outage.more", n=len(shown) - 3)]
                line = w("row.outage.many", places=join(shown))
            newest = max(outages, key=lambda x: parse_time(x["started"]))
            day = self.day_of(newest)
            line = m(w("row.outage.day", date=day), " ", line) if len(outages) == 1 else m(line, " ", w("row.outage.days", date=day))
            if self.same_count():
                line = m(line, " ", self.same_words())
            if updates:
                line = m(line, " ", w("row.outage.also", org=updates[0]["said"]["said_by"], n_updates=self.n_updates()))
            return "%d reported" % len(outages), "", line
        going = [x for x in self.long if x.get("open")]
        if going:
            x = going[0]
            where = places(x)[0] if x.get("places") else w("row.outage.noplace")
            return "No new ones", "even", w("row.outage.long", place=where)
        if updates:
            return ("No outage confirmed", "even",
                    w("row.update", org=updates[0]["said"]["said_by"], n_updates=self.n_updates()))
        if self.down("netblocks"):
            return "Could not check", "even", self.silent("netblocks")
        return self.quiet("None reported", self.no_outage(), "netblocks", "cloudflare")

    def day_of(self, x):
        """Only the day it was reported or began, in Eastern time; a date without a time is not converted."""
        return dd(x["started"], True) if precise(x) else _day(parse_time(x["started"]).astimezone(EASTERN))

    def no_outage(self):
        """Names only the sources that were in fact read."""
        read = [n for n in ("netblocks", "cloudflare") if not self.unchecked(n)]
        if len(read) == 2:
            return w("row.outage.none")
        return w("row.outage.none.one", org=self.source(read[0] if read else "netblocks")["label"])

    def attack_row(self):
        """The newest large attack, then in a few words what else the topic holds. The holes may be unread: that is said."""
        value, cls, line = self.cyber_row()
        if not self.attacks:
            return "Cyber threats", value, cls, line
        more = [count(k, one) for k, one in ((len(self.attacks) - 1, "more large attack"),
                                             (len(self.flaws), "security hole")) if k]
        rest = w("big.also", things=join(more)) if more else ""
        unread = self.silent("cisa") if self.down("cisa") else self.missed("cisa")
        return (w("big.attacks"), w("big.new", date=dd(self.attacks[0]["started"], True)), "",
                m(w("big.row.top") if self.lead() else self.big_line(self.attacks[0]), " " if rest else "", rest,
                  " " if unread else "", unread))

    def forces_row(self):
        """The newest large military event, then what the White House and Congress have."""
        value, cls, line = self.washington_row()
        if not self.forces:
            return value, cls, line
        rest = m(w("big.also", things=value), " " if self.congress_words() else "", self.congress_words()) if cls == "" else line
        return (w("big.new", date=dd(self.forces[0]["started"], True)), "",
                m(self.big_line(self.forces[0]), " ", rest))

    def cyber_row(self):
        if not self.flaws:
            if self.down("cisa"):
                return "Could not check", "even", self.silent("cisa")
            return self.quiet("No new ones", w("row.cyber.none"), "cisa")
        home = self.home_rows()
        in_home = [f for f in self.flaws if f["row"] in home]
        if len(in_home) == 1:
            line = w("row.cyber.one", product=home[0][1])
        elif home:
            line = w("row.cyber.some", products=join(row[1] for row in home))
        elif all(f["row"] for f in self.flaws):
            line = w("row.cyber.work")
        else:
            line = w("row.cyber.plain")
        return "%d new" % len(self.flaws), "", line

    def travel_row(self):
        if not self.travel:
            if self.down("advisories"):
                return "Could not check", "even", self.silent("advisories")
            return self.quiet("No changes", self.travel_since(), "advisories")
        x = (self.raised or self.travel)[0]
        total, up = len(self.travel), len(self.raised)
        if up == total:
            value = "%d raised" % up
        elif all(_moved(t) == -1 for t in self.travel):
            value = "%d lowered" % total
        else:
            value = count(total, "change")
        key = {1: "row.travel.up", -1: "row.travel.down", 0: "row.travel.changed"}[_moved(x)]
        return value, "", w(key, country=x["country"], new=x["level"], official=_official(x))

    def unchecked(self, name):
        """Not connected, or the last try did not work."""
        return self.off(name) or bool(self.source(name)["error"])

    def congress_words(self):
        """No answer at all, or only part of the list read so far."""
        if self.unchecked("congress"):
            return w("row.wash.congress")
        return w("row.wash.partial") if self.source("congress").get("partial") else ""

    def bills_sentence(self):
        """How many bills reached the furthest step any of them reached."""
        for step in ("law", "sent", "vetoed", "override_passed", "override_failed", "passed"):
            n = sum(1 for x in self.bills if x["bill"]["status"] == step)
            if n:
                if n == 1:
                    return w("row.wash.bills.one", step=words.STEPS[step])
                return w("row.wash.bills", n=n, step=words.STEPS_MANY[step])
        return ""

    def washington_row(self):
        congress = self.congress_words()
        bills = count(len(self.bills), "bill")
        if self.security:
            x = self.security[0]
            all_orders = all(o["document"].get("type") == "Executive Order" for o in self.security)
            value = count(len(self.security), "order" if all_orders else "document")
            if self.bills:
                value += ", " + bills
            signed = x["document"].get("signed")
            line = (w("row.wash.order", title=x["title"], date=dd(signed, True)) if signed
                    else w("row.wash.unsigned", title=x["title"]))
            if self.bills:
                line = m(line, " ", self.bills_sentence())
            return value, "", m(line, " " if congress else "", congress)
        if self.bills:
            bill = self.bills[0]["bill"]
            line = (w("row.wash.bill", step=words.STEPS.get(bill["status"], "had a new action"),
                      title=bill.get("title") or bill["code"]) if len(self.bills) == 1 else self.bills_sentence())
            return bills, "", m(line, " " if congress else "", congress)
        if self.down("fedreg"):
            return "Could not check", "even", self.silent("fedreg")
        return self.quiet("No new security orders", m(w("row.wash.none"), " " if congress else "", congress), "fedreg")

    def topic_rows(self):
        """One entry for each topic beside the map. A new topic is one more entry here and its panel."""
        return [("outages", "Internet outages") + self.outage_row(), ("cyber",) + self.attack_row(),
                ("travel", "Travel warnings") + self.travel_row(),
                ("washington", "White House, Congress, military") + self.forces_row()] + \
            ([("usru", "US and Russia") + self.usru_row()] if self.usru else [])

    def row(self, ident, label, value, cls, line):
        number = tag("span", m(Markup(CHECK_MARK) if cls == "calm" else "", value), cls=("n " + cls).strip())
        return tag("a", m(tag("span", m(tag("span", label), number), cls="hd"), tag("span", line, cls="s")),
                   cls="row", href="#" + ident, data_open=ident)

    def strip(self):
        if self.dips:
            countries = count(len(self.groups), "country", "countries")
            going = sum(1 for x in self.dips if x["open"])
            second = (w("strip.dips.open", c=countries, open=going) if going
                      else w("strip.dips.over", c=countries))
            mark, first, link = tag("i", "?", cls="k q", aria_hidden="true"), self.dips_heading(), "See where"
        else:
            unsure = self.down("ioda")
            first = w("strip.dips.unsure" if unsure else "strip.dips.none")
            second = self.silent("ioda") if unsure else m(w("strip.dips.quiet"), self.missed("ioda"))
            mark, link = "", "What is a drop?"
        return tag("a", m(mark, tag("span", m(strong(first), tag("span", second, cls="soft"))),
                          tag("span", link, cls="go")), cls="strip", href="#dips", data_open="dips")

    # ---- the map

    def markers(self):
        """(point, address on the page, sign, class, name on the map, name read out, place, its entries). Known places only."""
        found = []

        def add(x, sign, cls):
            seen = set()
            for place in x.get("places", []):
                at = worldmap.point(place)
                if not at or at in seen:
                    continue
                seen.add(at)
                name = place_name(place)
                if name == words.REGIONS[("US", "Washington")]:
                    name = brief(name)
                found.append((at, self.ids[x["id"]], sign, cls, name, self.title(x), place, [x]))

        for x in self.outages + [ev for ev in self.long if ev.get("open")]:
            add(x, "!", "al")
        for x in self.updates:
            add(x, "i", "up")
        for x in self.raised:
            at = x.get("places") and worldmap.point({"country": x["places"][0]["country"]})
            if at:
                found.append((at, self.ids[x["id"]], "!", "al", x["country"] + ": travel",
                              w("travel.title", country=x["country"]), x["places"][0], [x]))
        spots = {}  # one marker for a country and kind: the newest large event, and how many there are
        for x in self.attacks + self.forces:
            for place in x["places"]:
                spots.setdefault((x["area"], place["country"]), []).append((x, place))
        for (area, country), group in spots.items():
            x, place = group[0]
            if any(other != place for _, other in group):
                place = {"country": country, "name": country_of(place)}
            at, name, n = worldmap.point(place), place_name(place), len(group)
            if at:
                found.append((at, self.ids[x["id"]], "!", "al", name if n == 1 else w("big.pin", place=name, n=n),
                              w("big.pin.one", place=name, title=self.big_said(x)) if n == 1
                              else w("big.pin." + area, place=name, n=n, title=self.big_said(x)),
                              place, [other for other, _ in group]))
        for group in self.groups:
            place = group[0]["places"][0]
            at = worldmap.point({"country": place["country"]})
            if at:
                found.append((at, "dip-" + place["country"], "?", "q", country_of(place), self.title(group[0]),
                              place, group))
        return found

    def together(self, pins):
        """One marker for a country or region in place of several of one kind, and the list it opens.

        pins: (number, marker) of one half of the map. The page holds every such marker that could be needed;
        the script shows one only where a map is too small for the single ones. Without it they stay away."""
        sets = {}
        for number, marker in pins:
            for level, area in enumerate((country_of(marker[6]),) + worldmap.AREAS.get(marker[6]["country"], ())):
                sets.setdefault((level, marker[3], area), []).append((number, marker))
        marks, panels, names, seen = [], [], [], set()
        for (level, cls, area), members in sorted(sets.items(), key=lambda s: (s[0][0], len(s[1]))):
            numbers = " ".join(number for number, _ in members)
            if len(members) < 2 or numbers in seen:
                continue
            seen.add(numbers)
            ident = "map-%s-%s" % (cls, re.sub("[^a-z]+", "-", area.lower()))
            while ident in self.lists:  # "North America" with and without the Caribbean, or both halves of the map
                ident += "-2"
            self.lists.add(ident)
            n = len({x["id"] for _, marker in members for x in marker[7]})
            what = w("map.many." + cls, place=area, n=n)
            marks.append(tag("a", m(tag("i", members[0][1][2]), tag("b", w("big.pin", place=area, n=n))),
                             cls="pin %s many" % cls, id="on-" + ident, href="#" + ident, data_open=ident, data_of=numbers,
                             aria_label=w("map.many.open", what=what)))
            countries = {}
            for _, marker in members:
                countries.setdefault(country_of(marker[6]), []).append(marker)
            rows = []
            for country, found in sorted(countries.items(), key=lambda c: str(c[0])):
                if cls == "q":
                    drops = len(found[0][7])
                    lines = [go(w("map.many.drops", n=drops) if drops > 1 else w("map.many.drop"), found[0][1])]
                else:
                    lines = [m(go(self.big_title(x) if self.language(x) else x["title"], self.ids[x["id"]]),
                               tag("span", self.big_original(x), cls="soft") if self.language(x) else "")
                             if x.get("area") else go(self.title(x), self.ids[x["id"]])
                             for x in {x["id"]: x for marker in found for x in marker[7]}.values()]
                rows.append(tag("li", m(strong(country), *[tag("span", line, cls="go2") for line in lines])))
            panels.append(tag("section", m(tag("h2", w("map.many")), tag("h3", what), p(w("map.many.lead")),
                                           tag("ul", m(*rows), cls="lst")), cls="panel many", id=ident, tabindex="-1"))
            if len(countries) > 1:  # "United States: 6 reported: United States." names it twice
                names.append(tag("p", m(strong(what), ": ", join(sorted(map(str, countries))), "."),
                                 cls="names", data_for=ident))
        return marks, panels, names

    def map(self, land):
        """The map, and the style rules that put its markers in place."""
        markers, rules, halves, lists, names = self.markers(), [], [], [], []
        for index, (west, east, label) in enumerate(worldmap.HALVES):
            x0, width = worldmap.left(west), worldmap.left(east) - worldmap.left(west)
            pins, own = [], []
            for marker in markers:
                at, ident, sign, cls, name, spoken = marker[:6]
                if not (west <= at[0] < east or (index == 1 and at[0] == east)):
                    continue
                x, y = worldmap.xy(*at)
                number = "pin%d" % (len(rules) + 1)
                rules.append("#%s{left:%.2f%%;top:%.2f%%}" % (number, (x - x0) / width * 100,
                                                              y / worldmap.HEIGHT * 100))
                pins.append(tag("a", m(tag("i", sign), tag("b", name)), cls="pin " + cls, id=number,
                                href="#" + ident, data_open=ident, aria_label=spoken))
                own.append((number, marker))
            marks, found, said = self.together(own)
            pins, lists, names = pins + marks, lists + found, names + said
            defs = Markup('<defs><path id="land" d="%s"/></defs>' % e(land)) if index == 0 else ""
            svg = Markup('<svg viewBox="%.1f 0 %.1f %d" role="img" aria-label="%s">%s<use href="#land"/></svg>'
                         % (x0, width, worldmap.HEIGHT, e(label), defs))
            halves.append(tag("div", m(svg, *pins), cls="half " + ("west" if index == 0 else "east")))
        legend = [tag("span", m(tag("i", sign, cls="k " + cls, aria_hidden="true"), " ", text))
                  for cls, sign, text in (("al", "!", "Someone reported it"),
                                          ("up", "i", "Update, no outage confirmed"),
                                          ("q", "?", "Internet drop, cause unknown"))
                  if any(marker[3] == cls for marker in markers)]
        return (m(tag("div", m(*halves), cls="map"),
                  p(m(*legend) if legend else "Nothing to mark on the map right now.", "legend"),
                  tag("p", "", cls="noroom", hidden="hidden", data_say=w("map.noroom")), *names),
                Markup("".join(rules)), lists)

    def html(self, shell, land):
        built, hours = self.data["built_at"], int(self.data["page_stale_hours"])
        band = tag("p", w("old.band", when=when(built), date=dd(built)), cls="band", data_old=built, data_hours=hours)
        band = Markup(band.replace("<p ", "<p hidden ", 1))
        drawn, rules, lists = self.map(land)
        panels = [self.outage_panel(), self.cyber_panel(), self.travel_panel(), self.washington_panel(),
                  self.dip_panel(), self.about_panel()] + ([self.usru_panel()] if self.usru else []) + lists
        return shell.substitute(
            first(), style_hash=_digest(rules), pins=rules, band=band,
            updated=tag("span", "Updated " + dd(built), data_upd=built, data_pre="Updated "),
            stale=w("old.nojs", n=hours), status=self.status(),
            rows="\n".join(self.row(*row) for row in self.topic_rows()), map=drawn, strip=self.strip(),
            about=m(tag("a", "How to read this page", href="how.html"), " ", go("About this page", "about")), panels="\n".join(panels))


def _read(name, encoding="utf-8"):
    with open(os.path.join(WEB, name), encoding=encoding) as f:
        return f.read()


def _digest(text):
    """What the page's policy names, so that this one inline script or style may run and no other."""
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def _version(name):
    """A short mark that changes with the file. It stands in the file's address, so a browser that still keeps the
    file of the page before asks for the new one: page, script and style always belong together."""
    return hashlib.sha256(_read(name).encode("utf-8")).hexdigest()[:10]


def first():
    script = _read("first.js")
    return {"first": script, "first_hash": _digest(script), "app_v": _version("app.js"), "style_v": _version("style.css")}


def how():
    """The page "How to read this page"."""
    return string.Template(_read("how.html")).substitute(first())


def page(data):
    return Page(data).html(string.Template(_read("template.html")), _read("land.txt", "ascii").strip())


def check(event):
    """Raises when this event could not be written out. Nothing is kept."""
    data = {"built_at": event["updated"], "page_stale_hours": 2, "sources": [], "events": [], "signals": [],
            "long_running": [], "military": [], "notices": [], "advisories": {}}
    if event["kind"] == "big_event":
        data["big"] = {"events": [event]}
    elif event.get("confidence") == "signal_only":
        event["places"][0]["country"]  # dips are listed by country
        data["long_running" if event.get("long_running") else "signals"].append(event)
    else:
        data["long_running" if event.get("long_running") else "events"].append(event)
    page(data).encode("utf-8")


def write(out_dir, data):
    text = page(data)
    with open(os.path.join(out_dir, "how.html"), "w", encoding="utf-8") as f:
        f.write(how())
    for name in ("style.css", "app.js", "lettering.woff2", "lettering-license.txt"):
        shutil.copyfile(os.path.join(WEB, name), os.path.join(out_dir, name))
    temporary = os.path.join(out_dir, "index.html.new")
    with open(temporary, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(temporary, os.path.join(out_dir, "index.html"))
