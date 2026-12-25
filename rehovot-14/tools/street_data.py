#!/usr/bin/env python3
"""Build src/data/streets.json: the street map under line 14, as SVG paths in metres.

    pip install pyarrow shapely
    python3 tools/street_data.py [release]

Source: Overture Maps (roads and land use come from OpenStreetMap, ODbL). Streets change slowly,
so this rarely needs running. The page draws these paths itself and never asks a tile server.
"""
import collections
import concurrent.futures
import json
import math
import os
import pathlib
import sys

import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.fs as fs
from shapely import wkb
from shapely.affinity import affine_transform
from shapely.geometry import box
from shapely.ops import linemerge, unary_union

RELEASE = sys.argv[1] if len(sys.argv) > 1 else "2026-12-16.0"
OUT = pathlib.Path(__file__).resolve().parent.parent / "src" / "data" / "streets.json"

WEST, SOUTH, EAST, NORTH = 34.760, 31.870, 34.842, 31.914
PER_LON, PER_LAT = 111_320 * math.cos(math.radians(31.892)), 110_900
WIDTH, HEIGHT = round((EAST - WEST) * PER_LON), round((NORTH - SOUTH) * PER_LAT)
FRAME = box(0, 0, WIDTH, HEIGHT)

ROADS = {
    "major": {"motorway", "trunk", "primary", "secondary"},
    "middle": {"tertiary"},
    "minor": {"residential", "living_street", "unclassified"},
}
GREEN = {
    "field": {"farmland", "meadow", "greenfield"},
    "orchard": {"orchard", "vineyard"},
    "park": {"park", "garden", "grass", "recreation_ground", "nature_reserve"},
}
TOLERANCE = {"major": 4, "middle": 4, "minor": 6, "rail": 6}


def fetch(theme, kind):
    options = dict(anonymous=True, region="us-west-2", request_timeout=60, connect_timeout=20)
    if os.environ.get("HTTPS_PROXY"):
        options["proxy_options"] = os.environ["HTTPS_PROXY"]
    if os.environ.get("AWS_CA_BUNDLE"):
        options["tls_ca_file_path"] = os.environ["AWS_CA_BUNDLE"]
    table = ds.dataset(f"overturemaps-us-west-2/release/{RELEASE}/theme={theme}/type={kind}/",
                       filesystem=fs.S3FileSystem(**options), format="parquet")
    inside = ((pc.field("bbox", "xmin") < EAST) & (pc.field("bbox", "xmax") > WEST)
              & (pc.field("bbox", "ymin") < NORTH) & (pc.field("bbox", "ymax") > SOUTH))
    rows = table.to_table(columns=["geometry", "names", "subtype", "class"], filter=inside).to_pylist()
    out = []
    for row in rows:
        names = row["names"] or {}
        common = dict(names.get("common") or {})
        shape = affine_transform(wkb.loads(row["geometry"]),
                                 [PER_LON, 0, 0, -PER_LAT, -WEST * PER_LON, NORTH * PER_LAT])
        out.append({"shape": shape, "class": row["class"], "subtype": row["subtype"],
                    "he": names.get("primary"), "en": common.get("en")})
    return out


def lines_of(shape):
    if shape.is_empty:
        return []
    if shape.geom_type == "LineString":
        return [shape]
    return [g for part in getattr(shape, "geoms", []) for g in lines_of(part)]


def join(shape):
    """linemerge that accepts a single line or nothing."""
    parts = lines_of(shape)
    return linemerge(parts) if len(parts) > 1 else shape


def rings_of(shape):
    if shape.is_empty:
        return []
    if shape.geom_type == "Polygon":
        return [shape.exterior, *shape.interiors]
    return [r for part in getattr(shape, "geoms", []) for r in rings_of(part)]


def path(coordinate_lists, close=False):
    """Compact SVG path data: absolute start, relative steps, whole metres."""
    out = []
    for coords in coordinate_lists:
        points = [(round(x), round(y)) for x, y in coords]
        points = [p for i, p in enumerate(points) if i == 0 or p != points[i - 1]]
        if close and points[0] == points[-1]:
            points.pop()
        if len(points) < (3 if close else 2):
            continue
        steps = "".join(f"{b[0] - a[0]: d}{b[1] - a[1]: d}" for a, b in zip(points, points[1:]))
        steps = steps.replace(" -", "-").strip()
        out.append(f"M{points[0][0]} {points[0][1]}l{steps}" + ("z" if close else ""))
    return "".join(out)


def labels(roads):
    """Where a street name can sit: straight stretches of named streets, spaced well apart."""
    named = collections.defaultdict(list)
    for r in roads:
        if r["he"] and r["class"] in ROADS["major"] | ROADS["middle"]:
            named[(r["he"], r["en"])].append(r)
    found = []
    for (he, en), parts in named.items():
        rank = 0 if any(r["class"] in ROADS["major"] for r in parts) else 1
        merged = join(unary_union([r["shape"] for r in parts]).intersection(FRAME.buffer(-60)))
        spots = []
        for line in lines_of(merged):
            at = 90
            while at < line.length - 90:
                a, m, b = (line.interpolate(at + d) for d in (-90, 0, 90))
                chord = math.hypot(b.x - a.x, b.y - a.y)
                spots.append((chord / 180, m, math.degrees(math.atan2(b.y - a.y, b.x - a.x)), line.length))
                at += 45
        spots.sort(key=lambda s: (-round(s[0], 2), -s[3]))
        kept = []
        for straight, m, angle, _ in spots:
            if straight < 0.96 or any(math.hypot(m.x - k[0], m.y - k[1]) < 1100 for k in kept):
                continue
            angle = (angle + 90) % 180 - 90
            kept.append((round(m.x), round(m.y), round(angle)))
        found += [[x, y, angle, rank, en or "", he] for x, y, angle in kept]
    return sorted(found, key=lambda f: (f[3], f[0]))


def main():
    with concurrent.futures.ThreadPoolExecutor() as pool:
        roads, land = pool.map(lambda job: fetch(*job), [("transportation", "segment"), ("base", "land_use")])

    data = {"release": RELEASE, "west": WEST, "north": NORTH, "perLon": round(PER_LON, 2), "perLat": PER_LAT,
            "width": WIDTH, "height": HEIGHT, "land": {}, "roads": {}}

    towns = [f["shape"].buffer(0) for f in land if f["class"] in ("residential", "industrial", "university", "retail", "military")]
    town = unary_union(towns).intersection(FRAME).simplify(14)
    data["land"]["town"] = path([r.coords for r in rings_of(town)], close=True)
    for name, classes in GREEN.items():
        smallest = 2500 if name == "park" else 5000
        area = unary_union([f["shape"].buffer(0) for f in land
                            if f["class"] in classes and f["shape"].area > smallest]).intersection(FRAME)
        if name == "field":
            area = area.difference(unary_union(towns).buffer(5))
        area = area.simplify(9)
        data["land"][name] = path([r.coords for r in rings_of(area) if abs(r.length) > 150], close=True)
    campus = unary_union([f["shape"].buffer(0) for f in land if f["class"] == "university"]).intersection(FRAME)
    data["land"]["campus"] = path([r.coords for r in rings_of(campus.simplify(9))], close=True)

    streets = [r for r in roads if r["subtype"] == "road"]
    for name, classes in ROADS.items():
        merged = join(unary_union([r["shape"] for r in streets if r["class"] in classes]).intersection(FRAME))
        shortest = 30 if name == "minor" else 12
        data["roads"][name] = path([l.simplify(TOLERANCE[name]).coords for l in lines_of(merged) if l.length > shortest])
    rail = unary_union([r["shape"] for r in roads if r["subtype"] == "rail" and r["class"] == "standard_gauge"])
    data["roads"]["rail"] = path([l.simplify(6).coords for l in lines_of(join(rail.intersection(FRAME)))])
    data["labels"] = labels(streets)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    sizes = {k: len(v) for group in ("land", "roads") for k, v in data[group].items()}
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB), {WIDTH} x {HEIGHT} m, {len(data['labels'])} street labels")
    print("  characters per layer:", sizes)


if __name__ == "__main__":
    main()
