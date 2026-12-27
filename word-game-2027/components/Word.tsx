import type { CSSProperties } from "react";

/** Sets a word as large as its container allows, whatever its length. */
export function Word({ children, struck = false }: { children: string; struck?: boolean }) {
  return (
    <span className="word-fit" style={{ "--len": Math.max(children.length, 3) } as CSSProperties}>
      <bdi className={struck ? "word struck" : "word"}>{children}</bdi>
    </span>
  );
}
