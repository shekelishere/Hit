/* The page: what is chosen, what is known about the buses, and drawing both. */
(() => {
  const $ = (id) => document.getElementById(id);
  const data = JSON.parse($("route-data").textContent), streets = JSON.parse($("street-data").textContent);
  const route = Engine.loadRoute(data, JSON.parse($("pace-data").textContent));
  const { clock, wall, addDays, weekday } = Engine;
  const now = () => Date.now() / 1000;
  const EVERY = 30; // seconds between looks at the feed; positions arrive about once a minute
  const calm = matchMedia("(prefers-reduced-motion: reduce)");

  /* Places people steer by, with their stop number on 14 and on 14א. */
  const LANDMARKS = [
    ["Weisgal Center", 34421, 34421],
    ["Oshiyot", 33988, 38947],
    ["City Market", 31099, 32115],
    ["Central Station", 31100, 31100],
    ["Peres Academic Center", 38426, 38427],
    ["Har HaTsofim", 37147, 36745],
  ];
  const ELSEWHERE = [
    { name: "Weizmann Institute", lat: 31.9078, lon: 34.8133, exact: true },
    { name: "Train station", lat: 31.9091, lon: 34.8069, exact: true },
    { name: "Kaplan Hospital", lat: 31.8721, lon: 34.8155, exact: true },
  ];
  const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const FIRST_VISIT = 31100; // Central Station

  const memory = {
    get(key) { try { return JSON.parse(localStorage.getItem(`line14.${key}`)); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(`line14.${key}`, JSON.stringify(value)); } catch { /* private mode */ } },
  };

  function make(tag, props = {}, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (v === false || v == null) continue;
      if (k in e && k !== "list") e[k] = v; else e.setAttribute(k, v === true ? "" : v);
    }
    e.append(...children.filter((c) => c != null));
    return e;
  }
  const hebrew = (text, props = {}) => make("bdi", { lang: "he", dir: "rtl", ...props }, text);
  const spaced = (name) => name.replaceAll("/", "\u00a0/ ");
  const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
  const setText = (e, text) => { if (e.textContent !== text) e.textContent = text; };

  const findStop = (dir, code) => dir.stops.slice(0, -1).find((s) => +s.code === +code);
  let dir = route[0], stop = findStop(dir, FIRST_VISIT);
  let chosen = {}; // stop number per side, so switching direction and back returns to the same stop
  let day = null; // the timetable tab, or null for today

  function restore() {
    const link = location.hash.match(/^#14(a?)-(\d+)$/), saved = memory.get("stop");
    const [side, code] = link ? [link[1] ? 1 : 0, link[2]] : saved ? [saved.way, saved.code] : [0, FIRST_VISIT];
    const wanted = route[side] ?? route[0], found = findStop(wanted, code);
    if (found) [dir, stop] = [wanted, found];
    chosen = { [dir.side]: stop.code };
  }

  function choose(nextDir, nextStop) {
    [dir, stop] = [nextDir, nextStop];
    chosen[dir.side] = stop.code;
    const way = route.indexOf(dir);
    memory.set("stop", { way, code: stop.code });
    history.replaceState(null, "", `#14${way ? "a" : ""}-${stop.code}`);
    day = null;
    spoken = null;
    search++;
    $("locate").removeAttribute("aria-busy");
    setText($("locate-note"), "");
    drawChoice();
    poll();
  }

  function turnRound(nextDir) {
    const again = chosen[nextDir.side] && findStop(nextDir, chosen[nextDir.side]);
    choose(nextDir, again || Engine.nearestStop(nextDir, stop).stop);
  }

  const landmarks = (d) => LANDMARKS.map(([name, a, b]) => {
    const code = d === route[0] ? a : b;
    return { name, at: d.stops.findLast((s) => +s.code === code) };
  }).sort((x, y) => x.at.index - y.at.index);

  /* A landmark round the corner says little about the direction, so then the next one is named too. */
  function goesTo(d, from) {
    const [first, second] = landmarks(d).filter((l) => l.at.index > from.index && !from.en.startsWith(l.name));
    return second && first.at.d - from.d < 1500 ? `to ${first.name}, then ${second.name}` : `to ${first.name}`;
  }

  let buses = [], live = {}, feed = { state: "connecting" }, fails = 0, timer = 0, asking = null;

  async function poll() {
    clearTimeout(timer);
    asking?.abort();
    if (document.hidden) return;
    const mine = asking = new AbortController(), forDir = dir;
    $("refresh").setAttribute("aria-busy", "true");
    try {
      const rows = await Feed.positions(forDir, now(), mine.signal);
      if (mine !== asking) return;
      buses = Engine.readBuses(forDir, rows, now()).filter((b) => now() - b.seenAt < 2400);
      fails = 0;
      feed = { state: "ok", at: now(), of: forDir };
    } catch (problem) {
      if (mine !== asking) return;
      fails++;
      feed = { ...feed, state: navigator.onLine ? "down" : "offline", retry: now() + Math.min(300, EVERY * 2 ** (fails - 1)) };
      console.warn("Live positions:", problem.message);
    }
    $("refresh").removeAttribute("aria-busy");
    timer = setTimeout(poll, 1000 * (fails ? feed.retry - now() : EVERY));
    draw();
  }

  /* Today's departures can differ from the usual week, for example on the eve of a holiday. */
  async function checkTimetable() {
    const { date } = wall(now()), saved = memory.get("day");
    if (live[date]) return;
    if (saved?.date === date) { live = { [date]: saved.sides }; return; }
    try {
      const sides = await Feed.timetable(route, date, new AbortController().signal);
      if (!sides) return;
      live = { [date]: sides };
      memory.set("day", { date, sides });
      drawChoice();
    } catch (problem) {
      console.warn("Timetable check:", problem.message);
    }
  }

  let ring = null, drawn = { wait: null, at: new Map() }, frame = 0;

  /* Slides buses and segments to where they should be. The first paint and big jumps are instant. */
  function glide(goal, paint) {
    cancelAnimationFrame(frame);
    const from = drawn, began = performance.now();
    const near = (a, b, limit) => a != null && b != null && Math.abs(a - b) < limit;
    const moves = [...goal.at].some(([id, d]) => near(from.at.get(id), d, 1500) && Math.abs(from.at.get(id) - d) > 30)
      || (near(from.wait, goal.wait, 900) && Math.abs(from.wait - goal.wait) > 15);
    const mix = (a, b, e, limit) => (near(a, b, limit) ? a + (b - a) * e : b);
    const step = (t) => {
      const u = !moves || calm.matches || document.hidden ? 1 : Math.min(1, Math.max(0, (t - began) / 650)), e = 1 - (1 - u) ** 3;
      drawn = { wait: mix(from.wait, goal.wait, e, 900), at: new Map([...goal.at].map(([id, d]) => [id, mix(from.at.get(id), d, e, 1500)])) };
      paint(drawn);
      if (u < 1) frame = requestAnimationFrame(step);
    };
    step(began);
  }

  function bigNumber(next, t) {
    const left = next.at - t;
    if (left < 60) return ["Now", "", "word"];
    if (left < 3600) return [String(Math.floor(left / 60)), "min", "number"];
    return [clock(next.at), wall(next.at).date === wall(t).date ? "first bus today" : "first bus", "clock"];
  }

  function dayName(date) {
    return DAYS[weekday(date)];
  }

  function afterThat(list, t) {
    const second = list[1];
    if (!second) return "last bus today";
    const left = second.at - t;
    return left < 3600 ? `then ${Math.floor(left / 60)} min` : `then ${clock(second.at)}`;
  }

  function away(place) {
    const n = place.stopsAway;
    return n > 0 ? `${plural(n, "stop")} before yours` : "your stop is next";
  }

  /* The headline and the sentence below it. */
  function explain(list, t) {
    const next = list[0];
    if (!next) {
      const later = Engine.nextServiceDay(dir, stop, t, live);
      const today = Engine.departures(dir, wall(t).date, live).length;
      return [today ? "No more buses today" : `No buses today, ${dayName(wall(t).date)}`,
        later ? `The first one on ${later.days === 1 ? `${dayName(later.date)}, tomorrow,` : dayName(later.date)} is at ${clock(later.at)}.` : "The timetable has no buses in the next days."];
    }
    const at = clock(next.at), planned = next.planned && clock(next.planned);
    if (next.kind === "live") {
      const place = Engine.whereabouts(dir, Engine.estimate(dir, next.bus, t), stop);
      const where = `${place.atStop ? "At" : "Next stop"} ${spaced(place.next.en)}, ${away(place)}.`;
      return [next.at - t < 60 ? "Arriving now" : `Arrives at ${at}`, `${where} ${planned && planned !== at ? `The timetable says ${planned}.` : "On time."}`];
    }
    if (next.kind === "waiting") return [`Due at ${at}`, `The bus is waiting at Weisgal Center and leaves at ${clock(Math.max(next.start, t))}.`];
    if (next.kind === "silent" && next.bus) {
      const place = Engine.whereabouts(dir, next.bus.d, stop);
      const ago = `${ageOf(next.bus, t)} ago near ${spaced(place.next.en)}, so the time is an estimate.`;
      return [`Expected about ${at}`, feed.state === "ok" ? `This bus stopped sending its position ${ago}` : `Its last known position is from ${ago}`];
    }
    if (next.kind === "silent") return [`Due at ${at} by the timetable`, "It should be on the road by now but is not sending its position. It may be late, or not running."];
    if (feed.state === "ok" && next.start > t) return [`Due at ${at} by the timetable`, `It leaves Weisgal Center at ${clock(next.start)}. Once it sets off you can follow it here.`];
    return [`Due at ${at} by the timetable`, `It ${next.start > t ? "leaves" : "was due to leave"} Weisgal Center at ${clock(next.start)}.`];
  }

  function ageOf(bus, t) {
    const age = Math.max(0, t - bus.seenAt);
    return age < 90 ? `${Math.max(5, Math.round(age / 5) * 5)} s` : `${Math.round(age / 60)} min`;
  }

  /* Where the numbers come from and how old they are, or what is wrong and what happens next. */
  function freshness(list, t) {
    if (feed.state === "connecting") return "Looking for the buses on the road.";
    const bus = list[0]?.kind === "live" ? list[0].bus : null;
    const basis = bus ? `This uses the position sent ${ageOf(bus, t)} ago.` : list[0]?.bus ? "" : "These times are from the timetable.";
    if (feed.state === "offline") return `You are offline. ${basis} Live positions return when you reconnect.`;
    if (feed.state === "down") {
      const wait = Math.max(0, Math.ceil(feed.retry - t));
      return `Live positions are not loading. ${basis} Next try ${wait < 5 ? "now" : `in ${wait < 90 ? `${Math.ceil(wait / 5) * 5} s` : plural(Math.round(wait / 60), "minute")}`}.`;
    }
    if (bus) return `Position sent ${ageOf(bus, t)} ago.`;
    const moving = buses.filter((b) => !b.waiting && !b.finished && !b.stale && !b.lost).length;
    if (!list.length) return `Checked at ${clock(feed.at)}.`;
    return `Checked at ${clock(feed.at)}. ${moving ? `${moving} ${moving === 1 ? "bus" : "buses"} of this line on the road.` : "No bus of this line is sending its position."}`;
  }

  let spoken = null, list = [];

  /* Tells screen readers about the moments that matter, not every tick. */
  function announce(t) {
    const next = list[0];
    const step = !next ? "none" : [60, 120, 300, 600].find((s) => next.at - t < s) ?? "far";
    const key = [dir.side, stop.code, next?.start, step, feed.state].join();
    if (key === spoken || feed.state === "connecting") return;
    const first = spoken === null;
    spoken = key;
    if (first || step !== "far") setText($("say"), `${dir.sign}: ${$("lead").textContent}. ${$("detail").textContent}`);
  }

  function draw() {
    const t = now(), works = feed.state === "ok" && feed.of === dir;
    // positions keep ageing while the feed is unreachable
    const known = feed.of === dir ? buses.filter((b) => t - b.seenAt < 2400).map((b) => ({ ...b, stale: t - b.seenAt > Engine.STALE })) : [];
    list = Engine.arrivals(dir, stop, known, t, live, works);
    const next = list[0], followed = next?.kind === "live" ? next.bus : null;

    const wait = $("minutes");
    if (next) {
      const [text, unit, size] = bigNumber(next, t);
      const parts = [next.kind === "live" ? "Live" : next.kind === "silent" && next.bus ? "Estimate" : "Timetable", text, unit, size === "clock" ? "" : afterThat(list, t)];
      if (wait.dataset.shown !== parts.join("|")) {
        wait.dataset.shown = parts.join("|");
        wait.replaceChildren(make("span", { className: "kind" }, parts[0]), make("b", { className: size }, text), " ", make("span", { className: "unit" }, unit), " ", make("span", { className: "then" }, parts[3]));
      }
    } else {
      const later = Engine.nextServiceDay(dir, stop, t, live);
      const shown = later ? `later|${later.at}` : "none";
      if (wait.dataset.shown !== shown) {
        wait.dataset.shown = shown;
        wait.replaceChildren(...(later ? [make("span", { className: "kind" }, dayName(later.date)), make("b", { className: "clock" }, clock(later.at)), " ", make("span", { className: "unit" }, "first bus")] : []));
      }
    }

    const [lead, detail] = explain(list, t);
    setText($("lead"), lead);
    setText($("detail"), next && !list[1] ? `${detail} This is the last bus today.` : detail);
    setText($("fresh"), freshness(list, t));
    document.title = next ? `${bigNumber(next, t).slice(0, 2).filter(Boolean).join(" ")} · Bus ${dir.sign}, Rehovot` : `Bus ${dir.sign}, Rehovot`;

    /* Only the first of several buses waiting at the start is drawn: they stand on the same spot. */
    const waiting = known.filter((b) => b.waiting).sort((a, b) => a.start - b.start)[0];
    const markers = known.filter((b) => !b.finished && !b.lost && (!b.waiting || b === waiting)).map((b) => {
      const d = Engine.estimate(dir, b, t);
      const look = b === followed ? "next" : b.waiting || b.stale ? "idle" : d > stop.d + 25 ? "gone" : "live";
      return { id: b.id, d, look, atStart: b.waiting };
    });
    glide({ wait: next ? next.at - t : null, at: new Map(markers.map((m) => [m.id, m.d])) }, (seen) => {
      const placed = markers.map((m) => ({ ...m, d: seen.at.get(m.id) }));
      ring.update({ wait: seen.wait, solid: !!followed, markers: placed });
      street.move(placed, followed ? seen.at.get(followed.id) : null);
    });
    document.querySelector("[data-view=bus]").disabled = !followed;

    drawTrip(next, t);
    markTimes(t);
    announce(t);
  }

  let everyStop = false;

  function drawTrip(next, t) {
    const listed = $("stops"), note = $("trip-note"), more = $("all-stops");
    if (!next) {
      if (listed.dataset.shown !== "none") { listed.dataset.shown = "none"; listed.replaceChildren(); }
      setText(note, "Nothing to follow until the next bus runs.");
      more.hidden = true;
      return;
    }
    const bus = next.kind === "live" ? next.bus : null, d = bus ? Engine.estimate(dir, bus, t) : 0;
    const rows = dir.stops.map((s) => {
      const at = bus ? bus.seenAt + dir.timeAt(s.d) - dir.timeAt(bus.d) : next.kind === "timetable" ? next.start + s.t : next.at + dir.timeAt(s.d) - dir.timeAt(stop.d);
      return { s, time: clock(at), gone: bus ? s.d < d - 40 : at < t - 60 };
    });
    const coming = Math.max(0, rows.findIndex((r) => !r.gone)), mine = stop.index, arrived = Math.abs(dir.stops[coming].d - d) <= 60;
    const near = (i) => (i >= coming && i <= coming + 1) || (i >= mine - 2 && i <= mine + 2);
    const shown = rows.map((r, i) => everyStop || near(i));
    setText(note, bus ? "Times worked out from where the bus is now." : "Times from the timetable, because this bus is not sending its position yet.");
    setText(more, everyStop ? "Show fewer stops" : `Show all ${dir.stops.length} stops`);
    more.hidden = false;
    more.setAttribute("aria-expanded", String(everyStop));

    const key = JSON.stringify([dir.side, stop.code, everyStop, !!bus, coming, arrived, rows.map((r) => r.time + r.gone)]);
    if (listed.dataset.shown === key) return;
    listed.dataset.shown = key;
    const items = [];
    for (let i = 0; i < rows.length; i++) {
      if (!shown[i]) {
        let j = i;
        while (j < rows.length && !shown[j]) j++;
        if (i > coming && j < rows.length) items.push(make("li", { className: "skipped" }, plural(j - i, "more stop")));
        i = j - 1;
        continue;
      }
      const { s, time, gone } = rows[i], here = bus && i === coming;
      items.push(make("li", { className: [gone && "gone", i === mine && "mine", here && "here"].filter(Boolean).join(" ") },
        make("time", {}, time),
        make("span", { className: "names" }, make("span", {}, spaced(s.en)), " ", hebrew(spaced(s.he))),
        i === mine ? make("em", {}, "Your stop") : here ? make("em", {}, arrived ? "The bus is here" : "Next stop") : null));
    }
    listed.replaceChildren(...items);
  }

  /* Weekdays that share a timetable, as [{ label, days }]. Israel's week starts on Sunday. */
  function dayGroups() {
    const groups = [];
    dir.week.forEach((starts, i) => {
      const last = groups[groups.length - 1];
      if (last && last.key === starts.join()) last.days.push(i); else groups.push({ key: starts.join(), days: [i], starts });
    });
    return groups.map((g) => ({ ...g, label: g.days.length > 1 ? `${DAYS[g.days[0]]} to ${DAYS[g.days[g.days.length - 1]]}` : DAYS[g.days[0]] }));
  }

  function drawTimes() {
    const { date } = wall(now()), today = weekday(date), groups = dayGroups();
    const special = live[date]?.[dir.side], usual = groups.find((g) => g.days.includes(today));
    const tabs = groups.filter((g) => g.starts.length).map((g) => ({ id: g.days[0], label: g.label, starts: g.starts, today: g === usual }));
    if (special && special.join() !== usual.key) {
      tabs.forEach((tab) => { tab.today = false; });
      tabs.unshift({ id: "today", label: "Today", starts: special, today: true });
    }
    const open = tabs.find((tab) => tab.id === day) ?? tabs.find((tab) => tab.today) ?? tabs[0];
    $("days").replaceChildren(...tabs.map((tab) => make("button", {
      type: "button", "aria-pressed": String(tab === open),
      onclick: () => { day = tab.id; drawTimes(); $("days").querySelector("[aria-pressed=true]").focus(); },
    }, tab.today && tab.id !== "today" ? `${tab.label} (today)` : tab.label)));

    const hours = new Map();
    for (const m of open.starts) {
      const at = m * 60 + stop.t, h = Math.floor(at / 3600), text = String(Math.floor((at % 3600) / 60)).padStart(2, "0");
      if (!hours.has(h)) hours.set(h, []);
      hours.get(h).push(make("span", { "data-start": open.today ? m : null }, text));
    }
    $("hours").replaceChildren(...[...hours].flatMap(([h, times]) => make("div", {}, make("dt", {}, String(h % 24).padStart(2, "0")), make("dd", {}, ...times.flatMap((x) => [x, " "])))));
    const rest = DAYS.filter((_, i) => !dir.week[i].length);
    setText($("times-note"), `${rest.length ? `No buses on ${rest.join(" or ")}. ` : ""}Hours on the left, minutes past the hour on the right.`);
    markTimes(now());
  }

  function markTimes(t) {
    const midnight = Engine.epochOf(wall(t).date, 0);
    const waitingFor = new Set(list.map((a) => Math.round((a.start - midnight) / 60)));
    const first = list.length ? Math.round((list[0].start - midnight) / 60) : null;
    for (const e of $("hours").querySelectorAll("[data-start]")) {
      const m = +e.dataset.start, state = m === first ? "next" : waitingFor.has(m) ? "" : "gone";
      if (e.className !== state) e.className = state;
    }
  }

  let spot = null;
  const plain = (text) => text.toLowerCase().replace(/[׳״'"`.’\-]/g, "").replace(/[/,]/g, " ");

  function metresFrom(d, s) {
    const a = d.plane(spot), b = d.plane(s);
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  function drawResults() {
    const words = plain($("find").value).split(/\s+/).filter(Boolean);
    const ways = words.length || spot ? [dir, ...route.filter((d) => d !== dir)] : [dir];
    const groups = ways.map((d) => {
      let found = d.stops.slice(0, -1).filter((s) => words.every((w) => `${plain(s.en)} ${plain(s.he)} ${s.code}`.includes(w)));
      if (spot) found = found.map((s) => ({ s, m: metresFrom(d, s) })).sort((a, b) => a.m - b.m).slice(0, words.length ? 50 : 8).map(({ s }) => s);
      return { d, found };
    }).filter((g) => g.found.length);
    if (!groups.length) {
      $("results").replaceChildren(make("p", { className: "nothing" }, `No stop on line 14 matches “${$("find").value.trim()}”. Try one word of the street name, or the 5-digit number on the bus stop sign.`));
      return;
    }
    $("results").replaceChildren(...groups.map(({ d, found }) => make("section", {},
      make("h3", {}, "Stops on ", hebrew(d.sign), words.length || spot ? "" : ", in driving order"),
      make("ul", {}, ...found.map((s) => make("li", {}, make("button", {
        type: "button", "aria-current": d === dir && s === stop ? "true" : null,
        onclick: () => { $("picker").close(); chosen = {}; choose(d, s); },
      },
      make("span", { className: "names" }, make("span", {}, spaced(s.en)), " ", hebrew(spaced(s.he)), ways.length > 1 ? make("small", {}, ` ${goesTo(d, s)}`) : null),
      make("span", { className: "side" }, spot ? distance(metresFrom(d, s)) : s.code))))))));
  }

  const distance = (m) => (m < 950 ? `${Math.max(10, Math.round(m / 10) * 10)} m` : `${(m / 1000).toFixed(1)} km`);

  function openPicker() {
    $("find").value = "";
    setText($("near-note"), "");
    spot = null;
    drawResults();
    $("picker").showModal();
    $("picker").scrollTop = 0;
    if (matchMedia("(hover: hover)").matches) $("find").focus(); // on a phone this would open the keyboard over the list
  }

  const FAR = 3000; // metres from the line before "nearest stop" stops being useful
  let seenHere = 0, search = 0;

  /* Asks the browser once. `found` gets the place, `failed` a sentence to show. */
  function locate(found, failed) {
    if (!navigator.geolocation) { failed("This browser cannot share a location. Search for the stop instead."); return; }
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      const here = { lat: coords.latitude, lon: coords.longitude };
      street.here(here);
      clearTimeout(seenHere);
      seenHere = setTimeout(() => street.here(null), 300_000); // by then you may have walked on
      found(here, coords.accuracy);
    }, (problem) => {
      failed(!isSecureContext ? "Browsers share a location only with pages on a secure web address. Search for the stop instead."
        : problem.code === 1 ? "Location is blocked for this page. Allow it in your browser's site settings, or search for the stop."
          : "Your location could not be found. Search for the stop instead.");
    }, { enableHighAccuracy: true, timeout: 12000, maximumAge: 0 });
  }

  function useLocation() {
    setText($("near-note"), "Finding where you are.");
    locate((here) => {
      spot = here;
      const nearest = Math.min(...route.map((d) => Engine.nearestStop(d, spot).metres));
      setText($("near-note"), nearest > FAR ? `You are ${distance(nearest)} from the closest stop on this line.` : "Closest stops first. Your location stays on this device.");
      drawResults();
      $("picker").scrollTop = 0;
    }, (text) => setText($("near-note"), text));
  }

  /* Keeps the direction you were looking at, and remembers the nearest stop for the other one too. */
  function goToNearest() {
    const mine = ++search, note = (text) => setText($("locate-note"), text);
    const done = (act) => (...args) => {
      if (mine !== search) return; // another stop was chosen meanwhile
      $("locate").removeAttribute("aria-busy");
      act(...args);
    };
    $("locate").setAttribute("aria-busy", "true");
    note("Finding where you are.");
    locate(done((here, accuracy) => {
      const nearest = Engine.nearestStop(dir, here);
      if (nearest.metres > FAR) { note(`You are ${distance(nearest.metres)} from the closest stop, so your stop has not changed.`); return; }
      chosen = Object.fromEntries(route.map((d) => [d.side, Engine.nearestStop(d, here).stop.code]));
      choose(dir, nearest.stop);
      street.setMode("stop");
      note(accuracy > 300 ? `Your location is only accurate to about ${distance(accuracy)}, so check that this is the right stop.` : `This stop is about ${distance(nearest.metres)} from you.`);
    }), done(note));
  }

  const street = StreetMap.mount($("sheet"), $("map"), streets, {
    view(mode) {
      for (const b of document.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", String(b.dataset.view === mode));
    },
    stop: showPicked,
  });

  let picked = null;
  function showPicked(s) {
    picked = s;
    $("picked").hidden = !s;
    street.pick(s);
    if (!s) return;
    $("picked-name").replaceChildren(make("span", {}, spaced(s.en)), " ", hebrew(spaced(s.he)), " ", make("small", {}, s === stop ? `Stop ${s.code}, your stop` : `Stop ${s.code}`));
    $("picked-use").hidden = s === stop;
  }

  function drawChoice() {
    route.forEach((d, i) => {
      document.querySelector(`[name=way][value="${i}"]`).checked = d === dir;
      const from = d === dir ? stop : findStop(d, chosen[d.side]) ?? Engine.nearestStop(d, stop).stop;
      setText(document.querySelector(`[data-way="${i}"]`), goesTo(d, from));
    });
    setText($("stop-name"), spaced(stop.en));
    $("stop-more").replaceChildren(hebrew(spaced(stop.he)), " ", make("span", { className: "code" }, `Stop ${stop.code}`));
    drawn = { wait: null, at: new Map() };
    ring = Dial.mount($("dial"), dir, stop);
    const marks = landmarks(dir).filter((l) => l.at !== stop).map((l) => ({ name: l.name, lat: l.at.lat, lon: l.at.lon }));
    street.show(dir, stop, [...marks, ...ELSEWHERE]);
    showPicked(null);
    everyStop = false;
    drawTimes();
    draw();
  }

  for (const input of document.querySelectorAll("[name=way]")) input.addEventListener("change", () => turnRound(route[+input.value]));
  $("change").addEventListener("click", openPicker);
  $("refresh").addEventListener("click", poll);
  $("find").addEventListener("input", drawResults);
  $("find").addEventListener("keydown", (e) => { // a search box would keep the first Escape for itself
    if (e.key !== "Escape") return;
    e.preventDefault();
    $("picker").close();
  });
  $("near").addEventListener("click", useLocation);
  $("locate").addEventListener("click", goToNearest);
  $("picker-close").addEventListener("click", () => $("picker").close());
  $("picker").addEventListener("click", (e) => { if (e.target === $("picker")) $("picker").close(); });
  $("picked-use").addEventListener("click", () => { chosen = {}; choose(dir, picked); $("change").focus(); });
  $("all-stops").addEventListener("click", () => { everyStop = !everyStop; draw(); });
  for (const b of document.querySelectorAll("[data-view]")) b.addEventListener("click", () => street.setMode(b.dataset.view));
  $("closer").addEventListener("click", () => street.zoomBy(1.7));
  $("wider").addEventListener("click", () => street.zoomBy(1 / 1.7));

  for (const input of document.querySelectorAll("[name=theme]")) {
    input.checked = input.value === (document.documentElement.dataset.theme ?? "");
    input.addEventListener("change", () => {
      if (input.value) document.documentElement.dataset.theme = input.value; else delete document.documentElement.dataset.theme;
      try { localStorage.setItem("line14.theme", input.value); } catch { /* private mode */ }
    });
  }

  document.addEventListener("visibilitychange", () => { if (document.hidden) clearTimeout(timer); else { draw(); poll(); } });
  addEventListener("online", poll);
  addEventListener("offline", () => { feed = { ...feed, state: "offline", retry: now() + EVERY }; draw(); });
  addEventListener("hashchange", () => { restore(); drawChoice(); poll(); });

  const [y, m, d] = data.feedDate.split("-");
  setText($("feed-date"), `${+d} ${["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][m - 1]} ${y}${wall(now()).date > data.validTo ? ", which may be out of date by now" : ""}`);

  restore();
  drawChoice();
  poll();
  checkTimetable();
  let dateShown = wall(now()).date;
  setInterval(() => {
    if (document.hidden) return;
    const { date } = wall(now());
    if (date !== dateShown) { dateShown = date; drawTimes(); checkTimetable(); }
    draw();
  }, 1000);
})();
