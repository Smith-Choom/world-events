"""Many markers on a small map: each stays on its own country, or one marker with a list stands for a region."""
import html
import json
import os
import random
import re
import shutil
import subprocess
import unittest

from test_large import QUOTES, data_with, entry, page
from test_page import BAD, Tags, everything, state, text
from world_events import render, words, worldmap

EUROPE = ["Belgium", "Luxembourg", "Spain", "Portugal", "Romania", "Ukraine", "United Kingdom"]
PROGRAM = r"""
const s=require('fs').readFileSync(process.argv[1],'utf8'),a=s.indexOf('function arrange('),b=s.indexOf('/* arranged */');
const arrange=new Function(s.slice(a,b)+';return arrange')();
const out=JSON.parse(require('fs').readFileSync(0,'utf8')).map(t=>{const m=arrange(t.P,t.G.map(g=>Array.isArray(g)?{of:g}:g),t.w,t.h,[]);
return {small:m.small,on:m.on.map(n=>({X:n.X,Y:n.Y,s:n.s,of:n.of,al:n.al,g:!!n.g}))}});console.log(JSON.stringify(out))"""


class Stub:
    """As much of a page as `together` needs."""
    def __init__(self):
        self.lists, self.ids = set(), {}

    def title(self, x):
        return x["id"]


def cases(sets, widths):
    """(markers, groups) of made-up days in real places, on both halves of the map, as the page would draw them."""
    made = []
    for chosen in sets:
        for west, east, _ in worldmap.HALVES:
            own = []
            for country, cls in chosen:
                at = worldmap.point({"country": country})
                if at and west <= at[0] < east:
                    x = {"id": country + cls}
                    own.append(("pin%d" % len(own), (at, "a", "!" if cls == "al" else "?", cls, country, country, {"country": country}, [x])))
            stub = Stub()
            stub.ids = {marker[7][0]["id"]: "a" for _, marker in own}
            marks = render.Page.together(stub, own)[0]
            groups = [[int(n[3:]) for n in g.split()] for g in re.findall('data-of="([^"]+)"', "".join(marks))]
            x0, width = worldmap.left(west), worldmap.left(east) - worldmap.left(west)
            for w in widths:
                scale = w / width
                made.append({"w": w, "h": worldmap.HEIGHT * scale, "G": groups, "P": [
                    {"x": (worldmap.xy(*m[0])[0] - x0) * scale, "y": worldmap.xy(*m[0])[1] * scale,
                     "s": 15 if m[3] == "al" else 13, "al": m[3] == "al"} for _, m in own]})
    return made


def drawn(made):
    return node(PROGRAM, made)


ROOM = r"""
const s=require('fs').readFileSync(process.argv[1],'utf8'),a=s.indexOf('function room('),b=s.indexOf('/* placed */');
const room=new Function(s.slice(a,b)+';return room')();
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(t=>{room(t.M,t.w,t.h);return t.M})))"""


def node(program, sent):
    done = subprocess.run(["node", "-e", program, os.path.join(render.WEB, "app.js")], input=json.dumps(sent),
                          capture_output=True, text=True, timeout=100)
    if done.returncode:
        raise AssertionError(done.stderr[-600:])
    return json.loads(done.stdout)


def places(*names, **kw):
    return data_with(*[entry(i + 1, place=name) for i, name in enumerate(names)], **kw)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Where(unittest.TestCase):
    """Half a map is 280 pixels wide on the smallest phone we support, up to about 660 on a tablet."""
    WIDTHS = (280, 310, 335, 350, 390, 485, 548, 660)

    @classmethod
    def setUpClass(cls):
        chance = random.Random(24)
        known = sorted(c for c in worldmap.POINTS["countries"] if worldmap.point({"country": c}))
        europe = [c for c in known if "Europe" in worldmap.AREAS.get(c, ())]
        sets = [[(c, chance.choice(("al", "q"))) for c in chance.sample(known, n)] for n in (1, 3, 8, 14, 20, 30) for _ in range(5)]
        sets += [[(c, chance.choice(("al", "al", "q"))) for c in chance.sample(europe, n)] for n in (2, 5, 9, 14) for _ in range(5)]
        sets.append([(c, "al") for c in known])
        cls.made = cases(sets, cls.WIDTHS) + cases(sets[::3], (140, 160, 200))
        cls.done = drawn(cls.made)

    def each(self):
        for map_, now in zip(self.made, self.done):
            for mark in now["on"]:
                yield map_, now, mark

    def test_the_point_of_its_country_stays_under_every_marker(self):
        """The limit: half the marker's own size. A marker for a region stands on one of its own countries."""
        for map_, _, mark in self.each():
            far = min(((mark["X"] - map_["P"][i]["x"]) ** 2 + (mark["Y"] - map_["P"][i]["y"]) ** 2) ** .5 for i in mark["of"])
            corner = (min(mark["X"], map_["w"] - mark["X"]) <= mark["s"] + .01 and
                      min(mark["Y"], map_["h"] - mark["Y"]) <= mark["s"] + .01)  # South Georgia: on the map comes first
            self.assertLessEqual(far, mark["s"] + (1 if corner else .01), (map_["w"], mark))

    def test_no_marker_covers_another(self):
        for map_, now in zip(self.made, self.done):
            if map_["w"] < 280:
                continue
            for i, a in enumerate(now["on"]):
                for b in now["on"][:i]:
                    over = a["s"] + b["s"] - max(abs(a["X"] - b["X"]), abs(a["Y"] - b["Y"]))
                    self.assertLessEqual(over, 3, (map_["w"], a, b))

    def test_every_country_stands_there_once_and_the_two_kinds_stay_apart(self):
        for map_, now in zip(self.made, self.done):
            self.assertEqual(sorted(i for mark in now["on"] for i in mark["of"]), list(range(len(map_["P"]))))
        grouped = 0
        for map_, _, mark in self.each():
            self.assertEqual({map_["P"][i]["al"] for i in mark["of"]}, {mark["al"]})
            grouped += mark["g"]
        self.assertGreater(grouped, 50)

    def test_markers_with_room_stay_as_they_are(self):
        few = cases([[("US", "al"), ("JP", "al"), ("AU", "q"), ("ZW", "q"), ("GB", "al"), ("AR", "q")]], self.WIDTHS)
        for map_, now in zip(few, drawn(few)):
            for i, mark in enumerate(now["on"]):
                self.assertEqual((mark["of"], mark["g"], mark["X"], mark["Y"]), ([i], False, map_["P"][i]["x"], map_["P"][i]["y"]))


class Stuck(unittest.TestCase):
    def test_two_that_pushing_leaves_on_top_of_each_other_are_moved_apart(self):
        """A "!" and a "?" never become one. Here one stands at the edge of a map 187 wide, the other just beside it."""
        marks = [{"x": 18.5, "y": 73.7, "s": 13, "al": False}, {"x": 10.4, "y": 68.5, "s": 15, "al": True}]
        now = drawn([{"w": 187, "h": 144, "G": [], "P": marks}])[0]["on"]
        a, b = now
        self.assertLessEqual(a["s"] + b["s"] - max(abs(a["X"] - b["X"]), abs(a["Y"] - b["Y"])), 1)
        for mark in now:
            point = marks[mark["of"][0]]
            self.assertLessEqual(((mark["X"] - point["x"]) ** 2 + (mark["Y"] - point["y"]) ** 2) ** .5, mark["s"])

    def test_a_crowd_that_two_at_a_time_cannot_untangle(self):
        """Europe on a map 148 wide (a small phone zoomed to 200%): 19 countries, x, y, half a marker, 1 for "!"."""
        crowd = ("13.1 19.3 15 1,44 37.8 15 1,42.3 64.2 15 1,25.2 16.8 15 1,39.1 18.7 15 1,31 83.9 15 1,32.3 8.1 13 0,"
                 "39.1 24.3 13 0,10.2 58.3 13 0,41.8 22.3 13 0,17.2 22.7 13 0,95.1 37.4 13 0,101 62 13 0,50.8 45 13 0,"
                 "25.2 36.3 13 0,138.6 66.3 13 0,83.1 44.7 13 0,25.5 24.6 13 0,28.8 24.2 13 0")
        marks = [{"x": float(x), "y": float(y), "s": int(s), "al": al == "1"}
                 for x, y, s, al in (one.split() for one in crowd.split(","))]
        groups = [[0, 3], [6, 10], [7, 9], [17, 18], [2, 5], [8, 14], [0, 3, 4], [11, 12, 16], [6, 7, 9, 10, 17, 18],
                  [11, 12, 15, 16], [0, 2, 3, 4, 5], [6, 7, 8, 9, 10, 14, 17, 18]]
        now = drawn([{"w": 148, "h": 115, "G": groups[:4] + [{"of": [2, 5], "at": 0}] + groups[5:], "P": marks}])[0]["on"]
        for i, a in enumerate(now):
            for b in now[:i]:
                self.assertLessEqual(a["s"] + b["s"] - max(abs(a["X"] - b["X"]), abs(a["Y"] - b["Y"])), 3, (a, b))


def crosses(line, box):
    return any(box[0] < line[0] + (line[2] - line[0]) * i / 200 < box[2]
               and box[1] < line[1] + (line[3] - line[1]) * i / 200 < box[3] for i in range(201))


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Room(unittest.TestCase):
    """Names that have no room beside their markers: room() in app.js, on made-up crowds."""
    @classmethod
    def setUpClass(cls):
        chance = random.Random(24)
        cls.made = []
        for _ in range(150):
            w, h = chance.choice((335, 390, 550)), chance.choice((230, 320))
            marks = []
            while len(marks) < chance.randint(4, 14):
                m = {"x": chance.uniform(20, w - 20), "y": chance.uniform(20, h - 20), "s": 13,
                     "w": chance.randint(40, 140), "h": 24, "at": None}
                if all(max(abs(m["x"] - o["x"]), abs(m["y"] - o["y"])) >= 27 for o in marks):
                    marks.append(m)
            cls.made.append({"w": w, "h": h, "M": marks})
        cls.done = node(ROOM, cls.made)

    def test_no_name_covers_a_name_a_marker_or_a_line(self):
        given = lines = 0
        for one, marks in zip(self.made, self.done):
            named = [(m, (m["at"]["x"], m["at"]["y"], m["at"]["x"] + m["w"], m["at"]["y"] + m["h"]))
                     for m in marks if m["at"]]
            given += len(named)
            for m, box in named:
                self.assertTrue(box[0] >= 0 and box[1] >= 0 and box[2] <= one["w"] and box[3] <= one["h"], box)
                others = [(o["x"] - o["s"], o["y"] - o["s"], o["x"] + o["s"], o["y"] + o["s"]) for o in marks]
                others += [other for o, other in named if o is not m]
                for o in others:
                    self.assertFalse(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3], (box, o))
                if m.get("line"):
                    lines += 1
                    for o in [o for o in marks if o is not m]:
                        self.assertFalse(crosses(o.get("line") or (0, 0, 0, 0), box))
                        self.assertFalse(crosses(m["line"], (o["x"] - o["s"], o["y"] - o["s"],
                                                             o["x"] + o["s"], o["y"] + o["s"])))
                    for o, other in named:  # a line stays well clear, or it reads as that name's line too
                        wider = (other[0] - 4, other[1] - 4, other[2] + 4, other[3] + 4)
                        self.assertFalse(o is not m and crosses(m["line"], wider))
        self.assertGreater(given, 900)
        self.assertGreater(lines, 0)

    def test_without_a_line_a_name_is_nearest_to_its_own_marker(self):
        def gap(m, o):
            x, y = m["at"]["x"], m["at"]["y"]
            px, py = min(max(o["x"], x), x + m["w"]), min(max(o["y"], y), y + m["h"])
            return (max(0, abs(px - o["x"]) - o["s"]) ** 2 + max(0, abs(py - o["y"]) - o["s"]) ** 2) ** .5

        for marks in self.done:
            for m in marks:
                if m["at"] and not m.get("line"):
                    self.assertTrue(all(gap(m, m) < gap(m, o) for o in marks if o is not m), m)


READS = r"""
const s=require('fs').readFileSync(process.argv[1],'utf8'),a=s.indexOf('function reads('),b=s.indexOf('/* read so */');
const make=new Function('marks',s.slice(a,b)+';return reads');
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(t=>!!make(t.marks)(t.name,t.marks[0]))))"""


def area(left, top, width, height):
    return {"left": left, "top": top, "right": left + width, "bottom": top + height}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Reads(unittest.TestCase):
    """A name without a line reads as its own marker's: reads() in app.js. The first marker is its own."""
    OWN = area(100, 100, 26, 26)
    BESIDE = area(128, 101, 60, 22)  # a name 2 pixels right of its marker

    def reads(self, name, *others):
        return node(READS, [{"name": name, "marks": [self.OWN, *others]}])[0]

    def test_alone_beside_its_marker(self):
        self.assertTrue(self.reads(self.BESIDE))
        self.assertTrue(self.reads(self.BESIDE, area(230, 100, 26, 26)))

    def test_another_marker_as_near_or_nearly_as_near(self):
        self.assertFalse(self.reads(self.BESIDE, area(140, 125, 26, 26)))  # 2 pixels under the name
        self.assertFalse(self.reads(self.BESIDE, area(140, 129, 26, 26)))  # 6 under: not clearly farther
        self.assertFalse(self.reads(self.BESIDE, area(188, 100, 26, 26)))  # touching its end
        self.assertTrue(self.reads(self.BESIDE, area(140, 131, 26, 26)))  # 8 under

    def test_corner_to_corner_loses_to_a_marker_the_name_is_lined_up_with(self):
        corner = area(20, 128, 78, 22)  # below and left of its marker, touching only at the corner
        self.assertTrue(self.reads(corner))
        self.assertFalse(self.reads(corner, area(46, 89, 26, 26)))  # squarely over the name, 13 pixels up
        self.assertTrue(self.reads(corner, area(46, 82, 26, 26)))  # 20 up: far enough

    def test_far_from_its_marker_needs_a_line_even_with_nothing_near(self):
        self.assertTrue(self.reads(area(100, 136, 60, 22)))  # 10 under
        self.assertFalse(self.reads(area(100, 150, 60, 22)))  # 24 under

    def test_every_name_is_asked_after_the_markers_have_settled(self):
        with open(os.path.join(render.WEB, "app.js"), encoding="utf-8") as f:
            script = f.read()
        part = script[script.index("if(next)return spread(m,next,at);"):script.index("labels();var was")]
        self.assertIn("strict=true;", part)  # asked only now: which markers merge is decided as before
        self.assertIn("(!strict||reads(r,own))", script)


class Lists(unittest.TestCase):
    def test_every_country_has_a_region(self):
        without = {c for c in worldmap.POINTS["countries"] if c not in worldmap.AREAS}
        self.assertLessEqual(without, {"AQ", "HM", "RU", "TF"})

    def test_a_region_lists_each_country_and_its_entries(self):
        data = places(*EUROPE)
        made = render.page(data)
        tags = Tags(made)
        self.assertIn('aria-label="Europe: 7 reported. Opens a list by country."', made)
        self.assertIn("<b>Europe: 7</b>", made)
        said = made[made.index('id="map-al-europe"'):]
        said = said[:said.index("</section>")]
        self.assertEqual([text(x) for x in re.findall("<strong>(.*?)</strong>", said)], sorted(EUROPE))
        for number in range(1, 8):
            self.assertIn("Madeup %d hit by a cyberattack" % number, said)  # its headline, never "Internet outage in …"
        self.assertLessEqual({h[1:] for h in tags.hrefs if h.startswith("#") and h != "#"} | set(tags.opens), set(tags.ids))
        self.assertEqual(len(tags.ids), len(set(tags.ids)))

    def test_two_attacks_in_one_country_count_as_two(self):
        made = render.page(places("Belgium", "Belgium", "Luxembourg"))
        self.assertIn("<b>Western Europe: 3</b>", made)

    def test_reported_and_measured_have_a_number_each(self):
        made = render.page(data_with(*[entry(i, place=c) for i, c in enumerate(EUROPE, 1)], data=everything()))
        kinds = {number: kind for kind, number in re.findall('class="pin (al|up|q)" id="(pin[0-9]+)"', made)}
        groups = re.findall('class="pin (al|up|q) many"[^>]*data-of="([^"]+)"', made)
        self.assertTrue(groups)
        for kind, members in groups:
            self.assertEqual({kinds[number] for number in members.split()}, {kind})
        self.assertNotEqual(words.T["map.many.al"], words.T["map.many.q"])

    def test_hostile_text_stays_text(self):
        data = places("Belgium", "Luxembourg", "Spain")
        for ev in data["big"]["events"]:
            ev.update(title=BAD, publisher=BAD)
        made = render.page(data)
        self.assertIn("map-al-europe", made)
        self.assertNotIn(BAD, made)
        self.assertFalse({a for a in Tags(made).attributes if a.startswith("on")})

    def test_without_the_script_the_map_is_as_before_and_on_paper_the_countries_are_named(self):
        with open(os.path.join(render.WEB, "style.css"), encoding="utf-8") as f:
            style = f.read()
        self.assertRegex(style, r"\.pin\.in,\.pin\.many:not\(\.on\),\.names,html:not\(\.js\) \.panel\.many\{display:none\}")
        self.assertRegex(style, r"@media print\{\.names\.on\{display:block")
        made = render.page(places(*EUROPE))
        self.assertEqual(set(re.findall('<a class="pin [a-z]+ many([^"]*)"', made)), {""})  # none is "on" by itself
        names = html.unescape(text(re.search('<p class="names" data-for="map-al-europe">(.*?)</p>', made).group(1)))
        self.assertEqual(names, "Europe: 7 reported: " + ", ".join(sorted(EUROPE)[:-1]) + " and United Kingdom.")

    def test_a_name_with_no_room_on_the_map_stands_under_it(self):
        made = render.page(places(*EUROPE))
        self.assertEqual(re.findall(r'<p class="noroom"[^>]*>(.*?)</p>', made), [""])  # nothing there without the script
        self.assertIn('hidden="hidden" data-say="%s"' % words.T["map.noroom"], made)
        with open(os.path.join(render.WEB, "app.js"), encoding="utf-8") as f:
            script = f.read()
        part = script[script.index("/* what still has no name"):script.index("labels();var was")]
        self.assertIn("querySelector('i').cloneNode(true)", part)  # with its sign, not by colour alone
        self.assertIn("u.textContent=x.querySelector('b').textContent", part)  # the name is text, never code
        self.assertIn("a.dataset.open=x.dataset.open", part)  # it opens what the marker opens
        self.assertNotIn("innerHTML", part)

    def test_a_country_that_stands_for_itself_is_not_named_twice(self):
        made = render.page(places("United States", "Belgium", "Spain", data=state("index")))
        self.assertIn('id="map-al-united-states"', made)
        self.assertNotIn('data-for="map-al-united-states"', made)
        for what, names in re.findall('<p class="names"[^>]*><strong>(.*?): [^<]*</strong>: (.*?)</p>', made):
            self.assertNotEqual(what, names.strip("."))
        self.assertIn('data-for="map-al-europe"', made)

    def test_one_place_needs_no_list(self):
        self.assertNotIn(" many", re.sub("many [a-z]", "", page(entry(place="Belgium"))))


if __name__ == "__main__":
    unittest.main()
