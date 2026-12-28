/* Drives the built page in a real browser against a fake feed. Run `npm run test:page`. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { availableParallelism } from "node:os";
import { after, before, describe, test } from "node:test";
import { Engine, measuredRoute as route, rowsFor } from "./simulate.mjs";

const { chromium } = createRequire(import.meta.url)("playwright");
const built = new URL("../index.html", import.meta.url);
const API = "https://open-bus-stride-api.hasadna.org.il/";
const moment = (text) => { const [date, clock] = text.split(" "), [h, m] = clock.split(":"); return Engine.epochOf(date, h * 3600 + m * 60); };
const THURSDAY = "2026-12-24 09:00", PACE = 0.94;

let browser, server, PAGE;
before(async () => {
  const html = readFileSync(built);
  server = createServer((_, reply) => reply.setHeader("content-type", "text/html; charset=utf-8").end(html));
  await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
  PAGE = `http://127.0.0.1:${server.address().port}/`;
  browser = await chromium.launch();
});
after(async () => { await browser.close(); server.close(); });

/* What the feed would say at `now`: every trip on the road or about to leave. */
function positions(dir, now, scenario) {
  const { date } = Engine.wall(now), rows = [];
  if (scenario === "empty") return rows;
  for (const m of dir.week[Engine.weekday(date)]) {
    const start = Engine.epochOf(date, m * 60);
    if (start < now - 3400 || start > now + 600) continue;
    const until = scenario === "lag" ? now - 1020 : scenario === "silent" && m === 520 ? now - 480 : now - 40;
    rows.push(...rowsFor(dir, { start, from: Math.max(start - 300, now - 2400), to: until, plate: String(7000000 + m), pace: PACE, seed: m })
      .map((row, i) => ({ ...row, id: dir.lineRef * 1e6 + m * 1000 + Math.round((now - 2400) / 60) % 7 + i })));
  }
  return rows;
}

async function open({ at = THURSDAY, scenario = "live", width = 390, height = 844, hash = "", rides = [], ...options } = {}) {
  const context = await browser.newContext({ viewport: { width, height }, reducedMotion: "reduce", hasTouch: width < 1000, ...options });
  const page = await context.newPage(), errors = [], asked = [], elsewhere = [];
  const world = { scenario };
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => { if (![PAGE, API, "data:"].some((from) => r.url().startsWith(from))) elsewhere.push(r.url()); });
  await page.clock.install({ time: new Date(moment(at) * 1000) });
  await page.route(`${API}**`, async (r) => {
    const url = new URL(r.request().url()), q = Object.fromEntries(url.searchParams), headers = { "access-control-allow-origin": "*" };
    asked.push({ table: url.pathname.split("/")[1], ...q });
    if (world.scenario === "hang") return;
    if (world.scenario === "down") return r.fulfill({ status: 503, headers, body: "busy" });
    const now = await page.evaluate(() => Date.now() / 1000);
    const dir = route.find((d) => d.lineRef === +q.siri_routes__line_ref);
    const body = dir ? positions(dir, now, world.scenario) : rides;
    return r.fulfill({ status: 200, headers, contentType: "application/json", body: JSON.stringify(body) });
  });
  await page.goto(PAGE + hash);
  const app = {
    page, context, errors, asked, elsewhere, world,
    text: (selector) => page.locator(selector).innerText(),
    async pass(ms) { await page.clock.runFor(ms); await page.waitForTimeout(80); },
    async close() { assert.deepEqual(errors, []); assert.deepEqual(elsewhere, [], "talks only to the feed"); await context.close(); },
  };
  await page.waitForTimeout(150);
  await app.pass(1100);
  return app;
}

const minutesShown = async (app) => +(await app.page.locator("#minutes b").innerText());

describe("page", { concurrency: Math.max(2, availableParallelism() - 1) }, () => {

test("live: the minutes match where the bus really is, and count down", async () => {
  const app = await open(), dir = route[0], stop = dir.stops.find((s) => s.code == 31100);
  const now = await app.page.evaluate(() => Date.now() / 1000), start = moment("2026-12-24 08:40");
  const real = start + dir.timeAt(stop.d) / PACE;
  assert.match(await app.text("#minutes"), /Live/);
  assert.ok(Math.abs(await minutesShown(app) - (real - now) / 60) < 1.6, `${await minutesShown(app)} min shown, ${((real - now) / 60).toFixed(1)} real`);
  assert.match(await app.text("#lead"), /^Arrives at 09:[01]\d$/);
  assert.match(await app.text("#detail"), /stops? before yours\. The timetable says 09:02\./);
  assert.match(await app.text("#fresh"), /^Position sent \d+ s ago\.$/);
  assert.equal(await app.page.locator("#dial .bus.next").count(), 1);
  assert.equal(await app.page.locator("#map .bus.next").count(), 1);
  const before = await minutesShown(app);
  await app.pass(120_000);
  assert.ok(before - await minutesShown(app) >= 1, "two minutes later the number is lower");
  await app.close();
});

test("after the first look only the newest positions are fetched, and a hidden tab asks nothing", async () => {
  const app = await open();
  await app.pass(65_000);
  const looks = app.asked.filter((q) => q.table === "siri_vehicle_locations");
  assert.ok(looks.length >= 3 && looks.length <= 4, `${looks.length} looks in 66 s`);
  const span = (q) => (Date.parse(q.recorded_at_time_to) - Date.parse(q.recorded_at_time_from)) / 60000;
  assert.ok(span(looks[0]) > 39 && span(looks.at(-1)) < 7, `${span(looks[0])} then ${span(looks.at(-1))} minutes`);
  await app.page.evaluate(() => { Object.defineProperty(document, "hidden", { get: () => true, configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  const count = app.asked.length;
  await app.pass(120_000);
  assert.equal(app.asked.length, count);
  await app.page.evaluate(() => { Object.defineProperty(document, "hidden", { get: () => false, configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await app.pass(1000);
  assert.equal(app.asked.length, count + 1, "coming back looks at once");
  await app.close();
});

const states = [
  ["waiting to leave", { at: "2026-12-24 09:08", hash: "#14-34576" }, /Timetable/, /^Due at 09:1\d$/, /waiting at Weisgal Center and leaves at 09:10/, /1 bus of this line on the road/],
  ["not left yet", { at: "2026-12-24 08:57", hash: "#14-36411" }, /Timetable/, /by the timetable$/, /leaves Weisgal Center at 09:10\. Once it sets off/, /on the road/],
  ["bus went silent", { scenario: "silent" }, /Estimate/, /^Expected about 09:[01]\d$/, /stopped sending its position 8 min ago near/, /1 bus of this line on the road/],
  ["feed running late", { scenario: "lag" }, /Estimate/, /^Expected about 09:[01]\d$/, /^Its last known position is from 17 min ago near/, /^Live positions are running about 17 min late today\./],
  ["bus never seen", { scenario: "empty" }, /Timetable/, /^Due at 09:02 by the timetable$/, /not sending its position\. It may be late, or not running/, /No bus of this line is sending/],
  ["feed down", { scenario: "down" }, /Timetable/, /^Due at 09:02 by the timetable$/, /was due to leave Weisgal Center at 08:40/, /^Live positions are not loading\. These times are from the timetable\. Next try in \d+ s\.$/],
  ["feed slow", { scenario: "hang" }, /Timetable/, /^Due at 09:02 by the timetable$/, /Weisgal Center at 08:40/, /Looking for the buses/],
  ["before the first bus", { at: "2026-12-24 04:45", scenario: "empty" }, /06:32\s+first bus today/, /^Due at 06:32 by the timetable$/, /leaves Weisgal Center at 06:10/, /Checked at 04:45/],
  ["after the last bus", { at: "2026-12-24 23:58", scenario: "empty" }, /Friday\s+07:02\s+first bus/, /^No more buses today$/, /first one on Friday, tomorrow, is at 07:02/, /^Checked at 23:58\.$/],
  ["Saturday", { at: "2026-12-26 11:00", scenario: "empty" }, /Sunday\s+06:32\s+first bus/, /^No buses today, Saturday$/, /first one on Sunday, tomorrow, is at 06:32/, /^Checked at 11:00\.$/],
  ["last bus of the day", { at: "2026-12-24 23:10" }, /last bus today/, /^Arrives at 23:[01]\d$/, /This is the last bus today/, /Position sent/],
];
for (const [name, setup, centre, lead, detail, fresh] of states) {
  test(`state: ${name}`, async () => {
    const app = await open(setup);
    assert.match(await app.text("#minutes"), centre);
    assert.match(await app.text("#lead"), lead);
    assert.match(await app.text("#detail"), detail);
    assert.match(await app.text("#fresh"), fresh);
    assert.match(await app.page.locator("#say").textContent(), name === "feed slow" ? /^$/ : /^14: /);
    await app.close();
  });
}

test("when the feed comes back, so do the live buses", async () => {
  const app = await open({ scenario: "down" });
  app.world.scenario = "live";
  await app.pass(31_000);
  assert.match(await app.text("#minutes"), /Live/);
  await app.close();
});

test("offline: says so, then recovers without a reload", async () => {
  const app = await open();
  app.world.scenario = "down"; // the fake feed would still answer
  await app.context.setOffline(true);
  await app.pass(1100);
  assert.match(await app.text("#fresh"), /^You are offline\. This uses the position sent \d+ s ago\. Live positions return/);
  assert.match(await app.text("#minutes"), /Live/, "a fresh position is still worth using");
  await app.pass(480_000);
  assert.doesNotMatch(await app.text("#minutes"), /Live/, "an old one is not");
  assert.doesNotMatch(await app.text("#detail"), /stopped sending/, "the bus is not to blame");
  app.world.scenario = "live";
  await app.context.setOffline(false);
  await app.pass(1100);
  assert.match(await app.text("#fresh"), /^(Position sent|Checked at)/);
  await app.close();
});

test("switching direction finds the nearest stop, and switching back returns to the first one", async () => {
  const app = await open({ hash: "#14-37145" }), { page } = app;
  assert.equal(await app.text("#stop-name"), "Har HaTsofim\u00a0/ Har Nevo");
  await page.getByRole("radio", { name: /14א/ }).check({ force: true });
  await app.pass(1100);
  const other = await app.text(".code");
  assert.notEqual(other, "Stop 37145");
  assert.match(await app.text("#minutes"), /Live|Timetable/);
  assert.equal(await page.locator("#dial .bus text").first().textContent(), "14א");
  await page.getByRole("radio", { name: /^14 / }).check({ force: true });
  assert.equal(await app.text(".code"), "Stop 37145");
  assert.equal(new URL(page.url()).hash, "#14-37145");
  await page.goto("about:blank");
  await page.goto(PAGE);
  assert.equal(await app.text(".code"), "Stop 37145", "remembered on the next visit");
  await app.close();
});

test("choosing a stop: search in English, Hebrew and by number, then by keyboard", async () => {
  const app = await open({ width: 1280, height: 800 }), { page } = app;
  const change = page.getByRole("button", { name: "Change stop" }), find = page.getByLabel("Street, place or stop number"), rows = page.locator("#results button");
  await change.click();
  assert.equal(await rows.count(), 49, "every stop of this direction, without the unused last pole");
  for (const [words, code] of [["oshiyot", "33988"], ["אושיות", "33988"], ["33988", "33988"], ["bar lev mouksey", "36410"], ["בי״ס רמת", "30438"], ["ya'akov peri sportek", "30697"]]) {
    await find.fill(words);
    assert.ok((await rows.allInnerTexts()).some((text) => text.includes(code)), words);
  }
  await find.fill("dizengoff");
  assert.match(await app.text("#results"), /No stop on line 14 matches “dizengoff”\. Try/);
  await page.keyboard.press("Escape");
  assert.ok(!(await page.locator("#picker").isVisible()));
  assert.equal(await page.evaluate(() => document.activeElement.id), "change", "focus goes back to the button");
  await page.keyboard.press("Enter");
  await page.keyboard.type("oshiyot");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  assert.equal(await app.text("#stop-name"), "Oshiyot Terminal");
  assert.equal(await page.evaluate(() => document.activeElement.id), "change");
  await app.close();
});

test("location: sorts by distance, and explains a refusal", async () => {
  const app = await open({ geolocation: { latitude: 31.8925, longitude: 34.8135 }, permissions: ["geolocation"] }), { page } = app;
  await page.getByRole("button", { name: "Change stop" }).click();
  await page.getByRole("button", { name: "Sort by distance from me" }).click();
  await page.getByText("Closest stops first").waitFor();
  assert.match(await page.locator("#results button").first().innerText(), /Binyamin/);
  assert.equal(await page.locator("#results section").count(), 2, "both directions");
  await app.close();
  const refused = await open();
  await refused.page.evaluate(() => { navigator.geolocation.getCurrentPosition = (_, no) => no({ code: 1 }); });
  await refused.page.getByRole("button", { name: "Change stop" }).click();
  await refused.page.getByRole("button", { name: "Sort by distance from me" }).click();
  assert.match(await refused.text("#near-note"), /Location is blocked for this page\. Allow it/);
  await refused.close();
});

test("nearest stop to me: picks it for both directions, marks you on the map, and leaves the stop alone when it cannot help", async () => {
  const near = { latitude: 31.8925, longitude: 34.8135 }, app = await open({ geolocation: near, permissions: ["geolocation"] }), { page } = app;
  const go = async () => { await page.getByRole("button", { name: "Nearest stop to me" }).click(); await page.waitForFunction(() => !document.getElementById("locate").hasAttribute("aria-busy")); };
  const best = (d) => Engine.nearestStop(d, { lat: near.latitude, lon: near.longitude }).stop.code;
  assert.equal(await page.locator("#map .me").getAttribute("visibility"), "hidden");
  await go();
  assert.equal(await app.text(".code"), `Stop ${best(route[0])}`);
  assert.match(await app.text("#locate-note"), /^This stop is about \d+ m from you\.$/);
  assert.equal(await page.locator("#map .me").getAttribute("visibility"), "visible");
  const [map, dot] = [await page.locator("#map").boundingBox(), await page.locator("#map .me circle").boundingBox()];
  assert.ok(dot.x > map.x && dot.x + dot.width < map.x + map.width && dot.y > map.y && dot.y + dot.height < map.y + map.height, "you are inside the map");
  await page.getByRole("radio", { name: /14א/ }).check({ force: true });
  assert.equal(await app.text(".code"), `Stop ${best(route[1])}`);
  assert.equal(await page.locator("#locate-note").textContent(), "", "the note belonged to the other stop");
  await app.context.setGeolocation({ latitude: 32.08, longitude: 34.78 });
  await go();
  assert.equal(await app.text(".code"), `Stop ${best(route[1])}`);
  assert.match(await app.text("#locate-note"), /^You are \d+\.\d km from the closest stop, so your stop has not changed\.$/);
  await app.context.setGeolocation({ ...near, accuracy: 2000 });
  await go();
  assert.match(await app.text("#locate-note"), /only accurate to about 2\.0 km/);
  await page.evaluate(() => { navigator.geolocation.getCurrentPosition = (_, no) => no({ code: 1 }); });
  await go();
  assert.match(await app.text("#locate-note"), /Location is blocked for this page/);
  await app.close();
});

test("map: views, zoom, drag, arrow keys and picking a stop", async () => {
  const app = await open({ width: 1280, height: 900 }), { page } = app;
  const where = () => page.locator("#map .ground").getAttribute("transform"), pressed = () => page.locator("[data-view][aria-pressed=true]").allInnerTexts();
  assert.deepEqual(await pressed(), ["Whole loop"]);
  for (const name of ["Next bus", "My stop", "Whole loop"]) {
    const before = await where();
    await page.getByRole("button", { name }).click();
    await app.pass(200);
    assert.notEqual(await where(), before, name);
    assert.deepEqual(await pressed(), [name]);
  }
  for (const name of ["Zoom in", "Zoom out"]) {
    const before = await where();
    await page.getByRole("button", { name }).click();
    assert.notEqual(await where(), before, name);
    if (name === "Zoom in") assert.deepEqual(await pressed(), [], "no preset is showing after a manual change");
  }
  await page.getByRole("button", { name: "My stop" }).click();
  const box = await page.locator("#map").boundingBox(), middle = [box.x + box.width / 2, box.y + box.height / 2];
  await page.mouse.move(middle[0] + 60, middle[1] + 60);
  await page.mouse.down();
  await page.mouse.move(middle[0] - 40, middle[1] + 20, { steps: 5 });
  await page.mouse.up();
  assert.deepEqual(await pressed(), []);
  assert.ok(await page.locator("#picked").isHidden(), "a drag does not pick a stop");
  await page.locator("#sheet").focus();
  for (const key of ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "+", "-"]) {
    const before = await where();
    await page.keyboard.press(key);
    assert.notEqual(await where(), before, key);
  }
  await page.getByRole("button", { name: "My stop" }).click();
  const dot = await page.locator("#map .stops circle").nth(23).boundingBox();
  await page.mouse.click(dot.x + dot.width / 2, dot.y + dot.height / 2);
  assert.match(await app.text("#picked-name"), /City Market.*31099/s);
  await page.getByRole("button", { name: "Make this my stop" }).click();
  assert.equal(await app.text(".code"), "Stop 31099");
  assert.ok(await page.locator("#picked").isHidden());
  await app.close();
  const quiet = await open({ scenario: "empty" });
  assert.ok(await quiet.page.getByRole("button", { name: "Next bus" }).isDisabled(), "nothing to follow without a live bus");
  await quiet.close();
});

test("two fingers zoom the map and one finger still scrolls the page", async () => {
  const app = await open(), { page } = app;
  assert.equal(await page.locator("#map").evaluate((e) => getComputedStyle(e).touchAction), "pan-y");
  const scale = async () => +(await page.locator("#map .ground").getAttribute("transform")).match(/scale\(([\d.]+)\)/)[1];
  const before = await scale();
  await page.locator("#map").evaluate((svg) => {
    const b = svg.getBoundingClientRect(), at = (id, x, type) => svg.dispatchEvent(new PointerEvent(type, { pointerId: id, pointerType: "touch", clientX: b.left + x, clientY: b.top + 120, bubbles: true }));
    svg.setPointerCapture = () => {};
    at(1, 150, "pointerdown"); at(2, 200, "pointerdown");
    for (let i = 1; i <= 10; i++) { at(1, 150 - 5 * i, "pointermove"); at(2, 200 + 5 * i, "pointermove"); }
    at(1, 100, "pointerup"); at(2, 250, "pointerup");
  });
  assert.ok(await scale() > before * 2, `${before} to ${await scale()}`);
  await app.close();
});

test("the stop list opens up and folds back", async () => {
  const app = await open(), { page } = app, more = page.locator("#all-stops");
  const few = await page.locator("#stops li").count();
  await more.click();
  assert.equal(await page.locator("#stops li").count(), 50);
  assert.equal(await more.getAttribute("aria-expanded"), "true");
  assert.equal(await more.innerText(), "Show fewer stops");
  await more.click();
  assert.equal(await page.locator("#stops li").count(), few);
  const times = await page.locator("#stops time").allInnerTexts();
  assert.deepEqual(times, [...times].sort(), "times only go up");
  await app.close();
});

test("timetable: day tabs, today marked", async () => {
  const app = await open(), { page } = app, tabs = page.locator("#days button");
  assert.deepEqual(await tabs.allInnerTexts(), ["Sunday to Thursday (today)", "Friday"]);
  assert.equal(await page.locator("#hours .next").innerText(), "02");
  await tabs.nth(1).click();
  assert.equal(await page.locator("#hours dd span").count(), 21);
  assert.equal(await page.locator("#hours .next").count(), 0);
  assert.match(await app.text("#times-note"), /No buses on Saturday/);
  await app.close();
});

test("a feed whose own timetable is blank never replaces ours", async () => {
  const app = await open({ at: "2026-12-28 15:26", scenario: "empty", rides: Array(92).fill({ gtfs_route__line_ref: 42026, start_time: null }) });
  await app.page.evaluate(() => localStorage.setItem("line14.day", '{"date":"2026-12-28","sides":{"1":[null],"2":[null]}}'));
  await app.page.reload();
  await app.pass(65_000);
  assert.match(await app.text("#lead"), /^Due at 15:\d\d by the timetable$/);
  assert.ok(app.asked.every((q) => q.table === "siri_vehicle_locations"));
  await app.close();
});

test("the time keeps moving for ten minutes without touching the page", async () => {
  const app = await open(), seen = new Set();
  for (let i = 0; i < 20; i++) { await app.pass(30_000); seen.add(await app.text("#minutes")); assert.match(await app.text("#minutes"), /Live/); }
  assert.ok(seen.size >= 9, `${seen.size} different readings`);
  await app.close();
});

test("light and dark: follows the device, can be overridden, and is remembered", async () => {
  const app = await open({ colorScheme: "dark" }), { page } = app, paper = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  assert.equal(await paper(), "rgb(10, 23, 17)");
  await page.getByRole("radio", { name: "Light" }).check();
  assert.equal(await paper(), "rgb(255, 255, 255)");
  await page.reload();
  assert.equal(await paper(), "rgb(255, 255, 255)");
  assert.ok(await page.getByRole("radio", { name: "Light" }).isChecked());
  await page.getByRole("radio", { name: "Same as device" }).check();
  assert.equal(await paper(), "rgb(10, 23, 17)");
  await app.close();
});

/* Every visible piece of text against the first solid background behind it. */
function paleText() {
  const parse = (c) => { const n = c.match(/[\d.]+/g).map(Number); return { rgb: n.slice(0, 3), a: n[3] ?? 1 }; };
  const light = (rgb) => rgb.map((v) => { const c = v / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const out = [], seen = new Set(), walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode, e = node.parentElement;
    if (!node.textContent.trim() || seen.has(e) || e.closest("svg, script, noscript, .hidden, [hidden]") || !e.getClientRects().length) continue;
    seen.add(e);
    const style = getComputedStyle(e);
    let b = e, back = null;
    if (e.closest("#minutes")) back = parse(getComputedStyle(document.querySelector(".pith")).fill).rgb;
    while (!back && b) { const c = parse(getComputedStyle(b).backgroundColor); if (c.a === 1) back = c.rgb; b = b.parentElement; }
    const [x, y] = [light(parse(style.color).rgb), light(back)], ratio = (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
    const size = parseFloat(style.fontSize), large = size >= 24 || (size >= 18.66 && +style.fontWeight >= 700);
    if (ratio < (large ? 3 : 4.5)) out.push(`${ratio.toFixed(2)} ${node.textContent.trim().slice(0, 40)}`);
  }
  return { checked: seen.size, out };
}

for (const colorScheme of ["light", "dark"]) {
  test(`${colorScheme}: every text has enough contrast, on the page and in the picker`, async () => {
    const app = await open({ colorScheme }), { page } = app;
    for (const step of [null, "picker"]) {
      if (step) await page.getByRole("button", { name: "Change stop" }).click();
      const { checked, out } = await page.evaluate(paleText);
      assert.ok(checked > 60, `${checked} texts`);
      assert.deepEqual(out, []);
    }
    await app.close();
  });
}

for (const width of [320, 360, 390, 600, 700, 820, 1024, 1080, 1280, 1920]) {
  test(`layout at ${width}px: nothing sticks out, every control is big enough to tap`, async () => {
    const app = await open({ width, height: width < 700 ? 700 : 900, hash: "#14-34576" }), { page } = app;
    await page.locator("#all-stops").click();
    for (const step of ["page", "picker"]) {
      if (step === "picker") await page.getByRole("button", { name: "Change stop" }).click();
      const found = await page.evaluate(() => {
        const root = document.querySelector("dialog[open]") ?? document.body, wide = document.documentElement.clientWidth, bad = [];
        if (document.documentElement.scrollWidth > wide) bad.push(`page is ${document.documentElement.scrollWidth} wide`);
        for (const e of root.querySelectorAll("h1, h2, h3, p, button, li, label, dt, dd, legend, time, input")) {
          if (!e.checkVisibility() || e.closest(".hidden")) continue;
          const b = e.getBoundingClientRect();
          if (b.right > wide + 1 || b.left < -1) bad.push(`${e.tagName} sticks out: ${e.textContent.trim().slice(0, 30)}`);
          if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== "inline" && !e.closest(".sheet")) bad.push(`${e.tagName} is clipped: ${e.textContent.trim().slice(0, 30)}`);
          const target = e.tagName === "BUTTON" ? b : e.tagName === "LABEL" && e.querySelector("input") ? b : null;
          if (target && (target.height < 43.9 || target.width < 43.9)) bad.push(`${Math.round(target.width)} x ${Math.round(target.height)} target: ${e.textContent.trim().slice(0, 30)}`);
        }
        return bad;
      });
      assert.deepEqual(found, []);
    }
    await app.close();
  });
}

test("text at twice the size still fits a phone", async () => {
  const app = await open(), { page } = app;
  await page.addStyleTag({ content: "html { font-size: 200% }" });
  const wide = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
  assert.equal(wide[0], wide[1]);
  await app.close();
});

test("it also works opened straight from disk", async () => {
  const context = await browser.newContext(), page = await context.newPage(), errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route(`${API}**`, (r) => r.fulfill({ status: 503, body: "" }));
  await page.goto(built.href);
  assert.notEqual(await page.locator("#lead").innerText(), "");
  assert.equal(await page.locator("#dial .full path:not(.pulp)").count(), 12);
  assert.deepEqual(errors, []);
  await context.close();
});

test("page basics: language, one main heading, landmarks, names on every control, no long dashes", async () => {
  const app = await open(), { page } = app;
  const facts = await page.evaluate(() => ({
    lang: document.documentElement.lang,
    h1: document.querySelectorAll("h1").length,
    main: document.querySelectorAll("main").length,
    zoom: document.querySelector("meta[name=viewport]").content,
    ids: [...document.querySelectorAll("[id]")].map((e) => e.id).filter((id, i, all) => all.indexOf(id) !== i),
    nameless: [...document.querySelectorAll("button, input, a")].filter((e) => !(e.textContent.trim() || e.getAttribute("aria-label") || e.labels?.length)).map((e) => e.outerHTML.slice(0, 80)),
    arrows: [...document.querySelectorAll("button:enabled, a, input")].filter((e) => getComputedStyle(e).cursor !== "pointer" && !["find"].includes(e.id)).map((e) => e.id || e.textContent.trim()),
    text: document.body.innerText,
  }));
  assert.equal(facts.lang, "en");
  assert.equal(facts.h1, 1);
  assert.equal(facts.main, 1);
  assert.doesNotMatch(facts.zoom, /user-scalable|maximum-scale/);
  assert.deepEqual(facts.ids, [], "no id is used twice");
  assert.deepEqual(facts.nameless, []);
  assert.deepEqual(facts.arrows, [], "every control shows a hand");
  assert.doesNotMatch(facts.text, /\u2014/);
  await app.close();
});

test("keyboard: tab reaches every control in reading order, always with a visible ring", async () => {
  const app = await open({ width: 1280, height: 900 }), { page } = app, seen = [];
  for (let i = 0; i < 30; i++) {
    await page.keyboard.press("Tab");
    const at = await page.evaluate(() => {
      const e = document.activeElement;
      if (!e || e === document.body) return null;
      const ringed = e.name === "way" ? e.nextElementSibling : e;
      return { who: e.id || e.name || e.dataset.view || e.textContent.trim().slice(0, 24), ring: parseFloat(getComputedStyle(ringed).outlineWidth) >= 3 && getComputedStyle(ringed).outlineStyle !== "none" };
    });
    if (!at) break;
    seen.push(at);
  }
  assert.deepEqual(seen.filter((s) => !s.ring), []);
  assert.deepEqual(seen.map((s) => s.who), ["way", "change", "locate", "refresh", "loop", "stop", "bus", "sheet", "closer", "wider", "all-stops", "Sunday to Thursday (toda", "Friday", "theme", "Open Bus Stride API", "Hasadna", "OpenStreetMap"]);
  await app.close();
});

test("with motion allowed, a new position slides in and ends up in the right place", async () => {
  const app = await open({ reducedMotion: "no-preference" }), { page } = app;
  const place = () => page.locator("#dial .bus.next").getAttribute("transform");
  const before = await place();
  await app.pass(60_000);
  assert.notEqual(await place(), before);
  const settled = await place();
  await page.waitForTimeout(50);
  assert.equal(await place(), settled);
  await app.close();
});

});
