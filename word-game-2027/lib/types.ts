export type CutoffOverride = "auto" | "open" | "closed";

export type GameClock = {
  now: string;
  startsAt: string;
  timezone: string;
  /** Whether a word can be claimed right now, after any QA override. */
  open: boolean;
  /** null when the override is disabled on this deployment. */
  override: CutoffOverride | null;
};

export type Me = {
  id: string;
  firstName: string;
  lastName: string;
  isOwner: boolean;
  /** Withheld until the reveal is due. */
  word: string | null;
  /** Set while the 30-second reveal is running. */
  revealAt: string | null;
  disqualified: boolean;
};

export type BoardPlayer = {
  id: string;
  name: string;
  word: string | null;
  revealing: boolean;
  disqualified: boolean;
};

export type GameState = {
  game: GameClock;
  me: Me | null;
  /** Only sent to players whose own word has been revealed. */
  players: BoardPlayer[] | null;
};

export type OwnerAction = {
  id: string;
  player: string | null;
  action: "rename" | "set_word" | "clear_word" | "disqualify" | "reinstate" | "reset_password" | "cutoff_override";
  oldValue: string | null;
  newValue: string | null;
  at: string;
};

/** isOwner marks the owner's own account, whose name and password live in the environment. */
export type OwnerPlayer = BoardPlayer & { firstName: string; lastName: string; isOwner: boolean };

export type OwnerState = { game: GameClock; players: OwnerPlayer[]; actions: OwnerAction[] };
