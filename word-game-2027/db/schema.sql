-- Idempotent: safe to run on every deploy.

CREATE TABLE IF NOT EXISTS players (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  first_name       text        NOT NULL,
  last_name        text        NOT NULL,
  -- Normalised "first last". Uniqueness is on the full name, so the same
  -- person can't register twice with different spacing or quote marks.
  name_key         text        NOT NULL UNIQUE,
  password_hash    text        NOT NULL,
  role             text        NOT NULL DEFAULT 'player' CHECK (role IN ('player', 'owner')),
  word             text,
  word_assigned_at timestamptz,
  disqualified_at  timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  CHECK ((word IS NULL) = (word_assigned_at IS NULL))
);

-- The network address the player last visited from. Only the owner sees it.
ALTER TABLE players ADD COLUMN IF NOT EXISTS last_ip text;

CREATE TABLE IF NOT EXISTS ip_bans (
  id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  ip         text        NOT NULL UNIQUE,
  -- Whose address it was when the owner blocked it. They stay off the board until it is lifted.
  player_id  bigint      REFERENCES players(id),
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash text        PRIMARY KEY,
  player_id  bigint      NOT NULL REFERENCES players(id) ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_player_idx ON sessions(player_id);

CREATE TABLE IF NOT EXISTS auth_attempts (
  id  bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  key text        NOT NULL,
  at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS auth_attempts_key_idx ON auth_attempts(key, at);

CREATE TABLE IF NOT EXISTS owner_actions (
  id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id   bigint      NOT NULL REFERENCES players(id),
  player_id  bigint      REFERENCES players(id),
  action     text        NOT NULL,
  old_value  text,
  new_value  text,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Replaced on every run, so databases created by an earlier version accept new actions too.
ALTER TABLE owner_actions DROP CONSTRAINT IF EXISTS owner_actions_action_check;
ALTER TABLE owner_actions ADD CONSTRAINT owner_actions_action_check
  CHECK (action IN ('rename', 'set_word', 'clear_word', 'disqualify', 'reinstate', 'reset_password', 'ban_ip', 'unban_ip', 'cutoff_override'));

-- Single row. The server ignores cutoff_override unless ALLOW_CUTOFF_OVERRIDE=true,
-- and always ignores it on a Vercel production deployment.
CREATE TABLE IF NOT EXISTS settings (
  id              boolean PRIMARY KEY DEFAULT true CHECK (id),
  cutoff_override text    NOT NULL DEFAULT 'auto' CHECK (cutoff_override IN ('auto', 'open', 'closed'))
);
INSERT INTO settings DEFAULT VALUES ON CONFLICT DO NOTHING;
