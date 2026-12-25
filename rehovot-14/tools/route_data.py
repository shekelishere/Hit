#!/usr/bin/env python3
"""Build src/data/route.json for Rehovot line 14 from the Ministry of Transport timetable feed.

    python3 tools/route_data.py                 download the current feed and build
    python3 tools/route_data.py path/to/gtfs.zip  build from a zip you already have

Standard library only. Run `npm run build` afterwards to put the new data into index.html.
"""
import collections
import csv
import datetime as dt
import io
import json
import math
import pathlib
import sys
import tempfile
import urllib.request
import zipfile

FEED_URL = "https://gtfs.mot.gov.il/gtfsfiles/israel-public-transportation.zip"
AGENCY = "3"  # Egged
MKT = "53014"  # the ministry's catalogue number for Rehovot 14; stable when route_id is not
SIGNS = {"1": "14", "2": "14א"}
OUT = pathlib.Path(__file__).resolve().parent.parent / "src" / "data" / "route.json"
WEEKDAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]

# The feed translates one street three ways (Mount -Scopus, Har HaTsofim, Har HaTzofim) and
# leaves a few spelling slips. One spelling per place, so a rider can search for it.
ENGLISH = {
    "הר הצופים": "Har HaTsofim",
    "מסוף אגד אושיות": "Oshiyot Terminal",
    "ירושלים": "Jerusalem St.",
    "דרך ירושלים": "Jerusalem Road",
    "לח״י": "Lehi",
    "הבעש״ט": "HaBaal Shem Tov",
    "מנוחה ונחלה": "Menuha VeNahala",
    "ת. מרכזית רחובות": "Rehovot Central Station",
    "רציפים": "platforms",
    "פנחס בן דוד קפרא": "Pinhas Ben David Kapra",
    "שדרות פנחס בן דוד קפרא": "Pinhas Ben David Kapra Blvd.",
    "פנחס בן דוד": "Pinhas Ben David Kapra",
    "שדרות הקיבוצים": "HaKibbutzim Blvd.",
    "הרב דוד ישראל": "HaRav David Israel",
    "מבצע ליטני": "Mivtsa Litani",
    "מרכז מסחרי": "Commercial Center",
    "אורי כהן": "Uri Cohen",
    "הר מירון": "Har Meron",
    "הר הנגב": "Har HaNegev",
    "הר אביטל": "Har Avital",
    "הר ציון": "Har Tsiyon",
    "הר נבו": "Har Nevo",
    "אלי הורוביץ": "Eli Hurvitz",
    "יצחק מודעי": "Yitzhak Modai",
    "גבריאלוב": "Gavrielov",
    "הרב דוד נדב": "HaRav David Nadav",
    "דרך גד פיינשטיין": "Gad Feinstein Road",
    "דרך יצחק כץ": "Yitzhak Katz Road",
    "כביש 410": "Road 410",
    "כביש 411": "Road 411",
    "ד״ר הרמן מאאס": "Dr. Herman Maas",
}


def seconds(clock):
    h, m, s = (int(x) for x in clock.split(":"))
    return h * 3600 + m * 60 + s


def metres(a, b):
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot((b[0] - a[0]) * 110_900, (b[1] - a[1]) * 111_320 * k)


def tidy_hebrew(name):
    name = name.replace("''", "״").replace('"', "״").replace("'", "׳")
    return "/".join(" ".join(part.split()) for part in name.split("/"))


def tidy_english(hebrew, english):
    """Use our spelling where we have one, otherwise the feed's, piece by piece."""
    he_parts = hebrew.split("/")
    en_parts = [" ".join(p.split()) for p in (english or "").split("/")]
    if len(en_parts) != len(he_parts):
        en_parts = [""] * len(he_parts) if len(he_parts) > 1 else [english or ""]
    out = [ENGLISH.get(h) or e for h, e in zip(he_parts, en_parts)]
    return "/".join(p for p in out if p != "platforms") if all(out) else ""


def simplify(points, tolerance):
    """Douglas-Peucker on [lat, lon] points, tolerance in metres. Iterative, so long shapes are fine."""
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        a, b = points[i], points[j]
        k = math.cos(math.radians(a[0]))
        bx, by = (b[1] - a[1]) * 111_320 * k, (b[0] - a[0]) * 110_900
        span = bx * bx + by * by
        worst, at = 0, None
        for n in range(i + 1, j):
            px, py = (points[n][1] - a[1]) * 111_320 * k, (points[n][0] - a[0]) * 110_900
            t = max(0, min(1, (px * bx + py * by) / span)) if span else 0
            d = math.hypot(px - t * bx, py - t * by)
            if d > worst:
                worst, at = d, n
        if worst > tolerance:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [points[n] for n in sorted(keep)]


def cumulative(points):
    total, out = 0, [0]
    for a, b in zip(points, points[1:]):
        total += metres(a, b)
        out.append(total)
    return out


def along(points, dists, spot, near, window=250):
    """Distance along the shape closest to `spot`, looking only near where the feed says it is.

    The loop uses some streets in both directions, so the plain nearest point can be the wrong pass.
    """
    best = (1e9, near)
    k = math.cos(math.radians(spot[0]))
    for i in range(len(points) - 1):
        if dists[i + 1] < near - window or dists[i] > near + window:
            continue
        a, b = points[i], points[i + 1]
        bx, by = (b[1] - a[1]) * 111_320 * k, (b[0] - a[0]) * 110_900
        px, py = (spot[1] - a[1]) * 111_320 * k, (spot[0] - a[0]) * 110_900
        span = bx * bx + by * by
        t = max(0, min(1, (px * bx + py * by) / span)) if span else 0
        d = math.hypot(px - t * bx, py - t * by)
        if d < best[0]:
            best = (d, dists[i] + t * (dists[i + 1] - dists[i]))
    return best


class Feed:
    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)

    def rows(self, name, only=None):
        """Rows of a file. `only` keeps rows whose first column is in the set.

        That test runs on raw bytes: stop_times.txt is 400 MB and we want a few thousand lines of it.
        """
        with self.zip.open(name) as f:
            header = f.readline().decode("utf-8-sig")
            if only is None:
                lines = io.TextIOWrapper(f, "utf-8", newline="")
            else:
                wanted = {key.encode() for key in only}
                lines = (line.decode() for line in f if line.partition(b",")[0] in wanted)
            yield from csv.DictReader(lines, fieldnames=header.strip().split(","))


def usual_week(trips, calendar, first_departure):
    """The departures that repeat on each weekday.

    The feed looks weeks ahead and can hold one-off holiday timetables, so take the timetable
    that occurs most often for each weekday instead of the first one found.
    """
    spans = [(c["start_date"], c["end_date"]) for c in calendar.values()]
    day = dt.datetime.strptime(min(s for s, _ in spans), "%Y%m%d").date()
    last = dt.datetime.strptime(max(e for _, e in spans), "%Y%m%d").date()
    seen = collections.defaultdict(collections.Counter)
    while day <= last:
        key, weekday = day.strftime("%Y%m%d"), (day.weekday() + 1) % 7
        running = tuple(sorted({
            first_departure[t["trip_id"]] // 60 for t in trips
            if calendar[t["service_id"]][WEEKDAYS[weekday]] == "1"
            and calendar[t["service_id"]]["start_date"] <= key <= calendar[t["service_id"]]["end_date"]
        }))
        seen[weekday][running] += 1
        day += dt.timedelta(days=1)
    week = []
    for weekday in range(7):
        options = seen[weekday].most_common()
        if len(options) > 1:
            print(f"    {WEEKDAYS[weekday]}: {len(options)} timetables in this feed, using the most common "
                  f"({[(len(o), n) for o, n in options]} departures x dates)")
        week.append(list(options[0][0]) if options else [])
    return week


def build(path):
    feed = Feed(path)
    made = max(i.date_time for i in feed.zip.infolist())
    routes = [r for r in feed.rows("routes.txt")
              if r["agency_id"] == AGENCY and r["route_desc"].split("-")[0] == MKT]
    if not routes:
        sys.exit(f"No Egged route with catalogue number {MKT} in this feed. Has the line been renumbered?")
    for r in routes:
        print("  route", r["route_id"], r["route_short_name"], r["route_desc"], r["route_long_name"])

    ids = {r["route_id"] for r in routes}
    trips = collections.defaultdict(list)
    for t in feed.rows("trips.txt"):
        if t["route_id"] in ids:
            trips[t["route_id"]].append(t)
    used_services = {t["service_id"] for ts in trips.values() for t in ts}
    calendar = {c["service_id"]: c for c in feed.rows("calendar.txt") if c["service_id"] in used_services}

    # One route per direction. Alternatives (school-day detours and the like) lose to the busiest.
    chosen = {}
    for r in routes:
        side = r["route_desc"].split("-")[1]
        if side in SIGNS and len(trips[r["route_id"]]) > len(trips[chosen[side]["route_id"]] if side in chosen else []):
            chosen[side] = r
    skipped = [r["route_desc"] for r in routes if r not in chosen.values()]
    if skipped:
        print("  not used:", skipped)

    trip_ids = {t["trip_id"] for r in chosen.values() for t in trips[r["route_id"]]}
    calls = collections.defaultdict(list)
    for s in feed.rows("stop_times.txt", only=trip_ids):
        calls[s["trip_id"]].append(s)
    for c in calls.values():
        c.sort(key=lambda s: int(s["stop_sequence"]))
    shape_ids = {trips[r["route_id"]][0]["shape_id"] for r in chosen.values()}
    shapes = collections.defaultdict(list)
    for p in feed.rows("shapes.txt", only=shape_ids):
        shapes[p["shape_id"]].append((int(p["shape_pt_sequence"]), float(p["shape_pt_lat"]), float(p["shape_pt_lon"])))
    stop_ids = {s["stop_id"] for c in calls.values() for s in c}
    stops = {s["stop_id"]: s for s in feed.rows("stops.txt") if s["stop_id"] in stop_ids}
    names = {tidy_hebrew(s["stop_name"]) for s in stops.values()}
    english = {tidy_hebrew(t["trans_id"]): t["translation"] for t in feed.rows("translations.txt")
               if t["lang"] == "EN" and tidy_hebrew(t["trans_id"]) in names}

    directions = []
    for side in sorted(chosen):
        r = chosen[side]
        mine = trips[r["route_id"]]
        patterns = collections.Counter(tuple(s["stop_id"] for s in calls[t["trip_id"]]) for t in mine)
        pattern, count = patterns.most_common(1)[0]
        print(f"  {SIGNS[side]}: {len(mine)} trips, {len(pattern)} stops"
              + (f", {len(patterns)} stop patterns, using the one on {count} trips" if len(patterns) > 1 else ""))
        same = [t for t in mine if tuple(s["stop_id"] for s in calls[t["trip_id"]]) == pattern]
        first = {t["trip_id"]: seconds(calls[t["trip_id"]][0]["departure_time"]) for t in mine}

        full = [(a, b) for _, a, b in sorted(shapes[same[0]["shape_id"]])]
        full_d = cumulative(full)
        shape = simplify(full, 2)
        shape_d = cumulative(shape)
        stretch = shape_d[-1] / full_d[-1]

        out_stops, previous = [], -1
        sample = calls[same[0]["trip_id"]]
        for n, call in enumerate(sample):
            s = stops[call["stop_id"]]
            offsets = sorted(seconds(calls[t["trip_id"]][n]["arrival_time"]) - first[t["trip_id"]] for t in same)
            spot = (float(s["stop_lat"]), float(s["stop_lon"]))
            gap, where = along(shape, shape_d, spot, float(call["shape_dist_traveled"]) * stretch)
            if gap > 60:
                print(f"    stop {s['stop_code']} is {gap:.0f} m off the drawn route")
            where = 0 if n == 0 else shape_d[-1] if n == len(sample) - 1 else max(where, previous + 1)
            previous = where
            he = tidy_hebrew(s["stop_name"])
            en = tidy_english(he, english.get(he))
            if not en:
                print(f"    no English name for {s['stop_code']} {he}")
            out_stops.append([int(s["stop_code"]), he, en, round(spot[0], 5), round(spot[1], 5),
                              round(where), offsets[len(offsets) // 2]])

        area = sum(p[1] * q[0] - q[1] * p[0] for p, q in zip(shape, shape[1:] + shape[:1]))
        flat, last = [], (0, 0)
        for lat, lon in shape:
            now = (round(lat * 1e5), round(lon * 1e5))
            flat += [now[0] - last[0], now[1] - last[1]]
            last = now
        directions.append({
            "sign": SIGNS[side],
            "side": side,
            "lineRef": int(r["route_id"]),
            "clockwise": area < 0,
            "shape": flat,
            "stops": out_stops,
            "week": usual_week(mine, calendar, first),
        })

    ends = [c["end_date"] for c in calendar.values()]
    data = {
        "feedDate": "%04d-%02d-%02d" % made[:3],
        "validTo": dt.datetime.strptime(max(ends), "%Y%m%d").date().isoformat(),
        "agency": int(AGENCY),
        "mkt": MKT,
        "directions": directions,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB), feed of {data['feedDate']}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        build(sys.argv[1])
    else:
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "gtfs.zip"
            print("downloading", FEED_URL)
            urllib.request.urlretrieve(FEED_URL, target)
            build(target)
