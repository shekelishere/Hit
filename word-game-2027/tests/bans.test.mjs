import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { client, createDatabase, OWNER, person, startServer } from "./helpers.mjs";

let db, server;
before(async () => {
  db = await createDatabase("t_bans");
  server = await startServer(db.url);
});
after(async () => {
  await server?.stop();
  await db?.close();
});

const from = (ip) => client(server.origin, { "x-real-ip": ip });
const ownerState = async (boss) => (await boss.send("GET", "owner/state")).body;
const join = async (name, ip) => {
  const player = from(ip);
  assert.equal((await player.signUp(person(name))).status, 200);
  return { player, id: (await player.state()).me.id };
};

test("a blocked address loses access until the owner lifts the block", async () => {
  const { player, id } = await join("חסום", "203.0.113.5");
  const neighbour = (await join("שכן", "203.0.113.5")).player;
  const other = (await join("אחר", "203.0.113.6")).player;
  const boss = from("198.51.100.1");
  await boss.signIn(OWNER);
  const ban = (who, ip) => who.send("POST", `owner/players/${id}/ban`, { ip });

  assert.equal((await ban(other, "203.0.113.5")).status, 403);
  assert.equal((await ban(boss, "203.0.113.99")).body.code, "IP_CHANGED");
  assert.equal((await boss.send("POST", "owner/players/999999/ban", { ip: "203.0.113.5" })).status, 404);
  const { body } = await ban(boss, "203.0.113.5");
  assert.deepEqual(body.bans.map(({ ip, player: name }) => [ip, name]), [["203.0.113.5", "חסום כהן"]]);
  await ban(boss, "203.0.113.5");

  for (const blocked of [player, neighbour, from("203.0.113.5")]) {
    const state = await blocked.state();
    assert.deepEqual([state.banned, state.me, state.players], [true, null, null]);
  }
  assert.equal((await player.claim()).body.code, "BANNED");
  assert.equal((await from("203.0.113.5").signIn(person("חסום"))).body.code, "BANNED");
  assert.equal((await from("203.0.113.5").signUp(person("חדש"))).body.code, "BANNED");
  assert.equal((await other.state()).banned, false);
  assert.equal((await other.claim()).status, 200);

  // The owner can get in from the blocked network and lift the block.
  const trapped = from("203.0.113.5");
  assert.equal((await trapped.signIn({ ...OWNER, password: "wrong-password" })).status, 401);
  assert.equal((await trapped.signIn(OWNER)).status, 200);
  assert.equal((await trapped.state()).banned, false);
  const lifted = await trapped.send("DELETE", `owner/bans/${body.bans[0].id}`);
  assert.deepEqual([lifted.status, lifted.body.bans], [200, []]);
  assert.equal((await player.state()).me.id, id);
  assert.equal((await player.claim()).status, 200);
  assert.equal((await player.send("DELETE", "owner/bans/1")).status, 403);

  const log = await db.query("SELECT action, old_value, new_value FROM owner_actions ORDER BY id");
  assert.deepEqual(log, [
    { action: "ban_ip", old_value: null, new_value: "203.0.113.5" },
    { action: "unban_ip", old_value: "203.0.113.5", new_value: null },
  ]);
});

test("a blocked player is hidden from the board, and others on the same network are not", async () => {
  const { player: target, id } = await join("מוסתר", "203.0.113.30");
  const { player: neighbour, id: neighbourId } = await join("גר איתו", "203.0.113.30");
  const { player: viewer } = await join("צופה", "203.0.113.31");
  for (const player of [target, neighbour, viewer]) await player.claim();
  await db.finishReveals();
  const onBoard = async (who, headers) =>
    (await who.send("GET", "state", undefined, headers)).body.players.map((p) => p.id);
  assert.ok((await onBoard(viewer)).includes(id));

  const boss = from("198.51.100.1");
  await boss.signIn(OWNER);
  const { bans } = (await boss.send("POST", `owner/players/${id}/ban`, { ip: "203.0.113.30" })).body;
  assert.deepEqual([(await onBoard(viewer)).includes(id), (await onBoard(viewer)).includes(neighbourId)], [false, true]);
  // Switching networks gets them back in, but not back on the board.
  assert.ok(!(await onBoard(target, { "x-real-ip": "203.0.113.32" })).includes(id));
  assert.ok((await ownerState(boss)).players.some((p) => p.id === id && p.word));

  await boss.send("DELETE", `owner/bans/${bans[0].id}`);
  assert.ok((await onBoard(viewer)).includes(id));
});

test("the owner can't block their own network or their own account", async () => {
  const { id } = await join("בבית", "198.51.100.7");
  const boss = from("198.51.100.7");
  await boss.signIn(OWNER);
  const own = (await ownerState(boss)).players.find((p) => p.isOwner);
  for (const target of [id, own.id]) {
    const refused = await boss.send("POST", `owner/players/${target}/ban`, { ip: "198.51.100.7" });
    assert.equal(refused.body.code, "OWNER_IP");
  }
  assert.deepEqual((await ownerState(boss)).bans, []);
});

test("the stored address follows the player, and an IPv6 block covers the whole network", async () => {
  const { player, id } = await join("נייד", "203.0.113.20");
  const boss = from("198.51.100.1");
  await boss.signIn(OWNER);
  await player.send("GET", "state", undefined, { "x-real-ip": "2001:db8:0:7::1" });
  const { ip } = (await ownerState(boss)).players.find((p) => p.id === id);
  assert.equal(ip, "2001:db8:0:7::/64");
  assert.equal((await boss.send("POST", `owner/players/${id}/ban`, { ip })).status, 200);
  assert.equal((await from("2001:0db8:0000:0007:aaaa:bbbb:cccc:dddd").state()).banned, true);
  assert.equal((await from("2001:db8:0:8::1").state()).banned, false);
  // Players never receive addresses.
  assert.ok(!JSON.stringify(await player.state()).includes("203.0.113"));
});
