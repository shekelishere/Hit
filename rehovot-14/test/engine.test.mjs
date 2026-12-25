import { test } from "node:test";
import assert from "node:assert/strict";
import { Engine, route, routeData, rowsFor, truth } from "./simulate.mjs";

const [ccw, cw] = route;
const at = (iso) => Date.parse(iso) / 1000;
const near = (a, b, tolerance, note) => assert.ok(Math.abs(a - b) <= tolerance, `${note ?? ""} got ${a}, wanted ${b} within ${tolerance}`);

test("timetable clocks become the right moment in winter, summer and on clock-change days", () => {
  assert.equal(Engine.epochOf("2026-12-25", 8 * 3600 + 20 * 60), at("2026-12-25T06:20:00Z"));
  assert.equal(Engine.epochOf("2026-07-01", 8 * 3600 + 20 * 60), at("2026-07-01T05:20:00Z"));
  assert.equal(Engine.epochOf("2026-03-27", 6 * 3600 + 40 * 60), at("2026-03-27T03:40:00Z"));
  assert.equal(Engine.epochOf("2026-10-25", 6 * 3600 + 10 * 60), at("2026-10-25T04:10:00Z"));
  assert.equal(Engine.wall(at("2026-12-25T22:30:00Z")).date, "2026-12-26");
  assert.equal(Engine.clock(at("2026-12-25T06:20:00Z")), "08:20");
  assert.equal(Engine.weekday("2026-12-25"), 5);
});

test("the two directions are the same loop driven opposite ways", () => {
  assert.deepEqual(route.map((d) => [d.sign, d.clockwise]), [["14", false], ["14א", true]]);
  for (const dir of route) {
    assert.equal(dir.stops[0].code, dir.stops.at(-1).code);
    dir.stops.forEach((s, i) => {
      if (!i) return;
      const p = dir.stops[i - 1];
      assert.ok(s.d > p.d, `${dir.sign} stop ${s.code} is not after ${p.code}`);
      const kmh = ((s.d - p.d) / (s.p - p.p)) * 3.6;
      assert.ok(kmh > 5 && kmh < 60, `${dir.sign} ${p.en} to ${s.en}: ${kmh.toFixed(0)} km/h`);
      assert.ok(Math.abs(s.p - s.t) < 75, `${dir.sign} ${s.en}: smoothed time is ${Math.round(s.p - s.t)} s off the timetable`);
    });
  }
});

/* The loop passes the same spot twice at the central station (14א) and on Jerusalem Road. One lucky
   run proves little there, so drive the whole loop many times with different GPS noise. */
function drive(dir, options, runs = 12) {
  const start = at("2026-12-24T06:00:00Z"), errors = [];
  for (let seed = 1; seed <= runs; seed++) {
    for (let now = start + 60; now < start + dir.duration - 60; now += 60) {
      const rows = rowsFor(dir, { start, from: Math.max(start - 240, now - 900), to: now, seed, ...options });
      const [bus] = Engine.readBuses(dir, rows, now);
      errors.push(Math.abs(bus.d - truth(dir, start, now)));
    }
  }
  errors.sort((a, b) => a - b);
  return { typical: errors[errors.length >> 1], worst: errors.at(-1) };
}

for (const dir of route) {
  for (const [name, options, limit] of [
    ["normal GPS", {}, 60],
    ["no heading in the data", { heading: false }, 60],
    ["the feed's own distance", { travelled: true }, 60],
    ["poor GPS, 30 m off each way", { noise: 30 }, 90],
  ]) {
    test(`${dir.sign}: a bus is placed correctly all the way round, ${name}`, () => {
      const { typical, worst } = drive(dir, options);
      assert.ok(typical < 20, `typical error ${Math.round(typical)} m`);
      assert.ok(worst < limit, `worst error ${Math.round(worst)} m`);
    });
  }

  test(`${dir.sign}: a single position is enough to place a bus that runs near time`, () => {
    const start = at("2026-12-24T06:00:00Z");
    for (let now = start + 120; now < start + dir.duration - 120; now += 45) {
      const [bus] = Engine.readBuses(dir, rowsFor(dir, { start, from: now, to: now }), now);
      near(bus.d, truth(dir, start, now), 90, `${Math.round((now - start) / 60)} min in:`);
    }
  });

  test(`${dir.sign}: a bus 15 minutes late is still placed correctly`, () => {
    const start = at("2026-12-24T06:00:00Z"), pace = 0.75;
    for (let now = start + 900; now < start + dir.duration / pace - 120; now += 120) {
      const [bus] = Engine.readBuses(dir, rowsFor(dir, { start, from: now - 600, to: now, pace }), now);
      near(bus.d, truth(dir, start, now, pace), 90, `${Math.round((now - start) / 60)} min in:`);
      near(bus.late, (now - start) * (1 - pace), 45);
    }
  });
}

test("the shared first and last stop: waiting to leave is not the same as finished", () => {
  const start = at("2026-12-24T06:00:00Z");
  const [waiting] = Engine.readBuses(ccw, rowsFor(ccw, { start, from: start - 600, to: start - 60 }), start - 60);
  assert.deepEqual([waiting.waiting, waiting.finished, waiting.d], [true, false, 0]);
  const end = start + ccw.duration;
  const [done] = Engine.readBuses(ccw, rowsFor(ccw, { start, from: end - 600, to: end + 60 }), end + 60);
  assert.deepEqual([done.waiting, done.finished], [false, true]);
  assert.equal(Engine.reaches(ccw, done, ccw.stops[10].d, end + 60), null);
});

test("minutes to a stop come from the bus, not the timetable", () => {
  const start = at("2026-12-24T06:00:00Z"), stop = ccw.stops[24], now = start + 900;
  const onTime = Engine.readBuses(ccw, rowsFor(ccw, { start, from: now - 600, to: now }), now);
  near(Engine.reaches(ccw, onTime[0], stop.d, now), start + stop.p, 20);
  const late = Engine.readBuses(ccw, rowsFor(ccw, { start: start + 300, from: now - 400, to: now }).map((r) => ({
    ...r, siri_ride__scheduled_start_time: new Date(start * 1000).toISOString() })), now);
  near(Engine.reaches(ccw, late[0], stop.d, now), start + 300 + stop.p, 20, "left 5 min late:");
  near(late[0].late, 300, 25);
});

test("a position that is two minutes old still gives the right arrival time", () => {
  const start = at("2026-12-24T06:00:00Z"), stop = ccw.stops[24], seen = start + 600;
  const rows = rowsFor(ccw, { start, from: seen - 300, to: seen });
  const [bus] = Engine.readBuses(ccw, rows, seen + 120);
  near(Engine.reaches(ccw, bus, stop.d, seen + 120), start + stop.p, 20);
  near(Engine.estimate(ccw, bus, seen + 120), truth(ccw, start, seen + 120), 90);
  assert.ok(Engine.estimate(ccw, bus, seen + 3000) < truth(ccw, start, seen + Engine.STALE + 60), "a silent bus must not sail on");
});

test("the arrivals list tells live, waiting, timetable and silent buses apart", () => {
  // Thursday 24 Dec 2026, 08:35. Departures of the 14 around it: 07:50, 08:10, 08:40, 09:10
  const now = Engine.epochOf("2026-12-24", 8 * 3600 + 35 * 60), stop = ccw.stops[30];
  const start = (h, m) => Engine.epochOf("2026-12-24", h * 3600 + m * 60);
  const live = { "2026-12-24": { 1: [470, 490, 520, 550], 2: [] } };
  const rows = [
    ...rowsFor(ccw, { start: start(8, 10), from: now - 900, to: now - 30, plate: "1111111" }),
    ...rowsFor(ccw, { start: start(8, 40), from: now - 300, to: now - 30, plate: "2222222" }),
  ];
  const buses = Engine.readBuses(ccw, rows, now);
  assert.deepEqual(Engine.arrivals(ccw, stop, buses, now, live, true).map((a) => [a.kind, Engine.clock(a.start)]),
    [["live", "08:10"], ["waiting", "08:40"], ["timetable", "09:10"]]);
  const without = Engine.arrivals(ccw, stop, buses.slice(1), now, live, true);
  assert.deepEqual(without.map((a) => a.kind), ["silent", "waiting", "timetable"]);
  const feedDown = Engine.arrivals(ccw, stop, [], now, live, false);
  assert.deepEqual(feedDown.map((a) => a.kind), ["timetable", "timetable", "timetable"]);
});

test("a bus that has just gone by is not offered", () => {
  const start = Engine.epochOf("2026-12-24", 490 * 60), stop = ccw.stops[5], now = start + stop.t + 120;
  const buses = Engine.readBuses(ccw, rowsFor(ccw, { start, from: now - 500, to: now }), now);
  const list = Engine.arrivals(ccw, stop, buses, now, { "2026-12-24": { 1: [490, 520] } }, true);
  assert.deepEqual(list.map((a) => Engine.clock(a.start)), ["08:40"]);
});

test("a trip that runs past midnight stays on the list", () => {
  const dir = route[0], stop = dir.stops[45], live = { "2026-06-08": { 1: [23 * 60 + 40] }, "2026-06-09": { 1: [370] } };
  const start = Engine.epochOf("2026-06-08", (23 * 60 + 40) * 60), now = Engine.epochOf("2026-06-09", 300);
  const [first, second] = Engine.arrivals(dir, stop, [], now, live, false);
  assert.equal(first.start, start);
  assert.equal(second.start, Engine.epochOf("2026-06-09", 370 * 60));
});

test("no service on Shabbat, and the next bus is found on Sunday", () => {
  const saturday = Engine.epochOf("2026-12-26", 11 * 3600);
  assert.deepEqual(Engine.arrivals(ccw, ccw.stops[4], [], saturday, null, true), []);
  const next = Engine.nextServiceDay(ccw, ccw.stops[4], saturday, null);
  assert.deepEqual([next.date, next.days], ["2026-12-27", 1]);
});

test("a stop is found by location, and the unused end-of-loop pole is not offered", () => {
  const station = ccw.stops.find((s) => s.en.startsWith("Rehovot Central"));
  assert.equal(Engine.nearestStop(ccw, { lat: station.lat + 0.0002, lon: station.lon }).stop.code, station.code);
  assert.equal(Engine.nearestStop(cw, cw.stops[0]).stop.index, 0);
});

test("whereabouts counts the stops still to go", () => {
  const w = Engine.whereabouts(ccw, ccw.stops[10].d + 120, ccw.stops[14]);
  assert.deepEqual([w.next.index, w.stopsAway, w.atStop], [11, 3, false]);
  assert.equal(Engine.whereabouts(ccw, ccw.stops[10].d, ccw.stops[14]).atStop, true);
});

test("broken rows are ignored instead of breaking the page", () => {
  const now = at("2026-12-24T06:30:00Z");
  const rows = [{}, { lat: 31.9, lon: null }, { lat: 31.9, lon: 34.8, recorded_at_time: "nonsense", siri_ride__scheduled_start_time: null }];
  assert.doesNotThrow(() => Engine.readBuses(ccw, rows, now));
  assert.equal(Engine.readBuses(ccw, [], now).length, 0);
});

test("measured travel times replace the timetable's, unless the stops have changed", () => {
  const codes = ccw.stops.map((s) => s.code), seconds = codes.map((_, i) => i * 100);
  const sides = { [ccw.side]: { codes, seconds, leaves: 30, week: Array(24).fill(1.5), friday: Array(24).fill(1) } };
  const measured = Engine.loadRoute(routeData, { sides }).find((d) => d.side === ccw.side), stop = measured.stops[10];
  const thursday = at("2026-12-24T08:00:00Z"), friday = at("2026-12-25T08:00:00Z"), bus = { waiting: true, start: thursday };
  near(Engine.reaches(measured, bus, stop.d, thursday), thursday + 30 + 1500, 1);
  near(Engine.reaches(measured, { ...bus, start: friday }, stop.d, friday), friday + 30 + 1000, 1);
  sides[ccw.side].codes = codes.slice(1);
  assert.equal(Engine.loadRoute(routeData, { sides }).find((d) => d.side === ccw.side).stops[10].p, ccw.stops[10].p);
});
