"""The Navy's official news feed."""
from . import feeds

NAME, LABEL, KIND, STALE_HOURS = "navy", "US Navy", "military", 3
HOME = "https://www.navy.mil/"
URL = "https://www.navy.mil/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=1067&max=10"
clean_data = feeds.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    return feeds.read(ctx, URL, LABEL)
