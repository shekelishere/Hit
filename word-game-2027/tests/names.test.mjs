import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { client, createDatabase, OWNER, person, startServer } from "./helpers.mjs";

const RENAMED = { firstName: "שקל", lastName: "", password: OWNER.password };
let db, first, second;
before(async () => {
  db = await createDatabase("t_names");
  // The same database before and after the owner's name is changed in the environment.
  [first, second] = await Promise.all([
    startServer(db.url),
    startServer(db.url, { OWNER_FIRST_NAME: RENAMED.firstName, OWNER_LAST_NAME: "" }),
  ]);
});
after(async () => {
  await Promise.all([first?.stop(), second?.stop()]);
  await db?.close();
});

test("owner renames a player, who then signs in with the new name", async () => {
  const player = client(first.origin);
  await player.signUp(person("עומר", "ח"));
  await client(first.origin).signUp(person("נועה", "לוי"));
  const { id } = (await player.state()).me;
  const boss = client(first.origin);
  await boss.signIn(OWNER);
  const rename = (who, target, firstName, lastName) =>
    who.send("PUT", `owner/players/${target}/name`, { firstName, lastName });

  assert.equal((await rename(player, id, "עומר", "חדש")).status, 403);
  assert.deepEqual(Object.keys((await rename(boss, id, "", "<b>")).body.fields), ["firstName", "lastName"]);
  assert.equal((await rename(boss, id, " נועה", "לוי ")).body.code, "NAME_TAKEN");
  assert.equal((await rename(boss, id, OWNER.firstName, OWNER.lastName)).body.code, "NAME_TAKEN");
  assert.equal((await rename(boss, 999999, "עומר", "חדש")).status, 404);
  assert.equal((await rename(boss, (await boss.state()).me.id, "עומר", "חדש")).body.code, "OWNER_NAME");

  assert.equal((await rename(boss, id, "עומר", "חדש")).status, 200);
  assert.equal((await player.state()).me.lastName, "חדש");
  assert.equal((await client(first.origin).signIn(person("עומר", "ח"))).status, 401);
  assert.equal((await client(first.origin).signIn(person("עומר", "חדש"))).status, 200);
  const log = await db.query("SELECT action, old_value, new_value FROM owner_actions");
  assert.deepEqual(log, [{ action: "rename", old_value: "עומר ח", new_value: "עומר חדש" }]);
});

test("the last name is optional", async () => {
  const solo = { ...person("ליאור"), lastName: "" };
  assert.equal((await client(first.origin).signUp(solo)).status, 200);
  assert.equal((await client(first.origin).signUp(solo)).body.code, "NAME_TAKEN");
  assert.equal((await client(first.origin).signUp(person("ליאור", "כהן"))).status, 200);

  const back = client(first.origin);
  assert.equal((await back.signIn(solo)).status, 200);
  const { me } = await back.state();
  const boss = client(first.origin);
  await boss.signIn(OWNER);
  const { players } = (await boss.send("GET", "owner/state")).body;
  assert.equal(players.find((p) => p.id === me.id).name, "ליאור");
  assert.equal((await boss.send("PUT", `owner/players/${me.id}/name`, { firstName: "לירון", lastName: "" })).status, 200);
});

test("changing the owner's name keeps the same account and word, and the last name may be empty", async () => {
  const before = client(first.origin);
  await before.signIn(OWNER);
  await before.claim();
  await db.finishReveals();
  const { id, word } = (await before.state()).me;

  assert.equal((await client(second.origin).signUp({ ...RENAMED, password: "someone-else" })).status, 409);
  assert.equal((await client(second.origin).signIn({ ...RENAMED, password: "someone-else" })).status, 401);
  const boss = client(second.origin);
  assert.equal((await boss.signIn(RENAMED)).status, 200);
  const { me, players } = await boss.state();
  assert.deepEqual([me.id, me.word, me.isOwner], [id, word, true]);
  assert.equal(players.find((p) => p.id === id).name, "שקל");
  assert.equal((await db.query("SELECT count(*)::int AS n FROM players WHERE role = 'owner'"))[0].n, 1);
  assert.equal((await before.state()).me, null);
  assert.equal((await boss.signIn(RENAMED)).status, 200);
});
