"""The Air Force's official news feed."""
from . import feeds

NAME, LABEL, KIND, STALE_HOURS = "airforce", "US Air Force", "military", 3
HOME = "https://www.af.mil/"
URL = "https://www.af.mil/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=1&max=10"
clean_data = feeds.clean_data


def enabled(env):
    return True


def collect(ctx, previous):
    return feeds.read(ctx, URL, LABEL)
