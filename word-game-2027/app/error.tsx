"use client";

import { Logo } from "@/components/Logo";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="shell">
      <Logo />
      <section className="notice">
        <h2>הדף לא נטען</h2>
        <p>יש כרגע בעיה בחיבור לשרת. המילה והחשבון שלך שמורים.</p>
        <button className="button" onClick={reset}>
          לטעון שוב
        </button>
      </section>
    </main>
  );
}
