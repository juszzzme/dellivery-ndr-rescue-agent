import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useSmartPoll } from "@/hooks/useSmartPoll";

function setDocumentHidden(hidden: boolean) {
  Object.defineProperty(document, "hidden", {
    configurable: true,
    get: () => hidden,
  });
}

describe("useSmartPoll (Neon Free quota invariant)", () => {
  afterEach(() => {
    setDocumentHidden(false);
    vi.useRealTimers();
  });

  it("polls while visible, pauses strictly when document.hidden=true, and refreshes on return", async () => {
    vi.useFakeTimers();
    setDocumentHidden(false);

    const fetcher = vi.fn().mockResolvedValue(undefined);
    renderHook(() => useSmartPoll(fetcher, [], { intervalMs: 2500, enabled: true }));

    // Initial mount call
    expect(fetcher).toHaveBeenCalledTimes(1);

    // Next interval fires while visible
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2500);
    });
    expect(fetcher).toHaveBeenCalledTimes(2);

    // Hide tab -> ZERO polling calls even after 30 seconds
    setDocumentHidden(true);
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });
    expect(fetcher).toHaveBeenCalledTimes(2);

    // Return to tab -> fires 1 immediate refresh
    setDocumentHidden(false);
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    expect(fetcher).toHaveBeenCalledTimes(3);
  });

  it("does not poll when enabled=false", async () => {
    vi.useFakeTimers();
    const fetcher = vi.fn().mockResolvedValue(undefined);
    renderHook(() => useSmartPoll(fetcher, [], { intervalMs: 1000, enabled: false }));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(fetcher).not.toHaveBeenCalled();
  });
});
