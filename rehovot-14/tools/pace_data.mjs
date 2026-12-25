/* Build src/data/pace.json: how long line 14 really takes between stops, measured from past trips.

     node tools/pace_data.mjs 2026-12-08 2026-12-25

   The timetable is optimistic, so the page predicts with these times instead. Rerun it with
   the last two or three weeks after the route changes. */
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const Engine = createRequire(import.meta.url)("../src/engine.js");
const src = new URL("../src/data/", import.meta.url);
const API = "https://open-bus-stride-api.hasadna.org.il/siri_vehicle_locations/list?";
const seconds = (text) => Date.parse(text) / 1000;
const median = (list) => [...list].sort((a, b) => a - b)[list.length >> 1];

async function retry(work, left = 3) {
  try { return await work(); } catch (error) {
    if (!left) throw error;
    await new Promise((done) => setTimeout(done, 3000));
    return retry(work, left - 1);
  }
}

export async function download(route, from, to) {
  const jobs = [], rows = [];
  for (let day = from; day <= to; day = Engine.addDays(day, 1)) {
    if (Engine.weekday(day) === 6) continue;
    for (const dir of route) for (let hour = 4; hour < 21; hour++) jobs.push([dir, `${day}T${String(hour).padStart(2, "0")}:00:00Z`]);
  }
  await Promise.all([1, 2, 3, 4].map(async () => {
    for (let job = jobs.shift(); job; job = jobs.shift()) {
      const [dir, start] = job, end = new Date(Date.parse(start) + 36e5).toISOString();
      const url = API + new URLSearchParams({ siri_routes__line_ref: dir.lineRef, recorded_at_time_from: start, recorded_at_time_to: end, limit: 1500 });
      rows.push(...await retry(async () => {
        const reply = await fetch(url, { signal: AbortSignal.timeout(45000) });
        if (!reply.ok) throw new Error(`HTTP ${reply.status} for ${start}`);
        return reply.json();
      }));
    }
  }));
  return rows;
}

/* When each past trip passed each stop: [{ start, at: [epoch or null per stop] }]. */
export function passages(dir, rows) {
  const trips = new Map();
  for (const r of rows) {
    if (r.siri_route__line_ref !== dir.lineRef) continue;
    const key = `${r.siri_ride__scheduled_start_time}|${r.siri_ride__vehicle_ref}`;
    if (!trips.has(key)) trips.set(key, new Map());
    const at = seconds(r.recorded_at_time);
    trips.get(key).set(at, { at, lat: r.lat, lon: r.lon, bearing: r.bearing, speed: r.velocity });
  }
  return [...trips].map(([key, fixes]) => {
    const start = seconds(key.split("|")[0]), track = Engine.matchTrack(dir, [...fixes.values()].sort((a, b) => a.at - b.at), start);
    const at = dir.stops.map((stop) => {
      const d = Math.min(Math.max(stop.d, 60), dir.length - 60); // clear of the wait at both ends
      const i = track.findIndex((p, n) => n && track[n - 1].d <= d && p.d > d && p.at - track[n - 1].at < 200 && !p.lost);
      if (i < 1) return null;
      const a = track[i - 1], b = track[i];
      return a.at + ((d - a.d) / (b.d - a.d)) * (b.at - a.at);
    });
    return { start, at };
  });
}

/* Median seconds between stops, and how much slower or faster each hour of the day is. */
export function learn(dir, trips) {
  const gaps = dir.stops.slice(1).map((stop, i) => {
    const seen = trips.filter((t) => t.at[i] && t.at[i + 1]).map((t) => t.at[i + 1] - t.at[i]);
    return seen.length >= 10 ? median(seen) : dir.timeAt(stop.d) - dir.timeAt(dir.stops[i].d);
  });
  const ratios = { week: Array.from({ length: 24 }, () => []), friday: Array.from({ length: 24 }, () => []) };
  for (const trip of trips) for (let i = 0; i + 8 < gaps.length; i += 4) {
    if (!trip.at[i] || !trip.at[i + 8]) continue;
    const { date, seconds: clock } = Engine.wall(trip.at[i]), usual = gaps.slice(i, i + 8).reduce((a, b) => a + b);
    ratios[Engine.weekday(date) === 5 ? "friday" : "week"][Math.floor(clock / 3600)].push((trip.at[i + 8] - trip.at[i]) / usual);
  }
  const hours = (list) => list.map((seen) => (seen.length >= 12 ? +median(seen).toFixed(2) : 1));
  const leaves = trips.filter((t) => t.at[0]).map((t) => t.at[0] - t.start);
  let total = 0;
  return {
    codes: dir.stops.map((s) => s.code), seconds: [0, ...gaps.map((g) => Math.round(total += g))],
    leaves: Math.round(Math.max(0, median(leaves))), week: hours(ratios.week), friday: hours(ratios.friday),
  };
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [from, to] = process.argv.slice(2), route = Engine.loadRoute(JSON.parse(readFileSync(new URL("route.json", src))));
  if (!from || !to) throw new Error("give a first and a last date, like 2026-12-08 2026-12-25");
  const rows = await download(route, from, to), sides = {};
  for (const dir of route) {
    const trips = passages(dir, rows);
    sides[dir.side] = learn(dir, trips);
    console.log(`${dir.sign}: ${trips.length} trips, ${Math.round(sides[dir.side].seconds.at(-1) / 60)} min round`);
  }
  writeFileSync(new URL("pace.json", src), JSON.stringify({ from, to, sides }) + "\n");
}
