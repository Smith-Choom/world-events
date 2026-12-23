"""One adapter per source, one file each. To add a source: write the file and list it here.

An adapter has:
  NAME, LABEL, HOME, STALE_HOURS
  KIND                       "outage", "news" (for matching), "policy", "military" or "statement"
  SIDE                       statement sources only: "government" or "company"
  events(data, now)          policy sources only: their alerts
  note(data, now)            optional: a sentence shown beside the source
  enabled(env)               is it switched on
  collect(ctx, previous)     -> {"records": [...], "newest": iso or None, ...}
                             "problem": a sentence, when only part could be read
  clean(data)                re-check data read back from a saved state
It raises SourceError when the answer is empty or not the expected shape.
"""


class SourceError(Exception):
    pass


from . import (advisories, airforce, cisa, cisaadv, cloudflare, congress, doj, eset, fedreg, gdelt, google,  # noqa: E402
               ioda, microsoft, navy, netblocks, ukgov, usni)

ALL = (cloudflare, netblocks, ioda, gdelt, cisa, advisories, fedreg, congress, usni, navy, airforce,
       ukgov, doj, cisaadv, microsoft, google, eset)
