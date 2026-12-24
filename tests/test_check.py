"""What the independent check of 2026-12-24 found, one class a fault. Made-up data only; each fails without its fix."""
import datetime as dt
import gzip
import io
import json
import os
import unittest
from unittest import mock

from helpers import HERE, NOW as NOW_TEXT
from world_events import net, pipeline, state as memory
from world_events.facts import bills
from world_events.sources import SourceError, advisories
from world_events.util import clean, iso, parse_time

NOW = parse_time(NOW_TEXT)


class TestStep(unittest.TestCase):
    """The nudge starts nearly every run by hand (36 of the 37 in GitHub's list), so "by hand only" did not keep the tests off the page."""

    def setUp(self):
        with open(os.path.join(HERE, "..", ".github", "workflows", "publish.yml"), encoding="utf-8") as f:
            self.text = f.read()

    def test_a_run_can_ask_for_no_tests(self):
        step = self.text.split("- name: Test\n")[1].split("- name:")[0]
        self.assertIn("if: github.event_name == 'workflow_dispatch' && inputs.test\n", step)

    def test_a_person_gets_them_without_asking(self):
        asked = self.text.split("workflow_dispatch:\n")[1].split("  schedule:")[0]
        self.assertRegex(asked, r"inputs:\n +test:\n")
        self.assertIn("type: boolean", asked)
        self.assertIn("default: true", asked)


class Unpacking(unittest.TestCase):
    def answer(self, size, **k):
        body = gzip.compress(b"a" * size)

        class Reply(io.BytesIO):
            length, status, headers = None, 200, {"Content-Encoding": "gzip"}
        with mock.patch.object(net._opener, "open", lambda *a, **kw: Reply(body)):
            return len(net.fetch("https://a.example.org/x", retries=0, **k)[1])

    def test_a_small_file_cannot_become_a_huge_one(self):
        with self.assertRaises(net.FetchError):
            self.answer(50 * 1024 * 1024)
        with self.assertRaises(net.FetchError):
            self.answer(17 * 1024 * 1024, max_bytes=2 * 1024 * 1024)

    def test_ten_times_today_s_largest_still_fits(self):
        self.assertEqual(self.answer(20 * 1024 * 1024), 20 * 1024 * 1024)
        self.assertEqual(self.answer(15 * 1024 * 1024, max_bytes=2 * 1024 * 1024), 15 * 1024 * 1024)


class BillFile(unittest.TestCase):
    TEXT = ('<?xml version="1.0" encoding="%s"?><!DOCTYPE billStatus [<!ENTITY a "Read">]><billStatus><bill><type>HR</type>'
            '<number>1</number><title>&a;</title></bill></billStatus>')

    def test_a_document_type_is_refused_in_every_encoding(self):
        for name in ("utf-8", "utf-16", "utf-16-le", "utf-16-be"):
            with self.assertRaisesRegex(SourceError, "document type|readable"):
                bills.read((self.TEXT % name[:6]).encode(name), 119, "hr", "1")

    def test_damaged_xml_is_a_source_error(self):
        for body in (b"", b"<billStatus><bill>", b"\xff\xfe\x00"):
            with self.assertRaises(SourceError):
                bills.read(body, 119, "hr", "1")


class Memory(unittest.TestCase):
    """The file is dropped whole, history and all, when it passes MAX_STATE; so it is trimmed long before."""

    def full(self):
        saved = memory.empty()
        saved["saved_at"] = iso(NOW)
        line = ["2026-01-01", "Cannot tell", 3, "\u6c34" * 80]
        for n in range(10000):
            saved["guesses"]["k%05d" % n] = {"n": "\u6c34" * 90, "v": "1", "l": line,
                                             "f": ["20%02d-01-01" % (26 + n // 1000)] + line[1:]}
        for n in range(20):  # the oldest of all, but with an outcome
            saved["guesses"]["k%05d" % n]["o"] = {"who": "x", "date": "2026-02-01", "link": "https://a.example.org/",
                                                  "quote": "q", "says": "other"}
        for n in range(3000):
            saved["filter_log"]["r%d" % n] = {"last_seen": iso(NOW + dt.timedelta(minutes=n)), "why": "w" * 300}
        return saved

    def test_it_never_grows_past_what_is_read_back(self):
        saved = self.full()
        self.assertGreater(len(json.dumps(saved, ensure_ascii=False).encode()), memory.MAX_STATE)
        self.assertLessEqual(len(pipeline._pack(saved).encode()), memory.MAX_STATE // 2)
        self.assertTrue(all("k%05d" % n in saved["guesses"] for n in range(20)))
        self.assertIn("k09999", saved["guesses"])
        self.assertGreater(len(saved["guesses"]), 2000)

    def test_an_ordinary_one_is_left_alone(self):
        saved = memory.empty()
        saved["filter_log"]["r"] = {"last_seen": iso(NOW)}
        saved["guesses"]["k"] = {"n": "x", "v": "1", "f": ["2026-01-01", "Cannot tell", 3, "x"]}
        self.assertEqual(json.loads(pipeline._pack(saved)), saved)


class TravelLevels(unittest.TestCase):
    def test_up_down_and_up_again_on_one_day_are_three_alerts(self):
        def change(old, level, hour):
            return {"name": "Peru", "level": level, "old": old, "day": "2026-12-23", "link": "https://travel.state.gov/peru",
                    "noticed": "2026-12-23T%02d:00:00Z" % hour, "after": "2026-12-23T%02d:00:00Z" % (hour - 1), "reason": None}
        found = advisories.events({"records": [change(2, 3, 9), change(3, 2, 12), change(2, 3, 15)]}, NOW)
        self.assertEqual([e["id"] for e in found],
                         ["advisory:peru:2026-12-23:3", "advisory:peru:2026-12-23:2", "advisory:peru:2026-12-23:3:2"])


class PiledAccents(unittest.TestCase):
    def test_a_pile_is_cut_and_real_writing_is_not(self):
        self.assertEqual(clean("Kyiv" + "\u0301" * 200 + " dark"), "Kyiv" + "\u0301" * 4 + " dark")
        self.assertEqual(clean("a" + "\u20dd" * 9 + "\u0489" * 9), "a" + "\u20dd" * 4)
        for text in ("\u05d1\u05bc\u05b0\u05e8\u05b5\u05d0\u05e9\u05c1\u05b4\u0596\u05d9\u05ea", "\u0e17\u0e35\u0e48\u0e19\u0e35\u0e48", "\u0928\u094d\u0926\u0940", "Vie\u0302\u0323t"):
            self.assertEqual(clean(text), text)


if __name__ == "__main__":
    unittest.main()
