import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { client, createDatabase, OWNER, person, startServer } from "./helpers.mjs";

let db, server;
before(async () => {
  db = await createDatabase("t_open");
  server = await startServer(db.url);
});
after(async () => {
  await server?.stop();
  await db?.close();
});

const join = async (name) => {
  const player = client(server.origin);
  assert.equal((await player.signUp(person(name))).status, 200);
  return player;
};
const owner = async () => {
  const boss = client(server.origin);
  assert.equal((await boss.signIn(OWNER)).status, 200);
  return boss;
};

test("sign-up validates input and refuses a taken full name, however it is typed", async () => {
  const guest = client(server.origin);
  const bad = await guest.signUp({ firstName: " ", lastName: "123", password: "123" });
  assert.equal(bad.status, 400);
  assert.deepEqual(Object.keys(bad.body.fields), ["firstName", "lastName", "password"]);

  const created = await guest.signUp(person("ג'וני"));
  assert.match(created.setCookie, /HttpOnly/i);
  assert.match(created.setCookie, /SameSite=lax/i);

  const again = await client(server.origin).signUp(person("  ג׳וני ", "\u200fכהן"));
  assert.equal(again.body.code, "NAME_TAKEN");
});

test("wrong password is refused, right password returns the same word", async () => {
  const player = await join("רותם");
  await player.claim();
  await db.finishReveals();
  const { word } = (await player.state()).me;

  const other = client(server.origin);
  assert.equal((await other.signIn({ ...person("רותם"), password: "wrong-one" })).status, 401);
  assert.equal((await other.state()).me, null);
  assert.equal((await other.signIn(person("רותם"))).status, 200);
  assert.equal((await other.state()).me.word, word);
});

test("a word is locked by the first claim and stays hidden until the reveal ends", async () => {
  const player = await join("נועם");
  const claims = await Promise.all([player.claim(), player.claim(), player.claim()]);
  const [{ word }] = await db.query("SELECT word FROM players WHERE first_name = 'נועם'");
  assert.ok(word);

  for (const claim of claims) {
    assert.equal(claim.status, 200);
    assert.equal(claim.body.me.word, null);
    assert.equal(claim.body.players, null);
    assert.ok(!JSON.stringify(claim.body).includes(word));
  }
  const { game, me } = claims[0].body;
  const wait = Date.parse(me.revealAt) - Date.parse(game.now);
  assert.ok(wait > 25_000 && wait <= 30_100, `reveal in ${wait}ms`);

  await db.finishReveals();
  assert.equal((await player.state()).me.word, word);
  await player.claim();
  assert.equal((await player.state()).me.word, word);
});

test("players claiming at the same moment get different words", async () => {
  const players = await Promise.all(Array.from({ length: 12 }, (_, i) => join(`שחקן ${"אבגדהוזחטיכל"[i]}`)));
  await Promise.all(players.map((player) => player.claim()));
  const [{ total, different }] = await db.query(
    "SELECT count(word)::int AS total, count(DISTINCT word)::int AS different FROM players",
  );
  assert.ok(total >= 12);
  assert.equal(different, total);
});

test("the board opens only once your own word is revealed", async () => {
  const waiting = await join("אורי");
  assert.equal((await waiting.state()).players, null);
  assert.equal((await client(server.origin).state()).players, null);
  await waiting.claim();
  await db.finishReveals();
  const { players } = await waiting.state();
  assert.ok(players.some((p) => p.name === "אורי כהן" && p.word));
  assert.ok(!players.some((p) => p.name.startsWith(OWNER.firstName)));
});

test("owner routes are closed to guests and players", async () => {
  const player = await join("טל");
  const [{ id }] = await db.query("SELECT id FROM players WHERE first_name = 'טל'");
  for (const [who, status] of [[client(server.origin), 401], [player, 403]]) {
    assert.equal((await who.send("GET", "owner/state")).status, status);
    assert.equal((await who.send("PATCH", `owner/players/${id}`, { word: "גזר" })).status, status);
    assert.equal((await who.send("PUT", "owner/cutoff", { override: "open" })).status, status);
    assert.equal((await who.send("POST", `owner/players/${id}/password`)).status, status);
  }
});

test("owner changes a word and toggles disqualification, and players see it", async () => {
  const player = await join("מאיה");
  await player.claim();
  await db.finishReveals();
  const { id } = (await player.state()).me;
  const boss = await owner();

  assert.equal((await boss.send("PATCH", `owner/players/${id}`, { word: "<b>" })).status, 400);
  assert.equal((await boss.send("PATCH", `owner/players/999999`, { word: "גזר" })).status, 404);
  assert.equal((await boss.send("PATCH", `owner/players/${id}`, { word: " גזר  לבן " })).status, 200);
  await boss.send("PATCH", `owner/players/${id}`, { disqualified: true });

  let state = await player.state();
  assert.equal(state.me.word, "גזר לבן");
  assert.equal(state.me.disqualified, true);
  assert.equal(state.players.find((p) => p.id === id).disqualified, true);

  await boss.send("PATCH", `owner/players/${id}`, { disqualified: false });
  state = await player.state();
  assert.equal(state.me.disqualified, false);

  const log = await db.query("SELECT action FROM owner_actions WHERE player_id = $1 ORDER BY id", [id]);
  assert.deepEqual(log.map((row) => row.action), ["set_word", "disqualify", "reinstate"]);
});

test("owner deletes a word and the player draws a different one", async () => {
  const player = await join("חוזרת");
  await player.claim();
  await db.finishReveals();
  const { id, word } = (await player.state()).me;
  const boss = await owner();

  // Leave the deleted word as the only one nobody holds, so a plain draw would pick it again.
  const { WORDS } = await import("../lib/words.ts");
  const fillers = WORDS.filter((w) => w !== word);
  const held = new Set((await db.query("SELECT word FROM players WHERE word IS NOT NULL")).map((row) => row.word));
  const spare = fillers.find((w) => !held.has(w));
  await db.query(
    `INSERT INTO players (first_name, last_name, name_key, password_hash, word, word_assigned_at)
     SELECT 'מילוי', w, 'filler ' || w, '', w, now() FROM unnest($1::text[]) w`,
    [fillers],
  );
  assert.equal((await boss.send("PATCH", `owner/players/${id}`, { word: null })).status, 200);
  const cleared = await player.state();
  assert.equal(cleared.me.word, null);
  assert.equal(cleared.me.revealAt, null);
  assert.equal(cleared.players, null);

  await db.query("DELETE FROM players WHERE name_key = $1", [`filler ${spare}`]);
  assert.equal((await player.claim()).status, 200);
  await db.finishReveals();
  assert.equal((await player.state()).me.word, spare);
  await db.query("DELETE FROM players WHERE name_key LIKE 'filler %'");

  const log = await db.query("SELECT action, old_value FROM owner_actions WHERE player_id = $1", [id]);
  assert.deepEqual(log, [{ action: "clear_word", old_value: word }]);
});

test("owner resets a forgotten password: the new one works, the old one and old sessions don't", async () => {
  const player = await join("שכחן");
  await player.claim();
  await db.finishReveals();
  const { id, word } = (await player.state()).me;
  const again = client(server.origin);
  for (let i = 0; i < 9; i++) await again.signIn({ ...person("שכחן"), password: "forgotten" });
  assert.equal((await again.signIn(person("שכחן"))).status, 429);

  const boss = await owner();
  const reset = await boss.send("POST", `owner/players/${id}/password`);
  assert.equal(reset.status, 200);
  const { password } = reset.body;
  assert.match(password, /^[a-z2-9]{4}(-[a-z2-9]{4}){2}$/);
  assert.equal((await player.state()).me, null);
  assert.equal((await again.signIn(person("שכחן"))).status, 401);
  assert.equal((await again.signIn({ ...person("שכחן"), password })).status, 200);
  assert.equal((await again.state()).me.word, word);

  const log = await db.query("SELECT * FROM owner_actions WHERE player_id = $1", [id]);
  assert.equal(log.length, 1);
  assert.equal(log[0].action, "reset_password");
  assert.ok(!JSON.stringify(log).includes(password));

  const ownerId = (await boss.state()).me.id;
  assert.equal((await boss.send("POST", `owner/players/${ownerId}/password`)).body.code, "OWNER_PASSWORD");
  assert.equal((await boss.send("POST", "owner/players/999999/password")).status, 404);
  assert.equal((await client(server.origin).signIn(OWNER)).status, 200);
});

test("nobody can take the owner's name, and a squatter loses it", async () => {
  const guest = client(server.origin);
  assert.equal((await guest.signUp({ ...OWNER, password: "not-the-owner" })).status, 409);
  assert.equal((await guest.signIn({ ...OWNER, password: "not-the-owner" })).status, 401);

  // Someone registered the name before the owner was configured, and is still signed in.
  const squatter = await join("פולש");
  await db.query("DELETE FROM owner_actions; ");
  await db.query("DELETE FROM players WHERE name_key = 'דנה המנהלת'");
  await db.query("UPDATE players SET name_key = 'דנה המנהלת' WHERE first_name = 'פולש'");
  assert.equal((await squatter.state()).me.isOwner, false);
  await owner();
  assert.equal((await squatter.state()).me, null);
});

test("the cutoff override is off unless enabled", async () => {
  const boss = await owner();
  assert.equal((await boss.send("PUT", "owner/cutoff", { override: "closed" })).body.code, "OVERRIDE_DISABLED");
});

test("cross-site writes are refused and password guessing is throttled", async () => {
  const guest = client(server.origin);
  const forged = await guest.send("POST", "auth/sign-out", {}, { "sec-fetch-site": "cross-site" });
  assert.equal(forged.status, 403);

  const guess = (name) => guest.signIn({ ...person(name), password: "guess-guess" });
  const statuses = [];
  for (let i = 0; i < 10; i++) statuses.push((await guess("קורבן")).status);
  assert.deepEqual(statuses, [...Array(8).fill(401), 429, 429]);

  const parallel = await Promise.all(Array.from({ length: 20 }, () => guess("יעד")));
  assert.ok(parallel.filter((r) => r.status === 401).length <= 8);

  // Refused attempts aren't counted, so the wait ends 15 minutes after the eighth guess.
  const [{ count }] = await db.query("SELECT count(*)::int AS count FROM auth_attempts WHERE key LIKE '%:קורבן כהן' AND key LIKE 'in:%:%'");
  assert.equal(count, 8);
});
