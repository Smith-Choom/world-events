"""What the independent check of 2026-12-24 found, one class a fault. Made-up data only; each fails without its fix."""
import datetime as dt
import gzip
import io
import json
import os
import re
import unittest
from unittest import mock

from helpers import HERE, NOW
from world_events import filterlog, guess, net, pipeline, state as memory
from world_events.facts import bills
from world_events.sources import SourceError, advisories
from world_events.util import clean, iso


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


if __name__ == "__main__":
    unittest.main()
