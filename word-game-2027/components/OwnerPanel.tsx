"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import type { CutoffOverride, GameClock, IpBan, OwnerAction, OwnerPlayer, OwnerState } from "@/lib/types";
import { validateName, validateWord, type FieldErrors } from "@/lib/validation";
import { api, ApiError } from "./api";
import { deadlineText } from "./Countdown";
import { Logo } from "./Logo";
import { StatusBadge } from "./StatusBadge";
import { useLiveState } from "./useLiveState";

const OVERRIDES: { value: CutoffOverride; label: string }[] = [
  { value: "auto", label: "לפי התאריך" },
  { value: "open", label: "פתוחה תמיד" },
  { value: "closed", label: "סגורה תמיד" },
];

function describe({ action, player, oldValue, newValue }: OwnerAction) {
  if (action === "disqualify") return `${player}: נפסל`;
  if (action === "reinstate") return `${player}: הפסילה בוטלה`;
  if (action === "rename") return `${oldValue}: השם שונה ל"${newValue}"`;
  if (action === "reset_password") return `${player}: הסיסמה אופסה`;
  if (action === "ban_ip") return `${player}: כתובת ה-IP ${newValue} נחסמה`;
  if (action === "unban_ip") return `${player}: החסימה של ${oldValue} בוטלה`;
  if (action === "clear_word") return `${player}: המילה "${oldValue}" נמחקה`;
  if (action === "set_word") {
    return oldValue ? `${player}: המילה שונתה מ"${oldValue}" ל"${newValue}"` : `${player}: נקבעה המילה "${newValue}"`;
  }
  return `ההרשמה: ${OVERRIDES.find((option) => option.value === newValue)?.label}`;
}

export function OwnerPanel({ initial }: { initial: OwnerState }) {
  const { state, apply } = useLiveState(initial, () => api<OwnerState>("owner/state"));
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState("");
  const { game, players, bans, actions } = state;

  async function send(path: string, method: string, body?: unknown) {
    setMessage("");
    try {
      apply(await api<OwnerState>(path, method, body));
      return true;
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setMessage(error.message);
      return false;
    }
  }

  async function resetPassword(id: string) {
    setMessage("");
    try {
      const result = await api<{ password: string; state: OwnerState }>(`owner/players/${id}/password`, "POST");
      apply(result.state);
      return result.password;
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setMessage(error.message);
      return null;
    }
  }

  async function rename(id: string, name: { firstName: string; lastName: string }): Promise<FieldErrors | null> {
    try {
      apply(await api<OwnerState>(`owner/players/${id}/name`, "PUT", name));
      return null;
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      return Object.keys(error.fields).length ? error.fields : { firstName: error.message };
    }
  }

  const needle = search.trim();
  const shown = players.filter((player) => player.name.includes(needle) || player.word?.includes(needle));
  const time = new Intl.DateTimeFormat("he-IL", {
    timeZone: game.timezone,
    day: "numeric",
    month: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <main className="shell shell-wide">
      <Logo compact />
      <nav className="bar" aria-label="תפריט">
        <Link className="link" href="/">
          חזרה למשחק
        </Link>
      </nav>

      <section className="owner-head">
        <h2>ניהול המשחק</h2>
        <p>
          {game.open ? `ההרשמה פתוחה עד ${deadlineText(game)}.` : "ההרשמה סגורה."}{" "}
          {players.length === 1 ? "חשבון אחד רשום." : `${players.length} חשבונות רשומים.`}
        </p>
        {game.override !== null && (
          <fieldset className="override">
            <legend>מצב ההרשמה (סביבת בדיקות בלבד)</legend>
            <div className="switch">
              {OVERRIDES.map(({ value, label }) => (
                <button
                  key={value}
                  type="button"
                  aria-pressed={game.override === value}
                  onClick={() => send("owner/cutoff", "PUT", { override: value })}
                >
                  {label}
                </button>
              ))}
            </div>
          </fieldset>
        )}
      </section>

      <div className="field owner-search">
        <label htmlFor="search">חיפוש לפי שם או מילה</label>
        <input id="search" type="search" value={search} onChange={(event) => setSearch(event.target.value)} />
      </div>
      <p className="form-message" role="alert">
        {message}
      </p>

      {shown.length ? (
        <ul className="owner-list">
          {shown.map((player) => (
            <OwnerRow
              key={player.id}
              player={player}
              game={game}
              onChange={(change) => send(`owner/players/${player.id}`, "PATCH", change)}
              ban={bans.find((ban) => ban.ip === player.ip)}
              hidden={bans.some((ban) => ban.playerId === player.id)}
              sharedWith={players.filter((other) => other.ip && other.ip === player.ip && other.id !== player.id)}
              onBan={() => send(`owner/players/${player.id}/ban`, "POST", { ip: player.ip })}
              onUnban={(ban) => send(`owner/bans/${ban.id}`, "DELETE")}
              onRename={(name) => rename(player.id, name)}
              onReset={() => resetPassword(player.id)}
            />
          ))}
        </ul>
      ) : (
        <p className="board-hint">
          לא נמצאו שחקנים שמתאימים לחיפוש.{" "}
          <button type="button" className="link" onClick={() => setSearch("")}>
            לנקות את החיפוש
          </button>
        </p>
      )}

      {bans.length > 0 && (
        <section className="owner-log">
          <h3>כתובות IP חסומות</h3>
          <ul>
            {bans.map((ban) => (
              <li key={ban.id}>
                <span>
                  <bdi dir="ltr">{ban.ip}</bdi>
                  {ban.player && (
                    <>
                      {" "}
                      (<bdi>{ban.player}</bdi>)
                    </>
                  )}
                </span>
                <button type="button" className="link" onClick={() => send(`owner/bans/${ban.id}`, "DELETE")}>
                  לבטל חסימה
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {actions.length > 0 && (
        <section className="owner-log">
          <h3>הפעולות האחרונות שלך</h3>
          <ul>
            {actions.map((action) => (
              <li key={action.id}>
                <bdi>{describe(action)}</bdi>
                <time dateTime={action.at}>{time.format(new Date(action.at))}</time>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

function OwnerRow({
  player,
  game,
  ban,
  hidden,
  sharedWith,
  onBan,
  onUnban,
  onChange,
  onRename,
  onReset,
}: {
  player: OwnerPlayer;
  game: GameClock;
  /** The block on the address they use now, which may have been aimed at somebody else. */
  ban: IpBan | undefined;
  /** Off the board because of a block aimed at them, even if they have changed networks since. */
  hidden: boolean;
  sharedWith: OwnerPlayer[];
  onBan: () => Promise<boolean>;
  onUnban: (ban: IpBan) => Promise<boolean>;
  onChange: (change: { word: string | null } | { disqualified: boolean }) => Promise<boolean>;
  onRename: (name: { firstName: string; lastName: string }) => Promise<FieldErrors | null>;
  onReset: () => Promise<string | null>;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [panel, setPanel] = useState<"name" | "delete" | "password" | "ban" | null>(null);
  const toggle = (name: typeof panel) => setPanel(panel === name ? null : name);

  async function run(action: Promise<boolean>) {
    setPending(true);
    const ok = await action;
    setPending(false);
    return ok;
  }
  const change = (value: Parameters<typeof onChange>[0]) => run(onChange(value));

  async function save(event: FormEvent) {
    event.preventDefault();
    const problem = validateWord(draft ?? "");
    setError(problem ?? "");
    if (!problem && (await change({ word: draft! }))) setDraft(null);
  }

  const id = `word-${player.id}`;
  return (
    <li className={player.disqualified ? "owner-row is-out" : "owner-row"}>
      <div className="owner-name">
        <bdi>{player.name}</bdi>
        <StatusBadge out={player.disqualified} />
        {(hidden || ban) && <span className="badge badge-out">{hidden ? "חסום ומוסתר" : "IP חסום"}</span>}
        {!player.isOwner && (
          <button type="button" className="link" aria-expanded={panel === "name"} onClick={() => toggle("name")}>
            לשנות שם
          </button>
        )}
      </div>
      {draft === null ? (
        <>
          <div className="owner-word">
            {player.word ? (
              <bdi className="board-word">{player.word}</bdi>
            ) : (
              <span className="board-empty">{player.revealing ? "המילה בהגרלה עכשיו" : "עוד אין מילה"}</span>
            )}
          </div>
          <div className="owner-buttons">
            <button type="button" className="button button-small button-quiet" onClick={() => setDraft(player.word ?? "")}>
              {player.word ? "לשנות מילה" : "לקבוע מילה"}
            </button>
            {player.word && (
              <button
                type="button"
                className="button button-small button-quiet"
                aria-expanded={panel === "delete"}
                onClick={() => toggle("delete")}
              >
                למחוק מילה
              </button>
            )}
            <button
              type="button"
              className={player.disqualified ? "button button-small button-quiet" : "button button-small button-danger"}
              disabled={pending}
              onClick={() => change({ disqualified: !player.disqualified })}
            >
              {player.disqualified ? "לבטל פסילה" : "לפסול"}
            </button>
            {!player.isOwner && (
              <button
                type="button"
                className="button button-small button-quiet"
                aria-expanded={panel === "password"}
                onClick={() => toggle("password")}
              >
                לאפס סיסמה
              </button>
            )}
            {!player.isOwner &&
              (ban ? (
                <button
                  type="button"
                  className="button button-small button-quiet"
                  disabled={pending}
                  onClick={() => run(onUnban(ban))}
                >
                  לבטל חסימת IP
                </button>
              ) : (
                <button
                  type="button"
                  className="button button-small button-danger"
                  aria-expanded={panel === "ban"}
                  onClick={() => toggle("ban")}
                >
                  לחסום IP
                </button>
              ))}
          </div>
        </>
      ) : (
        <form className="owner-edit" onSubmit={save} noValidate>
          <div className="field">
            <label htmlFor={id}>המילה החדשה</label>
            <input
              id={id}
              value={draft}
              autoFocus
              autoComplete="off"
              aria-invalid={Boolean(error)}
              aria-describedby={`${id}-note`}
              onChange={(event) => {
                setDraft(event.target.value);
                setError("");
              }}
              onKeyDown={(event) => event.key === "Escape" && setDraft(null)}
            />
            <p id={`${id}-note`} className="field-note is-error">
              {error}
            </p>
          </div>
          <div className="owner-buttons">
            <button className="button button-small" disabled={pending}>
              לשמור מילה
            </button>
            <button type="button" className="button button-small button-quiet" onClick={() => setDraft(null)}>
              לבטל
            </button>
          </div>
        </form>
      )}
      {panel === "name" && <Rename player={player} onRename={onRename} onClose={() => setPanel(null)} />}
      {panel === "delete" && player.word && (
        <div className="owner-confirm">
          <p>
            למחוק את המילה &quot;<bdi>{player.word}</bdi>&quot; של <bdi>{player.name}</bdi>?{" "}
            {game.open
              ? `אחרי המחיקה אפשר יהיה להגריל מילה אחרת, עד ${deadlineText(game)}.`
              : "ההרשמה סגורה, אז אי אפשר יהיה להגריל מילה אחרת. אפשר לקבוע מילה חדשה מכאן."}
          </p>
          <div className="owner-buttons">
            <button
              type="button"
              className="button button-small button-danger"
              disabled={pending}
              autoFocus
              onClick={async () => (await change({ word: null })) && setPanel(null)}
            >
              למחוק מילה
            </button>
            <button type="button" className="button button-small button-quiet" onClick={() => setPanel(null)}>
              לבטל
            </button>
          </div>
        </div>
      )}
      {panel === "ban" && !ban && (
        <div className="owner-confirm">
          {player.ip ? (
            <>
              <p>
                לחסום את כתובת ה-IP <bdi dir="ltr">{player.ip}</bdi> של <bdi>{player.name}</bdi>? מי שנמצא באותה רשת, למשל
                ה-Wi-Fi בבית, לא יוכל להיכנס למשחק. <bdi>{player.name}</bdi> לא יופיע בלוח השחקנים עד שהחסימה תבוטל. המילה וסטטוס הפסילה
                לא משתנים.
              </p>
              {sharedWith.length > 0 && (
                <p className="field-note is-error">
                  אותה כתובת משמשת גם את <bdi>{sharedWith.map((other) => other.name).join(", ")}</bdi>.
                </p>
              )}
            </>
          ) : (
            <p>
              עוד לא ידועה כתובת IP של <bdi>{player.name}</bdi>. היא תישמר בכניסה הבאה למשחק, ואז אפשר יהיה לחסום אותה.
            </p>
          )}
          <div className="owner-buttons">
            {player.ip && (
              <button
                type="button"
                className="button button-small button-danger"
                disabled={pending}
                autoFocus
                onClick={async () => (await run(onBan())) && setPanel(null)}
              >
                לחסום IP
              </button>
            )}
            <button type="button" className="button button-small button-quiet" onClick={() => setPanel(null)}>
              {player.ip ? "לבטל" : "לסגור"}
            </button>
          </div>
        </div>
      )}
      {panel === "password" && <PasswordReset name={player.name} onReset={onReset} onClose={() => setPanel(null)} />}
    </li>
  );
}

function Rename({
  player,
  onRename,
  onClose,
}: {
  player: OwnerPlayer;
  onRename: (name: { firstName: string; lastName: string }) => Promise<FieldErrors | null>;
  onClose: () => void;
}) {
  const [name, setName] = useState({ firstName: player.firstName, lastName: player.lastName });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [pending, setPending] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    const found = validateName(name);
    setErrors(found);
    if (Object.keys(found).length) return;
    setPending(true);
    const refused = await onRename(name);
    setPending(false);
    if (refused) setErrors(refused);
    else onClose();
  }

  const field = (key: "firstName" | "lastName", label: string) => {
    const id = `${key}-${player.id}`;
    return (
      <div className="field">
        <label htmlFor={id}>{label}</label>
        <input
          id={id}
          value={name[key]}
          autoFocus={key === "firstName"}
          autoComplete="off"
          aria-invalid={Boolean(errors[key])}
          aria-describedby={`${id}-note`}
          onChange={(event) => {
            setName({ ...name, [key]: event.target.value });
            setErrors({ ...errors, [key]: undefined });
          }}
        />
        <p id={`${id}-note`} className="field-note is-error">
          {errors[key]}
        </p>
      </div>
    );
  };

  return (
    <form
      className="owner-confirm"
      onSubmit={save}
      onKeyDown={(event) => event.key === "Escape" && onClose()}
      noValidate
    >
      <div className="field-pair">
        {field("firstName", "שם")}
        {field("lastName", "שם משפחה (לא חובה)")}
      </div>
      <p>אחרי השמירה מתחברים עם השם החדש. הסיסמה והמילה לא משתנות.</p>
      <div className="owner-buttons">
        <button className="button button-small" disabled={pending}>
          לשמור שם
        </button>
        <button type="button" className="button button-small button-quiet" onClick={onClose}>
          לבטל
        </button>
      </div>
    </form>
  );
}

/** Confirms first, then shows the new password. It can't be shown again after closing. */
function PasswordReset({
  name,
  onReset,
  onClose,
}: {
  name: string;
  onReset: () => Promise<string | null>;
  onClose: () => void;
}) {
  const [password, setPassword] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [copied, setCopied] = useState(false);

  async function confirm() {
    setPending(true);
    setPassword(await onReset());
    setPending(false);
  }

  async function copy() {
    // Blocked clipboard access is harmless: the password stays on screen and can be selected.
    await navigator.clipboard.writeText(password!).then(
      () => setCopied(true),
      () => {},
    );
  }

  return (
    <div className="owner-confirm">
      {password === null ? (
        <>
          <p>
            לאפס את הסיסמה של <bdi>{name}</bdi>? הסיסמה הנוכחית תפסיק לעבוד, וכל המכשירים שמחוברים לחשבון ינותקו.
          </p>
          <div className="owner-buttons">
            <button type="button" className="button button-small" disabled={pending} onClick={confirm} autoFocus>
              לאפס סיסמה
            </button>
            <button type="button" className="button button-small button-quiet" onClick={onClose}>
              לבטל
            </button>
          </div>
        </>
      ) : (
        <>
          <div role="status">
            <p>
              הסיסמה החדשה של <bdi>{name}</bdi>:
            </p>
            <p className="owner-password">
              <bdi dir="ltr">{password}</bdi>
            </p>
            <p className="field-note">היא מוצגת רק עכשיו. כדאי לשלוח אותה בהודעה פרטית.</p>
          </div>
          <div className="owner-buttons">
            <button type="button" className="button button-small" onClick={copy}>
              {copied ? "הועתקה" : "להעתיק סיסמה"}
            </button>
            <button type="button" className="button button-small button-quiet" onClick={onClose}>
              לסגור
            </button>
          </div>
        </>
      )}
    </div>
  );
}
