"""Fetching with limits: https only, a size cap, a deadline and one retry.

Keys travel only in request headers, never in an address. Error messages hold
the host and the kind of failure, never a header.
"""
import http.client
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

USER_AGENT = "world-events/1.0"
TIMEOUT = 30
MAX_BYTES = 12 * 1024 * 1024
UNPACKED = 16 * 1024 * 1024  # the largest real answer of 2026-12-24 was 2 MB
SECRET_HEADERS = ("authorization", "x-api-key")


class FetchError(Exception):
    def __init__(self, message, status=None, timed_out=False, age=None):
        super().__init__(message)
        self.status, self.timed_out = status, timed_out
        self.age = age  # seconds a cache had already held a refusal, when it says


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse non-https redirects and never pass a key to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise FetchError("redirect to a non-https address refused", code)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            for store in (new.headers, new.unredirected_hdrs):
                for name in list(store):
                    if name.lower() in SECRET_HEADERS:
                        del store[name]
        return new


_opener = urllib.request.build_opener(_SafeRedirect)


def _gunzip(data, cap):
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = d.decompress(data, cap + 1)
    if len(out) > cap:
        raise FetchError("answer too large after unzipping")
    if not d.eof:
        raise FetchError("compressed answer is incomplete")
    return out


def _once(url, headers, max_bytes, timeout):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise FetchError("only https addresses are fetched")
    req = urllib.request.Request(url, headers=dict({"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}, **headers))
    deadline = time.monotonic() + timeout
    with _opener.open(req, timeout=timeout) as resp:
        chunks, size = [], 0
        while True:
            chunk = resp.read1(65536)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise FetchError("answer too large")
            if time.monotonic() > deadline:
                raise FetchError("took longer than %d seconds" % timeout, timed_out=True)
            chunks.append(chunk)
        # read1 ends quietly on a cut connection; a declared length exposes it.
        if resp.length:
            raise http.client.IncompleteRead(b"")
        body = b"".join(chunks)
        if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
            body = _gunzip(body, min(max_bytes * 8, max(max_bytes * 2, UNPACKED)))
        return resp.status, body


def fetch(url, headers=None, max_bytes=MAX_BYTES, timeout=TIMEOUT, retries=1, pause=2.0, deadline=None):
    """Return (status, body) for a 2xx answer, else raise FetchError.

    deadline is a time.monotonic() value that no attempt or retry goes past.
    """
    host = urllib.parse.urlsplit(url).netloc
    for attempt in range(retries + 1):
        limit = timeout if deadline is None else max(min(timeout, deadline - time.monotonic()), 0.1)
        try:
            return _once(url, headers or {}, max_bytes, limit)
        except urllib.error.HTTPError as exc:
            held = str((exc.headers or {}).get("Age") or "")
            error, retry = FetchError("%s answered %d" % (host, exc.code), exc.code,
                                      age=int(held) if held.isdigit() and len(held) < 7 else None), exc.code >= 500
            if exc.fp is not None:  # Python 3.9 cannot close an answer with no body
                exc.close()
        except FetchError as exc:
            error, retry = FetchError("%s: %s" % (host, exc), exc.status, exc.timed_out), False
        except (socket.timeout, TimeoutError):
            error, retry = FetchError("%s timed out" % host, timed_out=True), True
        except (OSError, http.client.HTTPException, zlib.error, ValueError) as exc:
            reason = getattr(exc, "reason", None)
            kind = type(reason if isinstance(reason, BaseException) else exc).__name__
            late = isinstance(reason, (socket.timeout, TimeoutError))
            error, retry = FetchError("%s: connection failed (%s)" % (host, kind), timed_out=late), True
        if not retry or attempt == retries or (deadline is not None and time.monotonic() + pause >= deadline):
            raise error
        time.sleep(pause)
