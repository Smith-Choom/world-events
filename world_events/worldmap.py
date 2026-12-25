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


# Regions our names spell another way than the map's file does.
_SPELLED = {("PS", "gaza"): "gaza strip", ("UA", "kyiv"): "kiev city"}


def point(place):
    """(longitude, latitude) or None. A region we cannot find is not moved to the middle of its country."""
    if place.get("region"):
        region = fold(place["region"])
        found = POINTS["regions"].get(place["country"], {}).get(_SPELLED.get((place["country"], region), region))
    else:
        found = POINTS["countries"].get(place["country"])
    if found and WEST <= found[0] <= EAST and BOTTOM <= found[1] <= TOP:
        return tuple(found)
    return None


# Regions, for one marker in place of several on a small map: the smaller region, then larger ones.
# After the United Nations' list of regions, with the Middle East as one, and Russia, too large for any, on its own.
_AREAS = """
Northern Europe|Europe|AX DK EE FI FO GB GG IE IM IS JE LT LV NO SE SJ
Western Europe|Europe|AT BE CH DE FR LI LU MC NL
Eastern Europe|Europe|BG BY CZ HU MD PL RO SK UA
Southern Europe|Europe|AD AL BA CY ES GI GR HR IT ME MK MT PT RS SI SM VA XK
Middle East|Middle East|AE BH IL IQ IR JO KW LB OM PS QA SA SY TR YE
Caucasus|Asia|AM AZ GE
Central Asia|Asia|KG KZ TJ TM UZ
South Asia|Asia|AF BD BT IN IO LK MV NP PK
East Asia|Asia|CN HK JP KP KR MN MO TW
Southeast Asia|Asia|BN ID KH LA MM MY PH SG TH TL VN
North Africa|Africa|DZ EG EH LY MA SD TN
West Africa|Africa|BF BJ CI CV GH GM GN GW LR ML MR NE NG SH SL SN TG
Central Africa|Africa|AO CD CF CG CM GA GQ ST TD
East Africa|Africa|BI DJ ER ET KE KM MG MU MW MZ RE RW SC SO SS TZ UG YT ZM ZW
Southern Africa|Africa|BW LS NA SZ ZA
Northern America|North America|BM CA GL PM US
Mexico and Central America|North America|BZ CR GT HN MX NI PA SV
Caribbean|North America|AG AI AN AW BB BL BQ BS CU CW DM DO GD GP HT JM KN KY LC MF MQ MS PR SX TC TT VC VG VI
South America|South America|AR BO BR CL CO EC FK GF GS GY PE PY SR UY VE
Australia and New Zealand|Oceania|AU CC CX NF NZ
Pacific islands|Oceania|AS CK FJ FM GU KI MH MP NC NR NU PF PG PN PW SB TK TO TV UM VU WF WS
"""
_LARGEST = {"Europe": "Europe, Africa and the Middle East", "Africa": "Europe, Africa and the Middle East",
            "Middle East": "Europe, Africa and the Middle East", "Asia": "Asia and the Pacific", "Oceania": "Asia and the Pacific",
            "North America": "The Americas", "South America": "The Americas"}  # only for a very narrow screen
AREAS = {code: tuple(dict.fromkeys((small, large, _LARGEST[large]))) for small, large, codes in
         (line.split("|") for line in _AREAS.split("\n") if line) for code in codes.split()}
