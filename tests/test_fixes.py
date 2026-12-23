"""One test for each fault found in the two reviews of 2026-12-23. Made-up data only; each fails without its fix."""
import copy
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unittest

from helpers import HERE, NOW, Internet, alert, at, body, feed, fixture_cloudflare, read, run
from test_page import part, row, state, strip, text
from test_policy import Folder
from world_events import pipeline, render, state as memory
from world_events.util import iso

ROOT = os.path.join(HERE, "..")
KEYS = {"CLOUDFLARE_API_TOKEN": "x", "CONGRESS_API_KEY": "y"}


class Orders(Folder):
    def test_ordinary_orders_left_off_are_not_denied(self):
        internet = Internet()
        order = internet.fedreg["results"][0]
        internet.fedreg = {"results": [dict(order, title="Closing of Federal Offices on December 24, 2026",
                                            subtype="Executive Order", publication_date="2026-12-22")]}
        data = run(self.folder, internet)
        self.assertEqual([e for e in data["events"] if e["kind"] == "presidential"], [])
        page = read(self.folder, "index.html")
        self.assertIn("No new security orders", row(page, "washington"))
        self.assertNotIn("No new orders", text(page))

if __name__ == "__main__":
    unittest.main()
