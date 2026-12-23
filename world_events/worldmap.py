"""Where a place goes on the map. Only places with a known point are drawn; the rest are only named.

The two files read here are made by tools/build_map.py from Natural Earth (public domain).
The map is a plain longitude and latitude grid, narrowed as at 35 degrees, cut in two at 26 west
so that a narrow screen can stack the halves.
"""
import json
import math
import os

from .places import fold

WEST, MIDDLE, EAST, TOP, BOTTOM = -170, -26, 180, 74, -56
SCALE = 4
NARROW = math.cos(math.radians(35))
HEIGHT = (TOP - BOTTOM) * SCALE
HALVES = ((WEST, MIDDLE, "Outline map of the Americas"),
          (MIDDLE, EAST, "Outline map of Europe, Africa, Asia and Australia"))
_POINTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "points.json")


def xy(lon, lat):
    return (lon - WEST) * NARROW * SCALE, (TOP - lat) * SCALE


def left(lon):
    return (lon - WEST) * NARROW * SCALE


def _points():
    try:
        with open(_POINTS, encoding="utf-8") as f:
            return json.load(f)
    except OSError:  # before tools/build_map.py has ever run
        return {"countries": {}, "regions": {}}


POINTS = _points()


def point(place):
    """(longitude, latitude) or None. A region we cannot find is not moved to the middle of its country."""
    if place.get("region"):
        found = POINTS["regions"].get(place["country"], {}).get(fold(place["region"]))
    else:
        found = POINTS["countries"].get(place["country"])
    if found and WEST <= found[0] <= EAST and BOTTOM <= found[1] <= TOP:
        return tuple(found)
    return None
