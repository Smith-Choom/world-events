"""Titles for rule_gdelt out of a GKG file that sources/gdelt.py has already downloaded. Nothing is fetched here.

Not connected yet: whether large events come from GDELT is still to be decided.
"""
import html
import io
import re
import zipfile
import zlib

from . import rule_v1, rule_v2
from ..sources import SourceError
from ..sources.gdelt import MAX_UNZIPPED, _page_title
from ..util import clean, safe_url

MAX_ROWS = 2000        # per file; the most kept from one of 3,400 real files is far below
_ANY = re.compile("|".join((rule_v2.WORDS.pattern, rule_v1.HOLE.pattern, rule_v1.MIL.pattern,
                            r"\bcyber\w*|\bships?\b|\bvessels?\b")), re.I)


def titles(body):
    """[{o, d, t, h, u}] for the titles that speak of an attack. SourceError when the file cannot be read."""
    rows = []
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            info = z.infolist()[0]
            if info.file_size > MAX_UNZIPPED:
                raise SourceError("file too large")
            with z.open(info) as member:
                for line in io.TextIOWrapper(member, encoding="utf-8", errors="replace", newline="\n"):
                    c = line.rstrip("\n").split("\t")
                    if len(c) < 27 or c[2] != "1" or not re.fullmatch(r"\d{14}", c[1], re.A):
                        continue
                    title = clean(html.unescape(_page_title(c[26])), 300)
                    if not title or not _ANY.search(title):
                        continue
                    url, outlet = safe_url(c[4], allow_http=True), clean(c[3], 60)
                    if url and outlet and len(rows) < MAX_ROWS:
                        rows.append({"o": outlet, "d": "%s-%s-%s" % (c[1][:4], c[1][4:6], c[1][6:8]),
                                     "t": c[1], "h": title, "u": url})
    except SourceError:
        raise
    except (zipfile.BadZipFile, zlib.error, IndexError, OSError, EOFError, ValueError, NotImplementedError, RuntimeError):
        raise SourceError("file is not a readable zip")
    return rows
