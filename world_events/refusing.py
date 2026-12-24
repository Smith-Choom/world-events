"""Outlets that refuse reuse of their headlines: data/refusing_outlets.json. Nothing of theirs is shown.

Only outlets whose refusal we have read, or that asked us to stop, are in the file. An outlet nobody has checked may show.
"""
import json
import os
import urllib.parse

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "refusing_outlets.json")


def read(path=FILE):
    """The domains, or None when the file cannot be used."""
    try:
        with open(path, encoding="utf-8") as f:
            found = [d for row in json.load(f) for d in row["domains"]]
        return frozenset(found) if found and all(isinstance(d, str) and d == d.lower() and "." in d for d in found) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


DOMAINS = read()


def refuses(link):
    """True for a refusing outlet's domain and everything under it, and for every link when the file cannot be used."""
    if DOMAINS is None:
        return True
    try:
        host = (urllib.parse.urlsplit(link).hostname or "").rstrip(".")
    except (ValueError, TypeError, AttributeError):
        return True
    return any(host == d or host.endswith("." + d) for d in DOMAINS)
