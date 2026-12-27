import { useCallback, useEffect, useRef, useState } from "react";

const POLL_MS = 10_000;

/**
 * Server state that refreshes while the tab is visible. A poll that was already in
 * flight when a newer result arrived is dropped, so it can't undo a fresh change.
 */
export function useLiveState<T>(initial: T, load: () => Promise<T>) {
  const [state, setState] = useState(initial);
  const version = useRef(0);
  const loader = useRef(load);
  loader.current = load;

  const apply = useCallback((next: T) => {
    version.current++;
    setState(next);
  }, []);

  const refresh = useCallback(async () => {
    const started = ++version.current;
    const next = await loader.current();
    if (version.current === started) setState(next);
    return next;
  }, []);

  useEffect(() => {
    const poll = () => {
      // A failed poll is retried on the next tick; the last good state stays on screen.
      if (document.visibilityState === "visible") refresh().catch(() => {});
    };
    const timer = setInterval(poll, POLL_MS);
    document.addEventListener("visibilitychange", poll);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
    };
  }, [refresh]);

  return { state, apply, refresh };
}
