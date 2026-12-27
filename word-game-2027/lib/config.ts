import { nameKey } from "./validation";

export const GAME_TIMEZONE = process.env.GAME_TIMEZONE || "Asia/Jerusalem";
export const GAME_STARTS_AT = process.env.GAME_STARTS_AT || "2027-01-01T00:00:00";

/** A Vercel production deployment never honours the override, whatever the flag says. */
export const CUTOFF_OVERRIDE_ALLOWED =
  process.env.ALLOW_CUTOFF_OVERRIDE === "true" && process.env.VERCEL_ENV !== "production";

export function ownerConfig() {
  const { OWNER_FIRST_NAME, OWNER_LAST_NAME, OWNER_PASSWORD } = process.env;
  if (!OWNER_FIRST_NAME || !OWNER_LAST_NAME || !OWNER_PASSWORD) return null;
  return { key: nameKey(OWNER_FIRST_NAME, OWNER_LAST_NAME), password: OWNER_PASSWORD };
}
