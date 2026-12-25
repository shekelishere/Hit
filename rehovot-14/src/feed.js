/* Live data from the Open Bus Stride API, which republishes the Ministry of Transport's bus
   positions. It is free, needs no key and is run by volunteers, so ask for as little as possible. */
const Feed = (() => {
  const API = "https://open-bus-stride-api.hasadna.org.il";
  const KEEP = 40 * 60, OVERLAP = 240, PATIENCE = 20_000;
  const seconds = (text) => Date.parse(text) / 1000;
  const iso = (epoch) => new Date(epoch * 1000).toISOString();

  async function get(table, params, signal) {
    const stop = new AbortController(), giveUp = () => stop.abort();
    const timer = setTimeout(giveUp, PATIENCE);
    signal.addEventListener("abort", giveUp);
    try {
      const reply = await fetch(`${API}/${table}/list?${new URLSearchParams(params)}`, { signal: stop.signal });
      if (!reply.ok) throw new Error(`${table}: HTTP ${reply.status}`);
      const rows = await reply.json();
      if (!Array.isArray(rows)) throw new Error(`${table}: not a list`);
      return rows;
    } finally {
      clearTimeout(timer);
      signal.removeEventListener("abort", giveUp);
    }
  }

  const lines = new Map();

  /* Positions of the last 40 minutes. After the first call only the newest few minutes are fetched. */
  async function positions(dir, now, signal) {
    if (!lines.has(dir.lineRef)) lines.set(dir.lineRef, new Map());
    const known = lines.get(dir.lineRef);
    for (const [id, row] of known) if (seconds(row.recorded_at_time) < now - KEEP) known.delete(id);
    const newest = Math.max(now - KEEP, ...[...known.values()].map((row) => seconds(row.recorded_at_time) - OVERLAP));
    const rows = await get("siri_vehicle_locations", {
      siri_routes__line_ref: dir.lineRef,
      recorded_at_time_from: iso(newest),
      recorded_at_time_to: iso(now + 60),
      order_by: "recorded_at_time desc",
      limit: 500,
    }, signal);
    for (const row of rows) known.set(row.id, row);
    return [...known.values()];
  }

  /* Departures planned for one date, as minutes after midnight per side of the line. */
  async function timetable(route, date, signal) {
    const rides = await get("gtfs_rides", {
      gtfs_route__date_from: date,
      gtfs_route__date_to: date,
      gtfs_route__line_refs: route.map((dir) => dir.lineRef).join(","),
      limit: 400,
    }, signal);
    if (!rides.length) return null;
    const midnight = Engine.epochOf(date, 0);
    return Object.fromEntries(route.map((dir) => {
      const starts = rides.filter((r) => +r.gtfs_route__line_ref === dir.lineRef).map((r) => Math.round((seconds(r.start_time) - midnight) / 60));
      return [dir.side, [...new Set(starts)].sort((a, b) => a - b)];
    }));
  }

  return { positions, timetable };
})();
