#!/usr/bin/env python3
"""Make the two map files from Natural Earth (public domain). Run by hand when the outlines or places change.

    python3 tools/build_map.py FOLDER

FOLDER holds three files from github.com/nvkelso/natural-earth-vector/tree/master/geojson:
    ne_110m_admin_0_countries.geojson       (the outlines)
    ne_50m_admin_0_countries.geojson        (a point for each country)
    ne_10m_admin_1_states_provinces.geojson (a point for each region)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from world_events import worldmap  # noqa: E402
from world_events.places import COUNTRIES, REGIONS, fold  # noqa: E402


def load(folder, name):
    with open(os.path.join(folder, name), encoding="utf-8") as f:
        return json.load(f)["features"]


def outlines(features):
    out = []
    for f in features:
        if f["properties"].get("ADMIN") == "Antarctica":
            continue
        g = f["geometry"]
        for polygon in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
            for ring in polygon:
                points = [tuple(round(v, 1) for v in worldmap.xy(*q[:2])) for q in ring]
                path, last = "M%g %g" % points[0], points[0]
                for p in points[1:]:
                    if p != last:
                        path += "l%g %g" % (round(p[0] - last[0], 1), round(p[1] - last[1], 1))
                        last = p
                out.append(path + "z")
    return "".join(out)


def middle(points):
    return [round(sum(p[i] for p in points) / len(points), 2) for i in (0, 1)]


def countries(features):
    out = {}
    for f in features:
        p = f["properties"]
        iso = next((p[k] for k in ("ISO_A2", "ISO_A2_EH") if p.get(k) in COUNTRIES), None)
        if iso and (iso not in out or p.get("TYPE") in ("Sovereign country", "Country")):
            out[iso] = [round(p["LABEL_X"], 2), round(p["LABEL_Y"], 2)]
    return out


def regions(features):
    """(country, folded name) -> point, for the names the sources use. No match, no point."""
    named, grouped = {}, {}
    for f in features:
        p = f["properties"]
        at = (p["longitude"], p["latitude"])
        for key in ("name", "name_en", "name_alt", "gn_name", "woe_name", "name_local"):
            for name in str(p.get(key) or "").split("|"):
                if fold(name):
                    named.setdefault((p["iso_a2"], fold(name)), at)
        if fold(p.get("region") or ""):
            grouped.setdefault((p["iso_a2"], fold(p["region"])), []).append(at)
    out = {}
    wanted = {(iso, fold(name)) for iso, name in REGIONS.values()}
    for iso, name in sorted(wanted):
        if (iso, name) in named:
            out.setdefault(iso, {})[name] = middle([named[iso, name]])
        elif (iso, name) in grouped:
            out.setdefault(iso, {})[name] = middle(grouped[iso, name])
    return out, len(wanted)


def main(folder):
    with open(os.path.join(ROOT, "web", "land.txt"), "w", encoding="ascii") as f:
        f.write(outlines(load(folder, "ne_110m_admin_0_countries.geojson")) + "\n")
    found, wanted = regions(load(folder, "ne_10m_admin_1_states_provinces.geojson"))
    points = {"countries": countries(load(folder, "ne_50m_admin_0_countries.geojson")), "regions": found}
    with open(os.path.join(ROOT, "world_events", "data", "points.json"), "w", encoding="utf-8") as f:
        json.dump(points, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print("%d countries, %d of %d regions have a point" % (len(points["countries"]),
                                                          sum(map(len, found.values())), wanted))


if __name__ == "__main__":
    main(sys.argv[1])
