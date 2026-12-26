/**
 * IST (`Asia/Kolkata`) non-Sunday reattempt date helper mirroring `backend/app/agent/dates.py`.
 * Valid window: `[today_ist .. today_ist + 3]` excluding Sundays (`weekday === 0`).
 */

export interface IstDateOption {
  iso: string;
  label: string;
  weekday: string;
  isToday: boolean;
}

function getTodayIstParts(): { year: number; month: number; day: number } {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());

  const year = Number(parts.find((p) => p.type === "year")?.value ?? "2026");
  const month = Number(parts.find((p) => p.type === "month")?.value ?? "1");
  const day = Number(parts.find((p) => p.type === "day")?.value ?? "1");
  return { year, month, day };
}

export function getValidIstReattemptDates(): IstDateOption[] {
  const { year, month, day } = getTodayIstParts();
  const baseUtc = Date.UTC(year, month - 1, day, 12, 0, 0);
  const options: IstDateOption[] = [];

  for (let offset = 0; offset <= 3; offset += 1) {
    const dt = new Date(baseUtc + offset * 86_400_000);
    // 0 = Sunday in UTC (noon UTC matches the exact calendar date in IST)
    if (dt.getUTCDay() === 0) continue;

    const y = dt.getUTCFullYear();
    const m = String(dt.getUTCMonth() + 1).padStart(2, "0");
    const d = String(dt.getUTCDate()).padStart(2, "0");
    const iso = `${y}-${m}-${d}`;
    const weekday = new Intl.DateTimeFormat("en-IN", {
      timeZone: "UTC",
      weekday: "short",
    }).format(dt);
    const shortDate = new Intl.DateTimeFormat("en-IN", {
      timeZone: "UTC",
      day: "2-digit",
      month: "short",
    }).format(dt);

    options.push({
      iso,
      weekday,
      label: offset === 0 ? `Today · ${shortDate}` : `${weekday} · ${shortDate}`,
      isToday: offset === 0,
    });
  }

  return options;
}
