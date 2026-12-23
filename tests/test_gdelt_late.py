"""A news file that is listed before it can be fetched, against a stand-in server on this machine."""
import http.server
import threading
import unittest

from helpers import Ctx, at, fixture, gkg_zip
from world_events import net
from world_events.sources import SourceError, gdelt


class Stand(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.rsplit("/", 1)[-1]
        self.server.asked.append(name)
        self.server.paths.append(self.path)
        if name == "lastupdate.txt":
            code, body = 200, ("1 x http://data.gdeltproject.org/gdeltv2/%s.gkg.csv.zip\n" % self.server.listed).encode()
        elif name[:14] in self.server.there:
            code, body = 200, gkg_zip(fixture("gdelt_rows.json"))
        else:
            code, body = self.server.refusal, b""
        self.send_response(code)
        if code == 404:
            self.send_header("Age", "312")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Late(unittest.TestCase):
    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stand)
        self.server.asked, self.server.there, self.server.refusal = [], set(), 404
        self.server.paths = []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        # The fetcher takes https only; the stand-in speaks plain http, so only the scheme check is stepped round.
        opener = net._opener
        stand = "http://127.0.0.1:%d/" % self.server.server_port

        class Local:
            def open(self, req, timeout):
                url = req.full_url.replace(gdelt.FILES, stand + "files/").replace(gdelt.BASE, stand)
                return opener.open(url, timeout=timeout)

        net._opener = Local()
        self.addCleanup(setattr, net, "_opener", opener)

    def read(self, listed, there, previous, now="2026-12-23T17:00:00Z"):
        self.server.listed, self.server.asked[:] = listed, []
        self.server.there = {"20261223" + t for t in there.split()}
        return gdelt.collect(Ctx(net.fetch, at(now)), previous)

    def files(self):
        return [n[8:12] for n in self.server.asked if n.endswith(".zip")]

    def test_files_come_from_the_direct_address_and_the_list_does_not(self):
        self.read("20261223170000", "161500 163000 164500 170000", {})
        self.assertEqual([p.startswith("/files/") for p in self.server.paths], [False, True, True, True, True])
        self.assertTrue(gdelt.FILES.startswith("https://storage.googleapis.com/data.gdeltproject.org/"))

    def test_the_earlier_file_is_used_and_the_missed_one_comes_next_run(self):
        first = self.read("20261223170000", "161500 163000 164500", {})
        self.assertEqual((self.files(), first["through"]), (["1615", "1630", "1645", "1700"], "2026-12-23T16:45:00Z"))
        self.assertNotIn("problem", first)
        self.assertEqual(first["newest"], "2026-12-23T16:45:00Z")
        self.assertIn("newest used 12-23 16:45Z", first["detail"])
        self.assertIn("(404) 12-23 17:00Z (that answer was 312 s old)", first["detail"])
        second = self.read("20261223171500", "170000 171500", first)
        self.assertEqual((self.files(), second["through"]), (["1700", "1715"], "2026-12-23T17:15:00Z"))

    def test_only_the_new_file_missing_is_not_a_fault_and_asks_once(self):
        first = self.read("20261223164500", "160000 161500 163000 164500", {})
        for listed in ("20261223170000", "20261223171500"):  # one step behind, then two
            again = self.read(listed, "", first)
            self.assertNotIn("problem", again)
            self.assertEqual(again["newest"], "2026-12-23T16:45:00Z")
            self.assertEqual(self.files().count("1700"), 1)
            self.assertNotIn("1645", self.files())

    def test_down_when_the_listed_file_and_two_before_it_cannot_be_had(self):
        first = self.read("20261223164500", "160000 161500 163000 164500", {})
        with self.assertRaisesRegex(SourceError, "answered 404.*17:30Z"):
            self.read("20261223173000", "", first, "2026-12-23T17:30:00Z")
        with self.assertRaises(SourceError):
            self.read("20261223170000", "", {})

    def test_another_kind_of_failure_is_still_one(self):
        first = self.read("20261223164500", "160000 161500 163000 164500", {})
        self.server.refusal = 403
        with self.assertRaisesRegex(SourceError, "403"):
            self.read("20261223170000", "", first)


if __name__ == "__main__":
    unittest.main()
