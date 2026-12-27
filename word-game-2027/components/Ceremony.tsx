"use client";

import { useEffect, useRef, useState, type CSSProperties } from "react";
import type { GameState } from "@/lib/types";
import { WORDS } from "@/lib/words";
import { Word } from "./Word";

const DURATION = 30;
const CRUISE_UNTIL = 18;
const FAST = 13; // words per second
const SLOW = 0.6;
const LAND_MS = 1100;
const ROWS = [-1, 0, 1, 2];

const CUES = [
  { from: 0, text: "מערבבים את המילון" },
  { from: 8, text: "אולי זאת המילה שיוצאת לך הכי הרבה מהפה" },
  { from: 16, text: "הגלגל מאט" },
  { from: 23, text: "אין דרך חזרה" },
  { from: 27, text: "ננעל…" },
];

/** How many words have rolled past after `t` seconds: steady speed, then a long brake. */
function distance(t: number) {
  if (t <= CRUISE_UNTIL) return FAST * t;
  const brake = DURATION - CRUISE_UNTIL;
  const u = Math.min(1, (t - CRUISE_UNTIL) / brake);
  const braking = brake * (SLOW * u + ((FAST - SLOW) * (1 - (1 - u) ** 3)) / 3);
  return FAST * CRUISE_UNTIL + braking + Math.max(0, t - DURATION) * SLOW;
}

function shuffled(words: string[]) {
  const list = [...words];
  for (let i = list.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [list[i], list[j]] = [list[j], list[i]];
  }
  return list;
}

export function Ceremony({
  state,
  refresh,
  onContinue,
}: {
  state: GameState;
  refresh: () => Promise<GameState>;
  onContinue: () => void;
}) {
  // The end time comes from the server, so a page refresh resumes mid-spin.
  const [endsAt] = useState(() => {
    const { me, game } = state;
    return me?.revealAt ? Date.now() + Date.parse(me.revealAt) - Date.parse(game.now) : Date.now();
  });
  const [seconds, setSeconds] = useState(DURATION);
  const [landed, setLanded] = useState(false);
  const [offline, setOffline] = useState(false);
  const [sound, setSound] = useState(false);
  const rows = useRef<(HTMLSpanElement | null)[]>([]);
  const stage = useRef<HTMLElement>(null);
  const finalWord = useRef<string | null>(null);
  const audio = useRef<AudioContext | null>(null);
  const soundOn = useRef(false);
  const continueButton = useRef<HTMLButtonElement>(null);

  const word = state.me?.word ?? null;
  finalWord.current = word;

  function beep(frequency: number, length: number, volume: number) {
    const context = audio.current;
    if (!context || !soundOn.current) return;
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    oscillator.type = "triangle";
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(volume, context.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + length);
    oscillator.connect(gain).connect(context.destination);
    oscillator.start();
    oscillator.stop(context.currentTime + length);
  }

  function toggleSound() {
    audio.current ??= new AudioContext();
    void audio.current.resume();
    soundOn.current = !sound;
    setSound(!sound);
  }

  // Spin.
  useEffect(() => {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const words = shuffled(WORDS);
    let landing: { from: number; to: number; at: number } | null = null;
    let lastStep = -1;
    let frame = 0;

    const draw = (time: number) => {
      const t = Math.max(0, DURATION - (endsAt - Date.now()) / 1000);
      const heat = Math.min(1, t / DURATION);
      let position = still ? Math.floor(t) : distance(t);

      if (t >= DURATION && finalWord.current && !landing) {
        landing = { from: position, to: Math.ceil(position) + 1, at: time };
      }
      if (landing) {
        const u = still ? 1 : Math.min(1, (time - landing.at) / LAND_MS);
        position = landing.from + (landing.to - landing.from) * (1 - (1 - u) ** 3);
      }

      const step = Math.floor(position);
      ROWS.forEach((row, index) => {
        const element = rows.current[index];
        if (!element) return;
        const number = step + row;
        const offset = number - position;
        const text = landing && number === landing.to ? finalWord.current! : words[(number + words.length) % words.length];
        if (element.textContent !== text) element.textContent = text;
        element.style.transform = `translateY(${offset * 92}%) rotateX(${offset * -42}deg)`;
        element.style.opacity = String(Math.max(0, 1 - Math.abs(offset) * 0.72));
      });

      if (step !== lastStep) {
        lastStep = step;
        beep(260 + heat * 420, 0.05, 0.05 + heat * 0.06);
      }
      stage.current?.style.setProperty("--heat", heat.toFixed(3));
      setSeconds(Math.max(0, Math.ceil(DURATION - t)));

      if (landing && position === landing.to) {
        beep(196, 0.9, 0.2);
        beep(392, 1.4, 0.16);
        setLanded(true);
        return;
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [endsAt]);

  // The server only hands over the word once the time is up, so ask then, and keep asking.
  useEffect(() => {
    if (word) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const ask = async () => {
      const ok = await refresh().then(
        () => true,
        () => false,
      );
      if (stopped) return;
      setOffline(!ok);
      timer = setTimeout(ask, ok ? 400 : 2000);
    };
    timer = setTimeout(ask, Math.max(0, endsAt - Date.now()) + 50);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [endsAt, word, refresh]);

  useEffect(() => () => void audio.current?.close(), []);
  useEffect(() => {
    if (landed) continueButton.current?.focus();
  }, [landed]);

  const elapsed = DURATION - seconds;
  const cue = CUES.findLast((item) => elapsed >= item.from)!.text;

  return (
    <section
      ref={stage}
      className={landed ? "ceremony is-landed" : "ceremony"}
      style={{ "--heat": 0 } as CSSProperties}
    >
      <h2>המילה שאתה לא יכול להגיד ל2027 היא..</h2>
      <div className="reel">
        <div className="reel-window">
          {landed && word ? (
            <p className="reel-final" role="status">
              <Word>{word}</Word>
            </p>
          ) : (
            <div className="reel-drum" aria-hidden="true">
              {ROWS.map((row, index) => (
                <span
                  key={row}
                  className="reel-row"
                  ref={(element) => {
                    rows.current[index] = element;
                  }}
                />
              ))}
            </div>
          )}
        </div>
      </div>
      {landed ? (
        <div className="ceremony-foot">
          <p>המילה ננעלה על השם שלך ואי אפשר להחליף אותה.</p>
          <button ref={continueButton} className="button" onClick={onContinue}>
            למילה שלי וללוח השחקנים
          </button>
        </div>
      ) : (
        <div className="ceremony-foot">
          <div
            className="progress"
            role="progressbar"
            aria-label="הזמן עד שהמילה נחשפת"
            aria-valuemin={0}
            aria-valuemax={DURATION}
            aria-valuenow={elapsed}
          >
            <span />
          </div>
          <div className="ceremony-cue">
            <p>{offline ? "החיבור נקטע. המילה שלך שמורה ותופיע כשהוא יחזור" : cue}</p>
            <span className="ceremony-seconds" aria-hidden="true">
              {seconds}
            </span>
          </div>
          <button type="button" className="link" aria-pressed={sound} onClick={toggleSound}>
            {sound ? "להשתיק" : "להפעיל צליל"}
          </button>
        </div>
      )}
    </section>
  );
}
