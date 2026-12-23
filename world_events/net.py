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
SECRET_HEADERS = ("authorization", "x-api-key")


class FetchError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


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
                raise FetchError("took longer than %d seconds" % timeout)
            chunks.append(chunk)
        # read1 ends quietly on a cut connection; a declared length exposes it.
        if resp.length:
            raise http.client.IncompleteRead(b"")
        body = b"".join(chunks)
        if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
            body = _gunzip(body, max_bytes * 8)
        return resp.status, body


def fetch(url, headers=None, max_bytes=MAX_BYTES, timeout=TIMEOUT, retries=1, pause=2.0):
    """Return (status, body) for a 2xx answer, else raise FetchError."""
    host = urllib.parse.urlsplit(url).netloc
    for attempt in range(retries + 1):
        try:
            return _once(url, headers or {}, max_bytes, timeout)
        except urllib.error.HTTPError as exc:
            error, retry = FetchError("%s answered %d" % (host, exc.code), exc.code), exc.code >= 500
        except FetchError as exc:
            error, retry = FetchError("%s: %s" % (host, exc), exc.status), False
        except (socket.timeout, TimeoutError):
            error, retry = FetchError("%s timed out" % host), True
        except (OSError, http.client.HTTPException, zlib.error, ValueError) as exc:
            reason = getattr(exc, "reason", None)
            kind = type(reason if isinstance(reason, BaseException) else exc).__name__
            error, retry = FetchError("%s: connection failed (%s)" % (host, kind)), True
        if not retry or attempt == retries:
            raise error
        time.sleep(pause)
