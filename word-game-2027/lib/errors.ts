import type { FieldErrors } from "./validation";

export class GameError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly fields?: FieldErrors,
  ) {
    super(message);
  }
}

export const banned = () => new GameError(403, "BANNED", "הגישה למשחק מהרשת הזאת נחסמה");

export const gameStarted = () => new GameError(403, "GAME_STARTED", "המשחק כבר התחיל");
