"use client";

import { useEffect, useRef, useState } from "react";
import type { GameClock } from "@/lib/types";

/** The last minute in which a word can be claimed, e.g. "31.12 בשעה 23:59". */
export function deadlineText({ startsAt, timezone }: GameClock) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: timezone,
    day: "numeric",
    month: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).formatToParts(Date.parse(startsAt) - 60_000);
  const get = (type: string) => parts.find((part) => part.type === type)!.value;
  return `${Number(get("day"))}.${Number(get("month"))} בשעה ${get("hour")}:${get("minute")}`;
}

const two = (value: number) => String(value).padStart(2, "0");

export function Countdown({ game, onZero }: { game: GameClock; onZero: () => void }) {
  const serverNow = Date.parse(game.now);
  const [now, setNow] = useState(serverNow);
  const zero = useRef(onZero);
  zero.current = onZero;

  const startsAt = Date.parse(game.startsAt);
  useEffect(() => {
    const offset = serverNow - Date.now();
    setNow(serverNow);
    const timer = setInterval(() => {
      const current = Date.now() + offset;
      setNow(current);
      if (current >= startsAt) {
        clearInterval(timer);
        zero.current();
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [serverNow, startsAt]);

  if (!game.open) {
    return (
      <p className="deadline deadline-closed">
        <strong>המשחק כבר התחיל</strong>
        <span>ההרשמה נסגרה ב־{deadlineText(game)}</span>
      </p>
    );
  }

  const left = Math.max(0, Math.floor((startsAt - now) / 1000));
  const units = [
    ["ימים", Math.floor(left / 86_400)],
    ["שעות", Math.floor(left / 3600) % 24],
    ["דקות", Math.floor(left / 60) % 60],
    ["שניות", left % 60],
  ] as const;
  return (
    <div className="deadline">
      <strong>אפשר לקבל מילה עד {deadlineText(game)}</strong>
      <dl className="countdown" role="timer" aria-label="הזמן שנשאר עד תחילת המשחק">
        {units.map(([label, value]) => (
          <div key={label}>
            <dd>{two(value)}</dd>
            <dt>{label}</dt>
          </div>
        ))}
      </dl>
    </div>
  );
}
