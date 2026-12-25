/* Makes rows shaped like the open-bus feed for buses driving the real route. Used by the engine
   tests and by the browser tests, never by the page itself. */
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const require = createRequire(import.meta.url);
export const Engine = require("../src/engine.js");
export const routeData = JSON.parse(readFileSync(new URL("../src/data/route.json", import.meta.url)));
export const pace = JSON.parse(readFileSync(new URL("../src/data/pace.json", import.meta.url)));
export const route = Engine.loadRoute(routeData);
export const measuredRoute = Engine.loadRoute(routeData, pace);

/* Small repeatable random numbers, so a failing test fails again. */
export function random(seed) {
  let s = seed >>> 0;
  return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 2 ** 32; };
}

/* One bus: where it truly is at `t`, driving at `pace` times the timetable speed. */
export const truth = (dir, start, t, pace = 1) => dir.distanceAt(Math.max(0, (t - start) * pace));

export function rowsFor(dir, { start, from, to, every = 60, pace = 1, noise = 8, plate = "7712345", heading = true, travelled = false, seed = 1 }) {
  const rnd = random(seed), rows = [];
  for (let t = from; t <= to; t += every) {
    const d = truth(dir, start, t, pace), p = Engine.pointAt(dir, d);
    const jitter = () => (rnd() + rnd() - 1) * noise;
    rows.push({
      id: rows.length + 1,
      recorded_at_time: new Date(t * 1000).toISOString().replace(".000Z", "+00:00"),
      lat: p.lat + jitter() / 110900, lon: p.lon + jitter() / 94500,
      bearing: heading ? Math.round(p.heading) : null,
      velocity: t < start ? 0 : 24,
      distance_from_journey_start: travelled ? Math.round(d) : null,
      siri_route__line_ref: dir.lineRef, siri_route__operator_ref: 3,
      siri_ride__id: start + dir.lineRef, siri_ride__vehicle_ref: plate,
      siri_ride__scheduled_start_time: new Date(start * 1000).toISOString().replace(".000Z", "+00:00"),
    });
  }
  return rows;
}
