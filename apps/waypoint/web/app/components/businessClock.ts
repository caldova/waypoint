import { useEffect, useState } from "react";
import { useOutletContext } from "react-router";

/**
 * Business clock. Normally the browser clock. When the server pins business dates (the
 * offline local mode), `/api/clock` returns the server's business "now" and pages measure
 * elapsed and relative times against it, so timers keep ticking against pinned dates.
 */
const RESYNC_MS = 30_000;

async function fetchOffsetMs(): Promise<number> {
  try {
    const response = await fetch("/api/clock");
    if (!response.ok) return 0;
    const body: { now?: string } = await response.json();
    const serverNow = body.now ? Date.parse(body.now) : Number.NaN;
    return Number.isFinite(serverNow) ? serverNow - Date.now() : 0;
  } catch {
    return 0;
  }
}

/** True when the root loader runs the offline local bundle (`env.localBundle`). */
export function useLocalBundle(): boolean {
  const context = useOutletContext<
    { env?: { localBundle?: boolean } } | undefined
  >();
  return Boolean(context?.env?.localBundle);
}

/** Offset for the current route, enabled by the root loader's `env.localBundle`. */
export function useBusinessClock(): number {
  return useBusinessClockOffset(useLocalBundle());
}

/** Offset (ms) to add to `Date.now()`; always 0 unless `enabled`. */
export function useBusinessClockOffset(enabled: boolean): number {
  const [offsetMs, setOffsetMs] = useState(0);
  useEffect(() => {
    if (!enabled) {
      setOffsetMs(0);
      return;
    }
    let cancelled = false;
    const sync = () =>
      void fetchOffsetMs().then((value) => {
        if (!cancelled) setOffsetMs(value);
      });
    sync();
    const id = window.setInterval(sync, RESYNC_MS);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [enabled]);
  return offsetMs;
}
