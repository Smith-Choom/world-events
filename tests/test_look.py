"""The look: colors that can be read, one font of our own with its licence, and nothing from another address."""
import os
import re
import tempfile
import unittest

from test_page import state
from world_events import render, words

WEB = render.WEB


def read(name):
    with open(os.path.join(WEB, name), encoding="utf-8") as f:
        return f.read()


def light(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    parts = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in parts]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(a, b):
    a, b = sorted((light(a), light(b)))
    return (b + .05) / (a + .05)


def colors(start):
    line = next(x for x in read("style.css").split("\n") if x.startswith(start))
    return {k: "#" + "".join(c * 2 for c in v) if len(v) == 3 else "#" + v
            for k, v in re.findall(r"--([a-z]+):#([0-9a-f]+)", line)}


class LookTest(unittest.TestCase):
    def test_every_color_pair_can_be_read(self):
        day, print_ = colors(":root{"), colors("@media print{:root:root")
        for name, c in (("light", day), ("dark", colors(":root[data-theme=dark]")), ("print", {**day, **print_})):
            water = [k for k in ("sea", "land", "shoal", "shelf", "dot") if k in c]
            for text, grounds, least in ((("ink", "soft"), ("bg", "panel", "note"), 7), (("link", "calm"), ("bg", "panel"), 7),
                                         (("ink",), water, 7), (("pinink",), ("pin",), 7), (("warnink",), ("warnbg",), 7),
                                         (("pin",), ("sea", "land"), 3), (("ctl",), ("bg", "panel", "note"), 3),
                                         (("focus",), ("bg", "panel", "sea", "land"), 3)):
                for a in text:
                    for b in grounds:
                        with self.subTest(colors=name, text=a, on=b):
                            self.assertGreaterEqual(contrast(c[a], c[b]), least)

    def test_dark_is_the_same_by_device_and_by_choice(self):
        self.assertEqual(colors("@media(prefers-color-scheme:dark)"), colors(":root[data-theme=dark]"))

    def test_nothing_comes_from_another_address(self):
        css = read("style.css")
        self.assertEqual(set(re.findall(r"url\(([^)]*)\)", css)), {"lettering.woff2"})
        self.assertNotRegex(css, r"@import|https?://[a-z]")
        for name in ("template.html", "how.html"):
            page = read(name)
            self.assertIn("default-src 'none'", page)
            self.assertEqual(re.findall(r"font-src ([^;\"]*)", page), ["'self'"])
            self.assertEqual(set(re.findall(r'<(?:link|script)[^>]*(?:href|src)="([^"]*)"', page)), {"style.css?v=$style_v", "app.js?v=$app_v"})

    def test_no_line_of_the_title_block_reaches_into_its_frame(self):
        css = read("style.css")
        rem = lambda pattern: float(re.search(pattern, css).group(1))
        narrow = rem(r"@container \(max-width:([\d.]+)rem\)\{\.upd\{margin-right:\.21rem\}\.disp\{max-width:none")
        # the date and the button stop fitting side by side here: from there on each keeps clear of both sides
        beside = rem(r"\.upd\{order:0;flex:1 1 ([\d.]+)rem") + rem(r"\(max-width:22rem\)\{\.disp\{max-width:([\d.]+)rem") + 2 * .21 + 2 * .12
        self.assertGreaterEqual(narrow, beside)
        # and where a single word is wider than the block, the words shrink with it
        self.assertRegex(css, r"@container \(max-width:9rem\)\{\.name\{font-size:min\(1\.7rem,22cqi\)")
        self.assertRegex(css, r"@container \(max-width:7\.1rem\)\{\.upd,\.disp\{font-size:clamp\(20px,12cqi,1rem\)")

    def test_the_way_back_is_short_on_a_very_small_screen_and_named_in_full(self):
        buttons = re.findall(r'<button type="button" class="close" aria-label="Back to the overview">(.*?)</button>',
                             read("template.html"))
        self.assertEqual(buttons, ["Back<span> to the overview</span>"] * 2)
        rule = re.search(r"@media\(max-width:14em\)\{\.close span\{([^}]*)\}", read("style.css")).group(1)
        self.assertEqual(rule, "display:none")  # the button's label still says it in full

    def test_the_font_is_small_and_travels_with_its_licence(self):
        with open(os.path.join(WEB, "lettering.woff2"), "rb") as f:
            font = f.read()
        self.assertEqual(font[:4], b"wOF2")
        self.assertLess(len(font), 110000)
        licence = read("lettering-license.txt")
        self.assertTrue(licence.startswith("Copyright "))
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", licence)
        self.assertNotIn("Reserved Font Name", licence.split("-----")[0])  # we cut it down, so the name must be free
        with tempfile.TemporaryDirectory() as folder:
            render.write(folder, {"built_at": "2026-12-24T12:00:00Z", "page_stale_hours": 2, "sources": [], "events": [],
                                  "signals": [], "long_running": [], "military": [], "notices": [], "advisories": {}})
            for name in ("lettering.woff2", "lettering-license.txt"):
                self.assertTrue(os.path.exists(os.path.join(folder, name)), name)

    def test_the_page_looks_right_before_the_font_is_there(self):
        faces = re.findall(r"@font-face\{([^}]*)\}", read("style.css"))
        own = [x for x in faces if "url(" in x]
        self.assertEqual(len(own), 1)
        self.assertIn("font-display:swap", own[0])
        spare = [x for x in faces if "url(" not in x]
        self.assertTrue(spare)
        for face in spare:
            self.assertIn("local(", face)
            self.assertIn("size-adjust:", face)


class Paper(unittest.TestCase):
    def test_a_whole_topic_prints_short_and_says_so(self):
        style = render._read("style.css")
        paper = style[style.index("/* a whole topic on paper"):]
        self.assertRegex(paper, r"\.onpaper\{display:none\}\n@media print")  # never on the screen
        self.assertIn(".panel:not(.solo) .guess .det", paper)  # one entry alone still prints its reasons
        self.assertIn("grid-template-columns:9.5rem minmax(0,1fr)", paper)
        data = state("index")
        dip = data["signals"][0]
        data["guesses"] = {dip["id"]: {"kind": "dip", "rule": 8, "tag": "", "step": "Cannot tell", "words": ""}}
        made = render.page(data)
        note = '<p class="soft onpaper">%s</p>' % words.T["print.short"]
        self.assertIn(words.T["guess.why"], words.T["print.short"])
        self.assertEqual(made.count(note), 1)  # only where a guess is left without its reasons
        self.assertIn(note, made[made.index('id="dips"'):])

    def test_the_cyber_topic_says_that_its_list_is_not_printed(self):
        style = render._read("style.css")
        self.assertIn("#cyber:not(.solo) .all>:is(.lst,.soft,.more){display:none}", style)
        made = render.page(state("index"))
        said = re.findall(r'<p class="onpaper">([^<]*)</p>', made)  # not "soft": those go with the list
        self.assertEqual(len(said), 1)
        self.assertRegex(said[0], "^" + re.escape(words.T["print.list"]).replace(re.escape("{n}"), r"\d+") + "$")
        self.assertGreater(made.index('<p class="onpaper">'), made.index('id="cyber-all"'))
        self.assertLess(made.index('<p class="onpaper">'), made.index("CISA’s full list"))

    def test_how_to_read_keeps_its_text_off_the_frame(self):
        css = render._read("style.css")
        self.assertRegex(css, r"\.how main\{zoom:\.8;padding:\.4rem 1\.2rem")
        # Large and Largest are set smaller on paper than on the screen, but never smaller than Normal is there
        root = [float(re.search(r"html%s\{font-size:([\d.]+)%%" % size, css).group(1)) for size in ("", r'\[data-size="2"\]', r'\[data-size="3"\]')]
        zoom = [.8] + [float(re.search(r'html\[data-size="%d"\] \.how main\{zoom:([\d.]+)' % n, css).group(1)) for n in (2, 3)]
        paper = [r * z for r, z in zip(root, zoom)]
        self.assertEqual(paper, sorted(paper))


if __name__ == "__main__":
    unittest.main()
