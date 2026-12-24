"""The frozen rule for GDELT's titles, and reading them from a file that is already there. It is not connected."""
import hashlib
import io
import os
import pathlib
import time
import unittest
import zipfile

import helpers  # noqa: F401  (puts the package on the path)
from world_events import big
from world_events.big import gdelt, rule_gdelt as rule
from world_events.sources import SourceError

ROOT = pathlib.Path(big.__file__).parent


def row(outlet, title, day="2026-12-01", hour="10", n=[0]):
    n[0] += 1
    return {"o": outlet, "d": day, "t": day.replace("-", "") + hour + "0000", "h": title,
            "u": "https://%s/%d" % (outlet, n[0])}


def line(title, url="https://a.example/1", outlet="a.example", kind="1", when="20261201100000"):
    c = [""] * 27
    c[1], c[2], c[3], c[4], c[26] = when, kind, outlet, url, "<PAGE_TITLE>%s</PAGE_TITLE>" % title
    return "\t".join(c)


def packed(*lines):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("x.csv", "\n".join(lines))
    return out.getvalue()


OWN = [("one.example", "Hackers shut down Transnet port terminals across South Africa"),
       ("two.example", "Government ports agency Transnet confirms cyberattack, port terminals at a standstill"),
       ("three.example", "Port terminals closed after Transnet government systems hacked"),
       ("four.example", "Cyberattack on Transnet: what happened at the port on Monday")]


class Rule(unittest.TestCase):
    def test_it_is_still_the_frozen_one(self):
        for name, sha in (("rule_gdelt.py", "30cb4d5031a4cc19a54fa45e2893c667d65a0a1fb60247043d35935f0957bfd5"),
                          ("../data/big_words.txt", "baf2b8032358fb555c084fe453a138d5750a43593be394b5c504e29b81e38b01")):
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), sha, name)

    def test_outlets_with_their_own_headline_make_an_event(self):
        found = rule.find([row(o, h) for o, h in OWN], areas=("cyber",))
        self.assertEqual([(e["area"], e["day"], e["n"]) for e in found], [("cyber", "2026-12-01", 4)])

    def test_one_agency_story_copied_fifty_times_does_not(self):
        copies = [row("paper%d.example" % i, OWN[0][1] + (" | Paper %d" % i if i % 2 else "")) for i in range(50)]
        self.assertEqual(rule.find(copies, areas=("cyber",)), [])

    def test_one_outlet_with_many_headlines_does_not(self):
        self.assertEqual(rule.find([row("one.example", h) for _, h in OWN], areas=("cyber",)), [])


class File(unittest.TestCase):
    def test_only_titles_about_attacks_and_only_safe_links(self):
        rows = gdelt.titles(packed(line("City hall hacked &amp; closed"), line("Bake sale on Sunday"),
                                   line("Bank hacked", url="javascript:alert(1)"), line("Bank hacked", kind="2"),
                                   line("Bank hacked", when="2026"), "short\tline"))
        self.assertEqual([(r["o"], r["d"], r["h"]) for r in rows], [("a.example", "2026-12-01", "City hall hacked & closed")])

    def test_bad_files_are_refused(self):
        for body in (b"", b"not a zip", packed(line("Bank hacked"))[:-30]):
            with self.assertRaises(SourceError):
                gdelt.titles(body)

    def test_a_title_field_full_of_open_tags_is_quick(self):
        began = time.monotonic()
        gdelt.titles(packed(line("<PAGE_TITLE>" * 200000)))
        self.assertLess(time.monotonic() - began, 5)

    def test_the_number_of_rows_is_bounded(self):
        self.assertEqual(len(gdelt.titles(packed(*[line("Bank hacked")] * (gdelt.MAX_ROWS + 5)))), gdelt.MAX_ROWS)


class NotConnected(unittest.TestCase):
    def test_nothing_uses_it_yet(self):
        self.assertIs(big.ON, False)
        self.assertNotEqual(big.RULE, "rule_gdelt")


if __name__ == "__main__":
    unittest.main()
