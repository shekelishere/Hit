import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { client, createDatabase, OWNER, person, startServer } from "./helpers.mjs";

const PAST = "2020-01-01T00:00:00";
let db, open, closed, vercel, qa, defaults;

before(async () => {
  db = await createDatabase("t_cutoff");
  // The same database seen before and after the deadline.
  [open, closed, vercel, qa, defaults] = await Promise.all([
    startServer(db.url),
    startServer(db.url, { GAME_STARTS_AT: PAST }),
    startServer(db.url, { GAME_STARTS_AT: PAST, ALLOW_CUTOFF_OVERRIDE: "true", VERCEL_ENV: "production" }),
    startServer(db.url, { GAME_STARTS_AT: PAST, ALLOW_CUTOFF_OVERRIDE: "true" }),
    startServer(db.url, { GAME_STARTS_AT: "", GAME_TIMEZONE: "" }),
  ]);
});
after(async () => {
  await Promise.all([open, closed, vercel, qa, defaults].map((server) => server?.stop()));
  await db?.close();
});

test("by default the game starts at midnight on 1.1.2027 in Jerusalem", async () => {
  const { game } = await client(defaults.origin).state();
  assert.equal(game.startsAt, "2026-12-31T22:00:00.000Z");
});

test("after the cutoff: no sign-up, no word, but locked players keep theirs", async () => {
  const locked = person("ותיק");
  const late = person("מאחר");
  const early = client(open.origin);
  await early.signUp(locked);
  await early.claim();
  await db.finishReveals();
  const { word } = (await early.state()).me;
  await client(open.origin).signUp(late);

  const stranger = await client(closed.origin).signUp(person("זר"));
  assert.equal(stranger.status, 403);
  assert.equal(stranger.body.message, "המשחק כבר התחיל");

  const lateClient = client(closed.origin);
  assert.equal((await lateClient.signIn(late)).status, 200);
  const refused = await lateClient.claim();
  assert.equal(refused.status, 403);
  assert.equal(refused.body.message, "המשחק כבר התחיל");
  const lateState = await lateClient.state();
  assert.equal(lateState.me.word, null);
  assert.equal(lateState.players, null);

  const returning = client(closed.origin);
  await returning.signIn(locked);
  const state = await returning.state();
  assert.equal(state.me.word, word);
  assert.ok(state.players.length >= 2);
  assert.equal((await returning.claim()).body.me.word, word);

  // Deleting a word after the cutoff doesn't reopen the draw.
  const boss = client(closed.origin);
  await boss.signIn(OWNER);
  await boss.send("PATCH", `owner/players/${state.me.id}`, { word: null });
  assert.equal((await returning.claim()).status, 403);
});

test("the QA override works in testing and is ignored on Vercel production", async () => {
  const late = person("בודק");
  await client(open.origin).signUp(late);
  const boss = client(qa.origin);
  await boss.signIn(OWNER);
  assert.equal((await boss.send("PUT", "owner/cutoff", { override: "open" })).body.game.open, true);

  // The override is now stored as "open", and the other deployments still refuse.
  for (const server of [vercel, closed]) {
    const player = client(server.origin);
    await player.signIn(late);
    assert.equal((await player.state()).game.open, false);
    assert.equal((await player.claim()).status, 403);
  }
  const player = client(qa.origin);
  await player.signIn(late);

  await boss.send("PUT", "owner/cutoff", { override: "closed" });
  assert.equal((await player.claim()).status, 403);
  await boss.send("PUT", "owner/cutoff", { override: "open" });
  assert.equal((await player.claim()).status, 200);
});

test("a claim is refused the moment the clock passes the cutoff", async () => {
  const [{ at }] = await db.query("SELECT to_char(now() AT TIME ZONE 'UTC' + interval '4 seconds', 'YYYY-MM-DD\"T\"HH24:MI:SS.MS') AS at");
  const server = await startServer(db.url, { GAME_STARTS_AT: at, GAME_TIMEZONE: "UTC" });
  try {
    const [inTime, tooLate] = [client(server.origin), client(server.origin)];
    await inTime.signUp(person("בזמן"));
    await tooLate.signUp(person("באיחור"));
    assert.equal((await inTime.claim()).status, 200);
    const { game } = await tooLate.state();
    await new Promise((resolve) => setTimeout(resolve, Date.parse(game.startsAt) - Date.parse(game.now) + 20));
    assert.equal((await tooLate.claim()).status, 403);
    // The word drawn just before midnight is still revealed after it.
    await db.finishReveals();
    assert.ok((await inTime.state()).me.word);
  } finally {
    await server.stop();
  }
});
