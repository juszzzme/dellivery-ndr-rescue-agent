import { afterEach, describe, expect, it, vi } from "vitest";
import { getValidIstReattemptDates } from "@/lib/istDates";

describe("getValidIstReattemptDates", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("excludes Sunday when today_ist itself is Sunday (2026-12-27 IST)", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-27T06:00:00+05:30"));

    const dates = getValidIstReattemptDates();
    expect(dates.map((d) => d.iso)).toEqual(["2026-12-28", "2026-12-29", "2026-12-30"]);
    expect(dates.every((d) => d.weekday !== "Sun")).toBe(true);
    expect(dates.every((d) => !d.isToday)).toBe(true);
  });

  it("returns 3 valid non-Sunday dates when window spans a Sunday (Fri 2026-12-25 IST)", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-25T15:00:00+05:30"));

    const dates = getValidIstReattemptDates();
    expect(dates.map((d) => d.iso)).toEqual(["2026-12-25", "2026-12-26", "2026-12-28"]);
    expect(dates[0]?.isToday).toBe(true);
  });

  it("uses IST calendar date across UTC midnight boundary (2026-12-27T20:00Z == 2026-12-28 01:30 IST)", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-27T20:00:00Z"));

    const dates = getValidIstReattemptDates();
    expect(dates[0]?.iso).toBe("2026-12-28");
    expect(dates[0]?.isToday).toBe(true);
    expect(dates).toHaveLength(4);
  });
});
