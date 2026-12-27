import { currentPlayer, isOwner, type SessionPlayer } from "./auth";
import { CUTOFF_OVERRIDE_ALLOWED, GAME_STARTS_AT, GAME_TIMEZONE, ownerConfig } from "./config";
import { query, transaction } from "./db";
import { GameError, gameStarted } from "./errors";
import { clientIp, isBanned } from "./ip";
import type { BoardPlayer, CutoffOverride, GameClock, GameState, IpBan, OwnerAction, OwnerState } from "./types";
import { clean, fullName, nameKey, validateName, validateWord } from "./validation";
import { WORDS } from "./words";

const REVEAL_SECONDS = 30;
const REVEALING = `word_assigned_at + interval '${REVEAL_SECONDS} seconds' > clock_timestamp()`;
/** Serialises word claims so two players can't draw the same word at once. */
const CLAIM_LOCK = 20270101;

/** The database clock decides everything; neither the browser's nor the web server's is trusted. */
export async function getClock(): Promise<GameClock> {
  const [row] = await query<{ now: Date; starts_at: Date; before: boolean; cutoff_override: CutoffOverride }>(
    `SELECT t.now, t.starts_at, t.now < t.starts_at AS before, s.cutoff_override
       FROM settings s,
            (SELECT clock_timestamp() AS now, $1::timestamp AT TIME ZONE $2 AS starts_at) t`,
    [GAME_STARTS_AT, GAME_TIMEZONE],
  );
  if (!row) throw new Error("The settings row is missing. Run `npm run db:setup`.");
  const override = CUTOFF_OVERRIDE_ALLOWED ? row.cutoff_override : null;
  return {
    now: row.now.toISOString(),
    startsAt: row.starts_at.toISOString(),
    timezone: GAME_TIMEZONE,
    open: override === "open" || (override !== "closed" && row.before),
    override,
  };
}

/** Locks a word to the player. Returns without changing anything if they already have one. */
export async function claimWord(playerId: string) {
  const { override } = await getClock();
  if (override === "closed") {
    const [player] = await query("SELECT 1 FROM players WHERE id = $1 AND word IS NOT NULL", [playerId]);
    if (!player) throw gameStarted();
    return;
  }
  await transaction(async (client) => {
    await client.query("SELECT pg_advisory_xact_lock($1)", [CLAIM_LOCK]);
    // The deadline is checked inside the same statement that writes the word.
    // Unused words come first; repeats only start once the pool has run out.
    // A word the owner deleted counts as used for that player, so a redraw gives a different one.
    const claimed = await client.query(
      `UPDATE players SET word = (
           SELECT w FROM unnest($2::text[]) AS w
            ORDER BY EXISTS (SELECT 1 FROM players taken WHERE taken.word = w)
                  OR EXISTS (SELECT 1 FROM owner_actions a
                              WHERE a.player_id = $1 AND a.action = 'clear_word' AND a.old_value = w),
                     random()
            LIMIT 1),
         word_assigned_at = clock_timestamp()
       WHERE id = $1 AND word IS NULL
         AND ($3 OR clock_timestamp() < $4::timestamp AT TIME ZONE $5)`,
      [playerId, WORDS, override === "open", GAME_STARTS_AT, GAME_TIMEZONE],
    );
    if (claimed.rowCount) return;
    const existing = await client.query("SELECT 1 FROM players WHERE id = $1 AND word IS NOT NULL", [playerId]);
    if (!existing.rowCount) throw gameStarted();
  });
}

type PlayerRow = {
  id: string;
  first_name: string;
  last_name: string;
  word: string | null;
  revealing: boolean;
  disqualified: boolean;
};

const toBoardPlayer = (row: PlayerRow): BoardPlayer => ({
  id: row.id,
  name: fullName(row.first_name, row.last_name),
  word: row.revealing ? null : row.word,
  revealing: row.revealing,
  disqualified: row.disqualified,
});

const PLAYER_COLUMNS = `id, first_name, last_name, word, disqualified_at IS NOT NULL AS disqualified,
  COALESCE(${REVEALING}, false) AS revealing`;

export async function getState(): Promise<GameState> {
  const [game, player, ipBanned] = await Promise.all([getClock(), currentPlayer(), clientIp().then(isBanned)]);
  const banned = ipBanned && !(player && isOwner(player));
  if (!player || banned) return { game, banned, me: null, players: null };

  const [row] = await query<PlayerRow & { reveal_at: Date | null }>(
    `SELECT ${PLAYER_COLUMNS}, word_assigned_at + interval '${REVEAL_SECONDS} seconds' AS reveal_at
       FROM players WHERE id = $1`,
    [player.id],
  );
  const word = row.revealing ? null : row.word;
  return {
    game,
    banned,
    me: {
      id: row.id,
      firstName: row.first_name,
      lastName: row.last_name,
      isOwner: isOwner(player),
      word,
      revealAt: row.revealing ? row.reveal_at!.toISOString() : null,
      disqualified: row.disqualified,
    },
    players: word === null ? null : await listPlayers(),
  };
}

/** An owner who isn't playing stays off the board, and so does a player whose IP the owner blocked. */
async function listPlayers(): Promise<BoardPlayer[]> {
  const rows = await query<PlayerRow>(
    `SELECT ${PLAYER_COLUMNS} FROM players
      WHERE (role <> 'owner' OR word IS NOT NULL)
        AND NOT EXISTS (SELECT 1 FROM ip_bans WHERE ip_bans.player_id = players.id)
      ORDER BY disqualified_at IS NOT NULL, first_name, last_name, id`,
  );
  return rows.map(toBoardPlayer);
}

export async function getOwnerState(): Promise<OwnerState> {
  const [game, players, bans, actions] = await Promise.all([
    getClock(),
    query<PlayerRow & { name_key: string; last_ip: string | null }>(
      `SELECT ${PLAYER_COLUMNS}, name_key, last_ip FROM players ORDER BY first_name, last_name, id`,
    ),
    query<IpBan>(
      `SELECT b.id, b.ip, b.player_id AS "playerId", trim(p.first_name || ' ' || p.last_name) AS player
         FROM ip_bans b LEFT JOIN players p ON p.id = b.player_id ORDER BY b.id DESC`,
    ),
    query<{
      id: string;
      player: string | null;
      action: OwnerAction["action"];
      old_value: string | null;
      new_value: string | null;
      created_at: Date;
    }>(
      `SELECT a.id, trim(p.first_name || ' ' || p.last_name) AS player, a.action, a.old_value, a.new_value, a.created_at
         FROM owner_actions a LEFT JOIN players p ON p.id = a.player_id
        ORDER BY a.id DESC LIMIT 20`,
    ),
  ]);
  return {
    game,
    players: players.map((row) => ({
      ...toBoardPlayer(row),
      firstName: row.first_name,
      lastName: row.last_name,
      isOwner: row.name_key === ownerConfig()?.key,
      ip: row.last_ip,
    })),
    bans,
    actions: actions.map((a) => ({
      id: a.id,
      player: a.player,
      action: a.action,
      oldValue: a.old_value,
      newValue: a.new_value,
      at: a.created_at.toISOString(),
    })),
  };
}

export async function updatePlayer(owner: SessionPlayer, playerId: string, body: unknown) {
  const input = (body ?? {}) as Record<string, unknown>;
  // null deletes the word, which lets the player draw again while registration is open.
  const word = !("word" in input) ? undefined : input.word === null ? null : clean(input.word);
  const disqualified = input.disqualified;

  if (typeof word === "string") {
    const problem = validateWord(word);
    if (problem) throw new GameError(400, "INVALID", problem, { word: problem });
  }
  if (disqualified !== undefined && typeof disqualified !== "boolean") {
    throw new GameError(400, "INVALID", "הערך של סטטוס הפסילה לא תקין");
  }
  if (!/^\d{1,18}$/.test(playerId)) throw new GameError(404, "NOT_FOUND", "השחקן לא נמצא");

  await transaction(async (client) => {
    const found = await client.query<{ word: string | null; disqualified: boolean }>(
      "SELECT word, disqualified_at IS NOT NULL AS disqualified FROM players WHERE id = $1 FOR UPDATE",
      [playerId],
    );
    const before = found.rows[0];
    if (!before) throw new GameError(404, "NOT_FOUND", "השחקן לא נמצא");

    const log = (action: string, oldValue: string | null, newValue: string | null) =>
      client.query(
        "INSERT INTO owner_actions (owner_id, player_id, action, old_value, new_value) VALUES ($1, $2, $3, $4, $5)",
        [owner.id, playerId, action, oldValue, newValue],
      );

    if (word === null && before.word !== null) {
      await client.query("UPDATE players SET word = NULL, word_assigned_at = NULL WHERE id = $1", [playerId]);
      await log("clear_word", before.word, null);
    }
    if (typeof word === "string" && word !== before.word) {
      // A word set by the owner skips the reveal: it is dated as if the 30 seconds had passed.
      await client.query(
        `UPDATE players SET word = $2,
           word_assigned_at = COALESCE(word_assigned_at, now() - interval '${REVEAL_SECONDS} seconds')
         WHERE id = $1`,
        [playerId, word],
      );
      await log("set_word", before.word, word);
    }
    if (disqualified !== undefined && disqualified !== before.disqualified) {
      await client.query("UPDATE players SET disqualified_at = CASE WHEN $2 THEN now() END WHERE id = $1", [
        playerId,
        disqualified,
      ]);
      await log(disqualified ? "disqualify" : "reinstate", null, null);
    }
  });
}

/** Renames a player. They sign in with the new name from now on; devices already signed in stay signed in. */
export async function renamePlayer(owner: SessionPlayer, playerId: string, body: unknown) {
  const raw = (body ?? {}) as Record<string, unknown>;
  const name = { firstName: clean(raw.firstName), lastName: clean(raw.lastName) };
  const fields = validateName(name);
  if (Object.keys(fields).length) throw new GameError(400, "INVALID", "יש שדות שצריך לתקן", fields);
  if (!/^\d{1,18}$/.test(playerId)) throw new GameError(404, "NOT_FOUND", "השחקן לא נמצא");

  const key = nameKey(name.firstName, name.lastName);
  const nameTaken = () => new GameError(409, "NAME_TAKEN", "כבר יש שחקן עם השם הזה");
  await transaction(async (client) => {
    const found = await client.query<{ first_name: string; last_name: string; name_key: string }>(
      "SELECT first_name, last_name, name_key FROM players WHERE id = $1 FOR UPDATE",
      [playerId],
    );
    const before = found.rows[0];
    if (!before) throw new GameError(404, "NOT_FOUND", "השחקן לא נמצא");
    if (before.name_key === ownerConfig()?.key) {
      throw new GameError(400, "OWNER_NAME", "השם של מנהל המשחק נקבע בהגדרות השרת");
    }
    if (key === ownerConfig()?.key) throw nameTaken();

    const oldName = fullName(before.first_name, before.last_name);
    const newName = fullName(name.firstName, name.lastName);
    if (oldName === newName) return;
    await client
      .query("UPDATE players SET first_name = $2, last_name = $3, name_key = $4 WHERE id = $1", [
        playerId,
        name.firstName,
        name.lastName,
        key,
      ])
      .catch((error) => {
        throw error.code === "23505" ? nameTaken() : error;
      });
    await client.query(
      "INSERT INTO owner_actions (owner_id, player_id, action, old_value, new_value) VALUES ($1, $2, 'rename', $3, $4)",
      [owner.id, playerId, oldName, newName],
    );
  });
}

/**
 * Blocks the address the player last visited from. The owner confirms a specific address,
 * so if the player has moved to another one since, nothing is blocked.
 */
export async function banPlayerIp(owner: SessionPlayer, playerId: string, body: unknown) {
  const ip = (body as { ip?: unknown } | null)?.ip;
  if (typeof ip !== "string" || !ip) throw new GameError(400, "INVALID", "חסרה כתובת IP לחסימה");
  if (!/^\d{1,18}$/.test(playerId)) throw new GameError(404, "NOT_FOUND", "השחקן לא נמצא");

  const ownerIp = await clientIp();
  await transaction(async (client) => {
    const found = await client.query<{ last_ip: string | null; name_key: string }>(
      "SELECT last_ip, name_key FROM players WHERE id = $1 FOR UPDATE",
      [playerId],
    );
    const player = found.rows[0];
    if (!player) throw new GameError(404, "NOT_FOUND", "השחקן לא נמצא");
    if (player.name_key === ownerConfig()?.key) {
      throw new GameError(400, "OWNER_IP", "אי אפשר לחסום את מנהל המשחק");
    }
    if (player.last_ip !== ip) {
      throw new GameError(409, "IP_CHANGED", "הכתובת של השחקן השתנתה בינתיים. כדאי לבדוק את הכתובת החדשה ולנסות שוב");
    }
    if (ip === ownerIp) {
      throw new GameError(409, "OWNER_IP", "השחקן נמצא באותה רשת כמוך, אז החסימה הייתה חלה גם עליך");
    }
    const added = await client.query("INSERT INTO ip_bans (ip, player_id) VALUES ($1, $2) ON CONFLICT (ip) DO NOTHING", [
      ip,
      playerId,
    ]);
    if (!added.rowCount) return;
    await client.query("INSERT INTO owner_actions (owner_id, player_id, action, new_value) VALUES ($1, $2, 'ban_ip', $3)", [
      owner.id,
      playerId,
      ip,
    ]);
  });
}

export async function liftBan(owner: SessionPlayer, banId: string) {
  if (!/^\d{1,18}$/.test(banId)) throw new GameError(404, "NOT_FOUND", "החסימה לא נמצאה");
  // Lifting a ban that is already gone is not an error: the owner got what they wanted.
  await query(
    `WITH lifted AS (DELETE FROM ip_bans WHERE id = $1 RETURNING ip, player_id)
     INSERT INTO owner_actions (owner_id, player_id, action, old_value)
     SELECT $2, player_id, 'unban_ip', ip FROM lifted`,
    [banId, owner.id],
  );
}

export async function setCutoffOverride(owner: SessionPlayer, value: unknown) {
  if (!CUTOFF_OVERRIDE_ALLOWED) {
    throw new GameError(403, "OVERRIDE_DISABLED", "שינוי מועד הסגירה זמין רק בסביבת בדיקות");
  }
  if (value !== "auto" && value !== "open" && value !== "closed") {
    throw new GameError(400, "INVALID", "ערך לא תקין");
  }
  await transaction(async (client) => {
    const before = await client.query<{ cutoff_override: string }>("SELECT cutoff_override FROM settings FOR UPDATE");
    await client.query("UPDATE settings SET cutoff_override = $1", [value]);
    await client.query(
      "INSERT INTO owner_actions (owner_id, action, old_value, new_value) VALUES ($1, 'cutoff_override', $2, $3)",
      [owner.id, before.rows[0].cutoff_override, value],
    );
  });
}
