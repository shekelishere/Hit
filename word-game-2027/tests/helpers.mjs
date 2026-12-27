import { spawn } from "node:child_process";
import { readFile } from "node:fs/promises";
import { createServer } from "node:net";
import pg from "pg";

const BASE_URL = process.env.TEST_DATABASE_URL || "postgres://game:game@localhost:5432/game_test";
export const OWNER = { firstName: "דנה", lastName: "המנהלת", password: "owner-secret" };

/** A throwaway Postgres schema, so test files can run side by side in one database. */
export async function createDatabase(name) {
  const admin = new pg.Client({ connectionString: BASE_URL });
  await admin.connect();
  await admin.query(`DROP SCHEMA IF EXISTS ${name} CASCADE; CREATE SCHEMA ${name}`);
  await admin.query(`SET search_path = ${name}`);
  await admin.query(await readFile(new URL("../db/schema.sql", import.meta.url), "utf8"));
  const url = new URL(BASE_URL);
  url.searchParams.set("options", `-c search_path=${name}`);
  return {
    url: url.href,
    query: async (text, values) => (await admin.query(text, values)).rows,
    /** Moves every reveal into the past instead of waiting 30 seconds. */
    finishReveals: () => admin.query("UPDATE players SET word_assigned_at = word_assigned_at - interval '31 seconds'"),
    close: async () => {
      await admin.query(`DROP SCHEMA ${name} CASCADE`);
      await admin.end();
    },
  };
}

function freePort() {
  return new Promise((resolve) => {
    const server = createServer().listen(0, () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

export async function startServer(databaseUrl, env = {}) {
  const port = await freePort();
  const child = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-p", String(port)], {
    cwd: new URL("..", import.meta.url),
    env: {
      ...process.env,
      DATABASE_URL: databaseUrl,
      OWNER_FIRST_NAME: OWNER.firstName,
      OWNER_LAST_NAME: OWNER.lastName,
      OWNER_PASSWORD: OWNER.password,
      GAME_TIMEZONE: "Asia/Jerusalem",
      GAME_STARTS_AT: "2099-01-01T00:00:00",
      ALLOW_CUTOFF_OVERRIDE: "false",
      VERCEL_ENV: "",
      ...env,
    },
    stdio: ["ignore", "ignore", "inherit"],
  });
  const origin = `http://localhost:${port}`;
  for (let i = 0; ; i++) {
    if (await fetch(`${origin}/api/state`).then((r) => r.ok, () => false)) break;
    if (i > 100) throw new Error("Server did not start");
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  return { origin, stop: () => new Promise((resolve) => (child.once("exit", resolve), child.kill())) };
}

/** A browser stand-in: remembers its session cookie. */
export function client(origin, defaults = {}) {
  let cookie = "";
  const send = async (method, path, body, headers = {}) => {
    const response = await fetch(`${origin}/api/${path}`, {
      method,
      headers: { cookie, "Content-Type": "application/json", ...defaults, ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const set = response.headers.getSetCookie()[0];
    if (set) cookie = set.split(";")[0];
    return { status: response.status, body: await response.json(), setCookie: set };
  };
  return {
    send,
    state: async () => (await send("GET", "state")).body,
    signUp: (who) => send("POST", "auth/sign-up", who),
    signIn: (who) => send("POST", "auth/sign-in", who),
    claim: () => send("POST", "word"),
  };
}

export const person = (firstName, lastName = "כהן") => ({ firstName, lastName, password: "secret123" });
