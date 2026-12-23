"""One adapter per source, one file each. To add a source: write the file and list it here.

An adapter has:
  NAME, LABEL, HOME, STALE_HOURS, KIND ("outage" or "news")
  enabled(env)               is it switched on
  collect(ctx, previous)     -> {"records": [...], "newest": iso or None, ...}
  clean(data)                re-check data read back from a saved state
It raises SourceError when the answer is empty or not the expected shape.
"""


class SourceError(Exception):
    pass


from . import cloudflare, gdelt, ioda, netblocks  # noqa: E402

ALL = (cloudflare, netblocks, ioda, gdelt)
