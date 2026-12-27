export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <h1 className={compact ? "logo logo-compact" : "logo"} aria-label="משחק המילים 2027">
      <span aria-hidden="true">משחק המילים</span>
      <span className="dials" dir="ltr" aria-hidden="true">
        {[..."2027"].map((digit, index) => (
          <span className="dial" key={index}>
            {digit}
          </span>
        ))}
      </span>
    </h1>
  );
}
