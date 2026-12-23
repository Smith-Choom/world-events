"""USNI News, from the independent U.S. Naval Institute."""
from . import feeds

NAME, LABEL, KIND, STALE_HOURS = "usni", "USNI News", "military", 3
HOME = "https://news.usni.org/"
URL = "https://news.usni.org/feed"
clean_data = feeds.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    return feeds.read(ctx, URL, LABEL)
