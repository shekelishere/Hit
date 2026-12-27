import { createHash, randomBytes, randomInt, scrypt, timingSafeEqual } from "node:crypto";
import { cookies, headers } from "next/headers";
import { ownerConfig } from "./config";
import { query, transaction } from "./db";
import { banned, GameError, gameStarted } from "./errors";
import { getClock } from "./game";
import { clientIp, isBanned } from "./ip";
import { clean, nameKey, validateCredentials } from "./validation";

const COOKIE = "word_game_session";
const SESSION_DAYS = 400; // browsers cap cookies at 400 days; covers the whole game year

export type SessionPlayer = {
  id: string;
  first_name: string;
  last_name: string;
  name_key: string;
  role: "player" | "owner";
};

type Credentials = { firstName: string; lastName: string; password: string };

const sha256 = (value: string) => createHash("sha256").update(value).digest();

function deriveKey(password: string, salt: Buffer): Promise<Buffer> {
  return new Promise((resolve, reject) =>
    scrypt(password.normalize("NFC"), salt, 32, { N: 32768, r: 8, p: 1, maxmem: 64 * 1024 * 1024 }, (error, key) =>
      error ? reject(error) : resolve(key),
    ),
  );
}

async function hashPassword(password: string): Promise<string> {
  const salt = randomBytes(16);
  return `${salt.toString("base64")}.${(await deriveKey(password, salt)).toString("base64")}`;
}

async function verifyPassword(password: string, stored: string): Promise<boolean> {
  const [salt, key] = stored.split(".").map((part) => Buffer.from(part, "base64"));
  return timingSafeEqual(await deriveKey(password, salt), key);
}

async function startSession(playerId: string) {
  const token = randomBytes(32).toString("base64url");
  await query("DELETE FROM sessions WHERE expires_at < now()");
  await query("UPDATE players SET last_ip = $2 WHERE id = $1", [playerId, await clientIp()]);
  await query(
    "INSERT INTO sessions (token_hash, player_id, expires_at) VALUES ($1, $2, now() + make_interval(days => $3))",
    [sha256(token).toString("hex"), playerId, SESSION_DAYS],
  );
  (await cookies()).set(COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    // Follows the request, so a production build can still be tried over http://localhost.
    secure: (await headers()).get("x-forwarded-proto") === "https",
    path: "/",
    maxAge: SESSION_DAYS * 86_400,
  });
}

export async function endSession() {
  const store = await cookies();
  const token = store.get(COOKIE)?.value;
  if (token) await query("DELETE FROM sessions WHERE token_hash = $1", [sha256(token).toString("hex")]);
  store.delete(COOKIE);
}

export async function currentPlayer(): Promise<SessionPlayer | null> {
  const token = (await cookies()).get(COOKIE)?.value;
  if (!token) return null;
  const [player] = await query<SessionPlayer & { last_ip: string | null }>(
    `SELECT p.id, p.first_name, p.last_name, p.name_key, p.role, p.last_ip
       FROM sessions s JOIN players p ON p.id = s.player_id
      WHERE s.token_hash = $1 AND s.expires_at > now()`,
    [sha256(token).toString("hex")],
  );
  if (!player) return null;
  const ip = await clientIp();
  if (player.last_ip !== ip) await query("UPDATE players SET last_ip = $2 WHERE id = $1", [player.id, ip]);
  return player;
}

/** The stored role only counts while the environment still names this person as the owner. */
export function isOwner(player: SessionPlayer): boolean {
  return player.role === "owner" && player.name_key === ownerConfig()?.key;
}

export async function requirePlayer(): Promise<SessionPlayer> {
  const player = await currentPlayer();
  if (!player) throw new GameError(401, "SIGNED_OUT", "צריך להתחבר מחדש");
  // The owner is never locked out, or nobody could lift the ban.
  if (!isOwner(player) && (await isBanned(await clientIp()))) throw banned();
  return player;
}

export async function requireOwner(): Promise<SessionPlayer> {
  const player = await requirePlayer();
  if (!isOwner(player)) throw new GameError(403, "NOT_OWNER", "האזור הזה פתוח רק למנהל המשחק");
  return player;
}

/**
 * Records the attempt before checking it, so parallel guesses can't slip under the limit.
 * Refused attempts are taken back, so retrying while locked out doesn't extend the wait.
 */
async function throttle(limits: { key: string; max: number }[]) {
  await query("DELETE FROM auth_attempts WHERE at < now() - interval '15 minutes'");
  const recorded = await query<{ id: string }>(
    "INSERT INTO auth_attempts (key) SELECT unnest($1::text[]) RETURNING id",
    [limits.map((l) => l.key)],
  );
  const counts = await query<{ key: string; count: number }>(
    `SELECT key, count(*)::int AS count FROM auth_attempts
      WHERE key = ANY($1) AND at > now() - interval '15 minutes' GROUP BY key`,
    [limits.map((l) => l.key)],
  );
  if (limits.some((l) => (counts.find((c) => c.key === l.key)?.count ?? 0) > l.max)) {
    await query("DELETE FROM auth_attempts WHERE id = ANY($1)", [recorded.map((row) => row.id)]);
    throw new GameError(429, "TOO_MANY_ATTEMPTS", "יותר מדי ניסיונות. אפשר לנסות שוב בעוד 15 דקות");
  }
}

function parse(body: unknown): Credentials & { key: string } {
  const raw = (body ?? {}) as Record<string, unknown>;
  const input = {
    firstName: clean(raw.firstName),
    lastName: clean(raw.lastName),
    password: typeof raw.password === "string" ? raw.password : "",
  };
  const fields = validateCredentials(input);
  if (Object.keys(fields).length) {
    throw new GameError(400, "INVALID", "יש שדות שצריך לתקן", fields);
  }
  return { ...input, key: nameKey(input.firstName, input.lastName) };
}

/**
 * The owner's password lives in the environment, never in a sign-up form. A correct
 * match creates the account, or promotes one that took the name first and signs out
 * whoever was using it. If the owner's name was changed in the environment, the existing
 * owner account is renamed, so it keeps its word.
 */
async function signInOwner(input: Credentials & { key: string }, ownerPassword: string) {
  if (!timingSafeEqual(sha256(input.password), sha256(ownerPassword))) return false;
  const [existing] = await query<{ id: string; role: string; password_hash: string }>(
    "SELECT id, role, password_hash FROM players WHERE name_key = $1",
    [input.key],
  );
  if (existing?.role === "owner" && (await verifyPassword(ownerPassword, existing.password_hash))) {
    await startSession(existing.id);
    return true;
  }
  const hash = await hashPassword(ownerPassword);
  const [renamed] = existing
    ? []
    : await query<{ id: string }>(
        `UPDATE players SET first_name = $1, last_name = $2, name_key = $3, password_hash = $4
          WHERE id = (SELECT id FROM players WHERE role = 'owner' ORDER BY id LIMIT 1) RETURNING id`,
        [input.firstName, input.lastName, input.key, hash],
      );
  const [created] = renamed
    ? []
    : await query<{ id: string }>(
        `INSERT INTO players (first_name, last_name, name_key, password_hash, role)
         VALUES ($1, $2, $3, $4, 'owner')
         ON CONFLICT (name_key) DO UPDATE SET role = 'owner', password_hash = excluded.password_hash
         RETURNING id`,
        [input.firstName, input.lastName, input.key, hash],
      );
  const owner = renamed ?? created;
  await query("DELETE FROM sessions WHERE player_id = $1", [owner.id]);
  await startSession(owner.id);
  return true;
}

const wrongCredentials = () =>
  new GameError(401, "WRONG_CREDENTIALS", "השם והסיסמה לא תואמים. כדאי לבדוק את האיות ולנסות שוב");

export async function signIn(body: unknown) {
  const input = parse(body);
  const ip = await clientIp();
  const owner = ownerConfig();
  if (input.key !== owner?.key && (await isBanned(ip))) throw banned();
  const pairKey = `in:${ip}:${input.key}`;
  await throttle([
    { key: pairKey, max: 8 },
    { key: `in:${ip}`, max: 60 },
    { key: `in:${input.key}`, max: 40 },
  ]);

  if (owner && input.key === owner.key) {
    if (!(await signInOwner(input, owner.password))) throw wrongCredentials();
  } else {
    const [player] = await query<{ id: string; password_hash: string }>(
      "SELECT id, password_hash FROM players WHERE name_key = $1",
      [input.key],
    );
    if (!player || !(await verifyPassword(input.password, player.password_hash))) throw wrongCredentials();
    await startSession(player.id);
  }
  await query("DELETE FROM auth_attempts WHERE key = $1", [pairKey]);
}

export async function signUp(body: unknown) {
  const { open } = await getClock();
  if (!open) throw gameStarted();
  const input = parse(body);
  const ip = await clientIp();
  if (await isBanned(ip)) throw banned();
  await throttle([{ key: `up:${ip}`, max: 40 }]);

  const nameTaken = () =>
    new GameError(409, "NAME_TAKEN", "השם הזה כבר רשום. אם זה השם שלך, אפשר להתחבר. אם לא, כדאי להוסיף שם משפחה או כינוי", {
      firstName: "השם כבר תפוס",
    });

  const owner = ownerConfig();
  if (owner && input.key === owner.key) {
    if (!(await signInOwner(input, owner.password))) throw nameTaken();
    return;
  }
  const [player] = await query<{ id: string }>(
    `INSERT INTO players (first_name, last_name, name_key, password_hash)
     VALUES ($1, $2, $3, $4) ON CONFLICT (name_key) DO NOTHING RETURNING id`,
    [input.firstName, input.lastName, input.key, await hashPassword(input.password)],
  );
  if (!player) throw nameTaken();
  await startSession(player.id);
}

/** No 0/o, 1/l/i: the owner may read the password out loud. */
const PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789";

function randomPassword() {
  const group = () => Array.from({ length: 4 }, () => PASSWORD_ALPHABET[randomInt(PASSWORD_ALPHABET.length)]).join("");
  return `${group()}-${group()}-${group()}`;
}

/** Replaces a player's password, signs out their devices and returns the new password. Only its hash is stored. */
export async function resetPassword(owner: SessionPlayer, playerId: string): Promise<string> {
  const notFound = () => new GameError(404, "NOT_FOUND", "השחקן לא נמצא");
  if (!/^\d{1,18}$/.test(playerId)) throw notFound();

  const password = randomPassword();
  const hash = await hashPassword(password);
  await transaction(async (client) => {
    const updated = await client.query<{ name_key: string }>(
      "UPDATE players SET password_hash = $2 WHERE id = $1 RETURNING name_key",
      [playerId, hash],
    );
    const player = updated.rows[0];
    if (!player) throw notFound();
    // Throwing rolls the update back.
    if (player.name_key === ownerConfig()?.key) {
      throw new GameError(400, "OWNER_PASSWORD", "הסיסמה של מנהל המשחק נקבעת בהגדרות השרת");
    }
    await client.query("DELETE FROM sessions WHERE player_id = $1", [playerId]);
    // Someone who forgot their password has probably been locked out for guessing it.
    await client.query("DELETE FROM auth_attempts WHERE right(key, length($1) + 1) = ':' || $1", [player.name_key]);
    await client.query("INSERT INTO owner_actions (owner_id, player_id, action) VALUES ($1, $2, 'reset_password')", [
      owner.id,
      playerId,
    ]);
  });
  return password;
}
