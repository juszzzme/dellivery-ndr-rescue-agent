import { useCallback, useEffect, useRef } from "react";

interface UseSmartPollOptions {
  /** Poll interval in ms (defaults to 2500ms per PRD Neon-safe cadence). */
  intervalMs?: number;
  /** Disable polling cleanly when route/modal does not need live updates. */
  enabled?: boolean;
}

/**
 * Neon Free quota-safe polling hook:
 * - Fires immediately when mounted or dependencies change.
 * - Pauses strictly when `document.hidden === true` (0 idle DB queries!).
 * - Fires 1 immediate refresh on `visibilitychange` back to visible.
 * - Cancels in-flight requests via `AbortController` on cleanup or re-poll.
 */
export function useSmartPoll(
  fetcher: (signal: AbortSignal) => Promise<void> | void,
  deps: readonly unknown[],
  { intervalMs = 2500, enabled = true }: UseSmartPollOptions = {},
): { refreshNow: () => void } {
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const abortRef = useRef<AbortController | null>(null);
  const timerRef = useRef<number | null>(null);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const runOnce = useCallback(() => {
    if (!enabled || document.hidden) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    Promise.resolve(fetcherRef.current(controller.signal))
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
      })
      .finally(() => {
        if (controller.signal.aborted || !enabled || document.hidden) return;
        clearTimer();
        timerRef.current = window.setTimeout(runOnce, intervalMs);
      });
  }, [enabled, intervalMs, clearTimer]);

  useEffect(() => {
    if (!enabled) {
      clearTimer();
      abortRef.current?.abort();
      return;
    }

    runOnce();

    const onVisibility = () => {
      if (document.hidden) {
        clearTimer();
        abortRef.current?.abort();
      } else {
        clearTimer();
        runOnce();
      }
    };

    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      clearTimer();
      abortRef.current?.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, intervalMs, runOnce, ...deps]);

  const refreshNow = useCallback(() => {
    clearTimer();
    runOnce();
  }, [clearTimer, runOnce]);

  return { refreshNow };
}
