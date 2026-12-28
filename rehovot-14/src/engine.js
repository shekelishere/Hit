/* Tracking logic for Rehovot line 14. No DOM, network or clock in here: every function is given
   `now` in epoch seconds, so the tests can replay any moment. */
const Engine = (() => {
  const ZONE = "Asia/Jerusalem";
  const PER_LAT = 110900;
  const OFF_ROUTE = 90; // metres from the route before a position stops counting as on it
  const STALE = 420; // seconds without a new position before we stop trusting a bus

  const wallFormat = new Intl.DateTimeFormat("en-CA", {
    timeZone: ZONE, hourCycle: "h23",
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
  });

  /* Date and seconds since midnight in Israel, whatever the device is set to. */
  function wall(epoch) {
    const p = Object.fromEntries(wallFormat.formatToParts(epoch * 1000).map((x) => [x.type, x.value]));
    return { date: `${p.year}-${p.month}-${p.day}`, seconds: p.hour * 3600 + p.minute * 60 + +p.second };
  }

  /* Timetable clocks count from noon minus 12 hours, which only differs from midnight on the
     two nights a year when Israel changes its clocks. */
  function epochOf(date, seconds) {
    const utcNoon = Date.parse(`${date}T12:00:00Z`) / 1000;
    const noon = utcNoon - (wall(utcNoon).seconds - 43200);
    return noon - 43200 + seconds;
  }

  const weekday = (date) => new Date(`${date}T12:00:00Z`).getUTCDay();
  const addDays = (date, n) => new Date(Date.parse(`${date}T12:00:00Z`) + n * 864e5).toISOString().slice(0, 10);
  const clock = (epoch) => {
    const s = wall(epoch).seconds;
    return `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;
  };

  function interpolate(xs, ys, x) {
    if (x <= xs[0]) return ys[0];
    let lo = 0, hi = xs.length - 1;
    if (x >= xs[hi]) return ys[hi];
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xs[mid] <= x) lo = mid; else hi = mid;
    }
    return ys[lo] + ((x - xs[lo]) / (xs[hi] - xs[lo] || 1)) * (ys[hi] - ys[lo]);
  }

  /* The timetable rounds to whole minutes, so read literally a bus covers one 190 m gap in a
     second. Smooth over about 900 m either side, then keep every gap between 7 and 50 km/h. */
  function smooth(d, t) {
    const out = d.map((at, i) => {
      if (i === 0 || i === d.length - 1) return t[i];
      let w = 0, wx = 0, wy = 0, wxx = 0, wxy = 0;
      d.forEach((x, k) => {
        const u = Math.abs(x - at) / 900;
        if (u >= 1) return;
        const k3 = (1 - u ** 3) ** 3, dx = x - at;
        w += k3; wx += k3 * dx; wy += k3 * t[k]; wxx += k3 * dx * dx; wxy += k3 * dx * t[k];
      });
      const det = w * wxx - wx * wx;
      return det > 1e-6 ? (wy * wxx - wx * wxy) / det : t[i];
    });
    for (let i = 1; i < out.length; i++) {
      const gap = d[i] - d[i - 1];
      out[i] = Math.min(Math.max(out[i], out[i - 1] + gap / 14), out[i - 1] + gap / 2);
    }
    const stretch = t[t.length - 1] / out[out.length - 1];
    return out.map((x) => x * stretch);
  }

  /* `pace` holds measured travel times. Without it, or if the stops have changed, the timetable is used. */
  function loadRoute(data, pace) {
    return data.directions.map((raw) => {
      const pts = [];
      let lat = 0, lon = 0, d = 0;
      for (let i = 0; i < raw.shape.length; i += 2) {
        lat += raw.shape[i]; lon += raw.shape[i + 1];
        pts.push({ lat: lat / 1e5, lon: lon / 1e5 });
      }
      const perLon = 111320 * Math.cos((pts[0].lat * Math.PI) / 180);
      const plane = (p) => ({ x: (p.lon - pts[0].lon) * perLon, y: (p.lat - pts[0].lat) * PER_LAT });
      pts.forEach((p, i) => {
        Object.assign(p, plane(p));
        if (i) d += Math.hypot(p.x - pts[i - 1].x, p.y - pts[i - 1].y);
        p.d = d;
      });
      const stops = raw.stops.map(([code, he, en, sLat, sLon, sD, sT], index) =>
        ({ index, code, he, en: en || he, lat: sLat, lon: sLon, d: Math.min(sD, d), t: sT }));
      stops[stops.length - 1].d = d;
      const stopD = stops.map((s) => s.d);
      const real = pace?.sides[raw.side], measured = real?.codes.join() === stops.map((s) => s.code).join() ? real : null;
      const takes = measured?.seconds ?? smooth(stopD, stops.map((s) => s.t));
      stops.forEach((s, i) => { s.p = takes[i]; });
      return {
        sign: raw.sign, side: raw.side, lineRef: raw.lineRef, clockwise: raw.clockwise, week: raw.week,
        pts, stops, plane, length: d, duration: stops[stops.length - 1].t,
        /* Seconds a bus normally needs from the start of the loop to distance x, and the reverse. */
        leaves: measured?.leaves ?? 0,
        /* How much slower than usual the traffic is at this hour. */
        traffic(now) {
          const { date, seconds } = wall(now), hour = Math.floor(seconds / 3600);
          return measured?.[weekday(date) === 5 ? "friday" : "week"][hour] ?? 1;
        },
        timeAt: (x) => interpolate(stopD, takes, x),
        distanceAt: (s) => interpolate(takes, stopD, s),
      };
    });
  }

  function pointAt(dir, d) {
    const ds = dir.pts, x = Math.max(0, Math.min(dir.length, d));
    let lo = 0, hi = ds.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (ds[m].d <= x) lo = m; else hi = m; }
    const a = ds[lo], b = ds[hi], f = (x - a.d) / (b.d - a.d || 1);
    return {
      lat: a.lat + f * (b.lat - a.lat), lon: a.lon + f * (b.lon - a.lon),
      heading: (Math.atan2(b.x - a.x, b.y - a.y) * 180 / Math.PI + 360) % 360,
    };
  }

  /* Angle between two headings, 0 to 180. */
  const turn = (a, b) => Math.abs((((a - b + 540) % 360) + 360) % 360 - 180);

  /* Every separate place on the loop this position could be: the closest point of each pass. */
  function candidates(dir, fix) {
    const { x, y } = dir.plane(fix), pts = dir.pts, found = [];
    let run = null, closest = null;
    for (let i = 0; i < pts.length - 1; i++) {
      const a = pts[i], b = pts[i + 1], bx = b.x - a.x, by = b.y - a.y, span = bx * bx + by * by;
      const f = span ? Math.max(0, Math.min(1, ((x - a.x) * bx + (y - a.y) * by) / span)) : 0;
      const off = Math.hypot(x - a.x - f * bx, y - a.y - f * by);
      const c = { d: a.d + f * (b.d - a.d), off, heading: Math.atan2(bx, by) * 180 / Math.PI };
      if (!closest || off < closest.off) closest = c;
      if (off > OFF_ROUTE) { run = null; continue; }
      const samePass = run && c.d - run.d < 160 && turn(c.heading, run.heading) < 100;
      if (!samePass) { run = c; found.push(run); } else if (off < run.off) Object.assign(run, c);
    }
    return found.length ? found : [{ ...closest, lost: true }];
  }

  /* The cheapest story that explains the whole track: stay near the street, face the right way,
     never jump, never reverse. `start` is the trip's scheduled departure. */
  function matchTrack(dir, fixes, start) {
    let layer = [];
    fixes.forEach((fix, n) => {
      const next = candidates(dir, fix).map((c) => {
        let cost = (c.off / 30) ** 2;
        if (fix.speed > 5 && fix.bearing != null && fix.bearing >= 0) cost += Math.min(8, (turn(c.heading, fix.bearing) / 50) ** 2);
        if (fix.travelled > 0) cost += Math.min(12, ((c.d - fix.travelled) / 400) ** 2);
        if (n === 0 && start) {
          const expected = dir.distanceAt(Math.max(0, fix.at - start));
          cost += Math.min(20, ((c.d - expected) / 2500) ** 2);
          if (fix.at < start - 60) cost += c.d < 400 ? 0 : 12;
        }
        return { ...c, cost, back: null, fix };
      });
      if (layer.length) {
        for (const c of next) {
          let best = Infinity, from = null;
          for (const p of layer) {
            const gap = Math.max(1, fix.at - p.fix.at), moved = c.d - p.d;
            const usual = dir.distanceAt(dir.timeAt(p.d) + gap) - p.d;
            /* Slower than usual is everyday traffic, so it costs little. Much faster usually means
               the wrong pass of a street the loop uses twice, as at the central station. */
            let step = moved < usual ? ((usual - moved) / (600 + 3 * gap)) ** 2 : ((moved - usual) / (150 + 3 * gap)) ** 2;
            if (moved < -50) step += 6 + (-moved - 50) / 100;
            else if (moved > gap * 20 + 120) step += 6;
            if (p.cost + step < best) { best = p.cost + step; from = p; }
          }
          c.cost += best; c.back = from;
        }
      }
      layer = next;
    });
    let c = layer.reduce((a, b) => (b.cost < a.cost ? b : a));
    const track = [];
    for (; c; c = c.back) track.unshift({ d: c.d, off: c.off, lost: !!c.lost, at: c.fix.at });
    return track;
  }

  /* Rows from the open-bus feed to one record per trip on the road. */
  function readBuses(dir, rows, now) {
    const trips = new Map();
    for (const r of rows) {
      if (r.lat == null || r.lon == null || !r.recorded_at_time) continue;
      if (r.siri_route__line_ref != null && +r.siri_route__line_ref !== dir.lineRef) continue;
      const start = Date.parse(r.siri_ride__scheduled_start_time) / 1000;
      const key = `${start}|${r.siri_ride__vehicle_ref ?? r.siri_ride__id}`;
      if (!trips.has(key)) trips.set(key, { id: key, start, plate: r.siri_ride__vehicle_ref ? String(r.siri_ride__vehicle_ref) : "", fixes: new Map() });
      const at = Date.parse(r.recorded_at_time) / 1000;
      if (at > now + 60) continue;
      trips.get(key).fixes.set(at, {
        at, lat: r.lat, lon: r.lon, bearing: r.bearing, speed: r.velocity ?? 0, travelled: r.distance_from_journey_start,
      });
    }
    const buses = [];
    for (const trip of trips.values()) {
      const fixes = [...trip.fixes.values()].sort((a, b) => a.at - b.at).slice(-20);
      if (!fixes.length) continue;
      const track = matchTrack(dir, fixes, trip.start), end = track[track.length - 1], last = fixes[fixes.length - 1];
      const waiting = end.d < 250 && last.at < trip.start + 60;
      const finished = !waiting && end.d > dir.length - 130;
      buses.push({
        id: trip.id, plate: trip.plate, start: trip.start, lat: last.lat, lon: last.lon, speed: last.speed,
        seenAt: last.at, d: waiting ? 0 : end.d, waiting, finished, lost: end.lost, stale: now - last.at > STALE,
        late: waiting ? 0 : last.at - trip.start - dir.timeAt(end.d),
      });
    }
    return buses.sort((a, b) => b.d - a.d);
  }

  /* When this bus reaches a point on the loop, or null if it has already gone by. */
  function reaches(dir, bus, d, now) {
    if (bus.waiting) return (bus.stale ? bus.start + dir.leaves : Math.max(bus.start + dir.leaves, now)) + dir.timeAt(d) * dir.traffic(now);
    if (bus.finished || bus.d > d + 25) return null;
    return bus.seenAt + (dir.timeAt(d) - dir.timeAt(bus.d)) * dir.traffic(now);
  }

  /* Where the bus most likely is right now: its last position plus the time since, at normal pace.
     Capped, so a silent bus stops instead of sailing on. */
  function estimate(dir, bus, now) {
    if (bus.waiting) return 0;
    const ahead = Math.max(0, Math.min(now - bus.seenAt, STALE)) / dir.traffic(now);
    return Math.min(dir.length, dir.distanceAt(dir.timeAt(bus.d) + ahead));
  }

  /* Departures for a date, in minutes after midnight. `live` can replace single dates. */
  function departures(dir, date, live) {
    return live?.[date]?.[dir.side] ?? dir.week[weekday(date)] ?? [];
  }

  function timetableAt(dir, stop, date, live) {
    return departures(dir, date, live).map((m) => {
      const start = epochOf(date, m * 60);
      return { start, at: start + stop.t };
    });
  }

  /* Upcoming buses at a stop, soonest first. `kind` is live, waiting (at the first stop), timetable
     (not due to leave yet) or silent (should be on the road, but no position has come in). */
  function arrivals(dir, stop, buses, now, live, feedWorks) {
    const { date, seconds } = wall(now), out = [], used = new Set();
    const dates = seconds < 4 * 3600 ? [addDays(date, -1), date] : [date]; // late trips run past midnight
    for (const row of dates.flatMap((day) => timetableAt(dir, stop, day, live))) {
      const bus = buses.find((b) => !used.has(b.id) && Math.abs(b.start - row.start) < 90);
      if (bus) {
        used.add(bus.id);
        const at = reaches(dir, bus, stop.d, now);
        if (bus.stale || bus.lost) {
          if (at != null && Math.max(at, row.at) > now - 60) out.push({ kind: "silent", at: Math.max(at, now), start: row.start, planned: row.at, bus });
        } else if (at != null && at > now - 240) {
          out.push({ kind: bus.waiting ? "waiting" : "live", at: Math.max(at, now), start: row.start, planned: row.at, bus });
        }
      } else if (row.at > now - 60) {
        const due = row.start < now - 180;
        out.push({ kind: due && feedWorks ? "silent" : "timetable", at: Math.max(row.at, now), start: row.start, planned: row.at, bus: null });
      }
    }
    for (const bus of buses) { // extra buses the timetable does not list
      if (used.has(bus.id) || bus.stale || bus.lost) continue;
      const at = reaches(dir, bus, stop.d, now);
      if (at != null && at > now - 240) out.push({ kind: bus.waiting ? "waiting" : "live", at: Math.max(at, now), start: bus.start, planned: null, bus });
    }
    return out.sort((a, b) => a.at - b.at);
  }

  /* First bus on a later day, for when today is over. */
  function nextServiceDay(dir, stop, now, live) {
    const today = wall(now).date;
    for (let n = 1; n <= 10; n++) {
      const date = addDays(today, n), rows = timetableAt(dir, stop, date, live);
      if (rows.length) return { date, days: n, at: rows[0].at };
    }
    return null;
  }

  /* The stop a bus is at or heading to, and how many stops until `stop`. */
  function whereabouts(dir, d, stop) {
    const next = dir.stops.find((s) => s.d >= d - 40) ?? dir.stops[dir.stops.length - 1];
    return { next, atStop: Math.abs(next.d - d) <= 60, stopsAway: stop ? stop.index - next.index : null };
  }

  function nearestStop(dir, spot) {
    const here = dir.plane(spot);
    let best = null;
    dir.stops.forEach((s, i) => {
      if (i === dir.stops.length - 1) return; // same pole as the first stop, and nobody boards there
      const p = dir.plane(s), metres = Math.hypot(p.x - here.x, p.y - here.y);
      if (!best || metres < best.metres) best = { stop: s, metres };
    });
    return best;
  }

  return { ZONE, STALE, wall, epochOf, weekday, addDays, clock, loadRoute, pointAt, matchTrack, readBuses, reaches, estimate, departures, timetableAt, arrivals, nextServiceDay, whereabouts, nearestStop };
})();

if (typeof module !== "undefined") module.exports = Engine;
