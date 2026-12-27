"use client";

import { useRef } from "react";

export const RULES_TITLE = "חוקי המשחק (חשוב לקרוא)";

export function RulesContent() {
  return (
    <div className="rules">
      <p className="rules-lead">
        לכל משתתף יש <strong>מילה אחת אסורה</strong>.
      </p>
      <ul className="rules-list">
        <li>אסור להגיד את המילה עד סוף 2026, וגם לאורך כל המשחק ב־2027.</li>
        <li>אסור לכתוב את המילה.</li>
      </ul>
      <h3>אסור להגיד</h3>
      <ul className="rules-list rules-forbidden">
        <li>כ־70% מהמילה (חלק משמעותי או קרוב למילה)</li>
        <li>את המילה בעברית</li>
        <li>את המילה באנגלית</li>
        <li>מילה נרדפת (לדוגמה: שמש = חמה)</li>
        <li>את המילה ברבים</li>
      </ul>
      <p className="rules-verdict">פליטת פה = נפסלת. אין רחמים.</p>
      <h3>דוגמה: המילה שלך היא אור</h3>
      <dl className="rules-example">
        <div>
          <dt>
            אמרת <bdi>FLIGHT</bdi> (טיסה)
          </dt>
          <dd>
            <strong>לא נפסלת</strong>, כי זו מילה שונה.
          </dd>
        </div>
        <div className="is-out">
          <dt>
            אמרת <bdi>LightPool</bdi>
          </dt>
          <dd>
            <strong>נפסלת</strong>, כי משמעות המילה היא אור.
          </dd>
        </div>
      </dl>
    </div>
  );
}

export function RulesCard() {
  return (
    <section className="card" aria-labelledby="rules-title">
      <h2 id="rules-title">{RULES_TITLE}</h2>
      <RulesContent />
    </section>
  );
}

export function RulesButton({ className }: { className: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const body = useRef<HTMLDivElement>(null);

  function open() {
    dialog.current?.showModal();
    // The browser would focus the button at the bottom and scroll past the rules.
    body.current?.focus();
  }

  return (
    <>
      <button type="button" className={className} onClick={open}>
        חוקי המשחק
      </button>
      <dialog
        ref={dialog}
        className="dialog"
        aria-label={RULES_TITLE}
        onClick={(event) => event.target === dialog.current && dialog.current.close()}
      >
        <div ref={body} className="dialog-body" tabIndex={-1}>
          <h2>{RULES_TITLE}</h2>
          <RulesContent />
          <form method="dialog">
            <button className="button">הבנתי</button>
          </form>
        </div>
      </dialog>
    </>
  );
}
