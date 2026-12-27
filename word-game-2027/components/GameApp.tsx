"use client";

import Link from "next/link";
import { useCallback, useState, type KeyboardEvent } from "react";
import type { GameState, Me } from "@/lib/types";
import { fullName } from "@/lib/validation";
import { api, ApiError } from "./api";
import { AuthScreen } from "./AuthScreen";
import { Board } from "./Board";
import { Ceremony } from "./Ceremony";
import { Countdown, deadlineText } from "./Countdown";
import { Logo } from "./Logo";
import { RulesButton, RulesCard } from "./Rules";
import { StatusBadge } from "./StatusBadge";
import { useLiveState } from "./useLiveState";
import { Word } from "./Word";

export function GameApp({ initial }: { initial: GameState }) {
  const { state, apply, refresh } = useLiveState(initial, () => api<GameState>("state"));
  const [ceremony, setCeremony] = useState(Boolean(initial.me?.revealAt));
  const { game, banned, me, players } = state;
  const sync = useCallback(() => void refresh().catch(() => {}), [refresh]);

  // Signing in on a second device can land in the middle of a reveal.
  if (me?.revealAt && !ceremony) setCeremony(true);
  // Signed out, or the owner deleted the word while it was on screen.
  if (ceremony && !me?.revealAt && !me?.word) setCeremony(false);

  async function signOut() {
    await api("auth/sign-out", "POST");
    await refresh();
  }

  let screen;
  if (banned) {
    screen = <Banned onDone={refresh} />;
  } else if (!me) {
    screen = (
      <>
        <Countdown game={game} onZero={sync} />
        <AuthScreen open={game.open} onDone={refresh} />
      </>
    );
  } else if (ceremony) {
    screen = <Ceremony state={state} refresh={refresh} onContinue={() => setCeremony(false)} />;
  } else if (me.word && players) {
    screen = <Tabs me={me} word={me.word} players={players} />;
  } else if (game.open) {
    screen = (
      <>
        <Countdown game={game} onZero={sync} />
        <Generator name={me.firstName} onClaimed={apply} onClosed={sync} />
        <RulesCard />
      </>
    );
  } else {
    screen = (
      <section className="notice">
        <h2>המשחק כבר התחיל</h2>
        <p>
          אפשר היה לקבל מילה עד {deadlineText(game)}, ולחשבון של {me.firstName} עוד לא הייתה מילה.
        </p>
      </section>
    );
  }

  return (
    <main className="shell">
      <Logo compact={Boolean(me)} />
      {!ceremony && (
        <nav className="bar" aria-label="תפריט">
          <RulesButton className="link" />
          {me?.isOwner && (
            <Link className="link" href="/owner">
              ניהול המשחק
            </Link>
          )}
          {me && (
            <button type="button" className="link" onClick={() => signOut().catch(sync)}>
              להתנתק
            </button>
          )}
        </nav>
      )}
      {screen}
    </main>
  );
}

/** The owner can still sign in from a blocked network, to lift the block. */
function Banned({ onDone }: { onDone: () => Promise<unknown> }) {
  const [signIn, setSignIn] = useState(false);
  return (
    <>
      <section className="notice">
        <h2>הגישה נחסמה</h2>
        <p>מנהל המשחק חסם את הכניסה מהרשת הזאת. אם זאת טעות, כדאי לפנות אליו.</p>
        {!signIn && (
          <button type="button" className="link" onClick={() => setSignIn(true)}>
            כניסה למנהל המשחק
          </button>
        )}
      </section>
      {signIn && <AuthScreen open={false} onDone={onDone} />}
    </>
  );
}

function Generator({
  name,
  onClaimed,
  onClosed,
}: {
  name: string;
  onClaimed: (state: GameState) => void;
  onClosed: () => void;
}) {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState("");

  async function claim() {
    setPending(true);
    setMessage("");
    try {
      onClaimed(await api<GameState>("word", "POST"));
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setPending(false);
      setMessage(error.message);
      if (["GAME_STARTED", "SIGNED_OUT", "BANNED"].includes(error.code)) onClosed();
    }
  }

  return (
    <section className="generator">
      <h2>
        <bdi>{name}</bdi>, המילה שלך מחכה
      </h2>
      <button className="button button-huge" onClick={claim} disabled={pending}>
        יצירת מילה
      </button>
      <p>מגרילים פעם אחת בלבד. המילה ננעלת ברגע הלחיצה, אז כדאי לקרוא קודם את החוקים.</p>
      <p className="form-message" role="alert">
        {message}
      </p>
    </section>
  );
}

const TABS = [
  { id: "word", label: "המילה שלי ל-2027" },
  { id: "board", label: "לוח השחקנים" },
] as const;

function Tabs({ me, word, players }: { me: Me; word: string; players: NonNullable<GameState["players"]> }) {
  const [tab, setTab] = useState<(typeof TABS)[number]["id"]>("word");

  function onKeyDown(event: KeyboardEvent) {
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    const next = tab === "word" ? "board" : "word";
    setTab(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  return (
    <>
      <div className="tabs" role="tablist" aria-label="אזורי המשחק" onKeyDown={onKeyDown}>
        {TABS.map(({ id, label }) => (
          <button
            key={id}
            id={`tab-${id}`}
            role="tab"
            aria-selected={tab === id}
            aria-controls="tab-panel"
            tabIndex={tab === id ? 0 : -1}
            onClick={() => setTab(id)}
          >
            {label}
          </button>
        ))}
      </div>
      <section id="tab-panel" role="tabpanel" aria-labelledby={`tab-${tab}`}>
        {tab === "word" ? (
          <div className={me.disqualified ? "my-word is-out" : "my-word"}>
            <p className="my-word-name">
              <bdi>
                {fullName(me.firstName, me.lastName)}
              </bdi>
              <StatusBadge out={me.disqualified} active="פעיל" />
            </p>
            <div className="reel">
              <div className="reel-window">
                <Word struck={me.disqualified}>{word}</Word>
              </div>
            </div>
            <p>
              {me.disqualified
                ? "המילה נאמרה, והמשחק נגמר מבחינתך."
                : "זאת המילה שאסור לך להגיד ולכתוב. גם לא באנגלית, ברבים או במילה נרדפת."}
            </p>
            <RulesButton className="button button-quiet" />
          </div>
        ) : (
          <Board players={players} myId={me.id} />
        )}
      </section>
    </>
  );
}
