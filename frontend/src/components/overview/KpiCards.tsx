import { formatDurationShort } from "@/api/client";
import type { MetricsOut } from "@/api/types";
import { NumberRoll } from "@/components/number-roll";
import { Skeleton } from "@/components/ui/skeleton";
import { SpotlightCard } from "@/components/ui/spotlight-card";

interface KpiCardsProps {
  metrics: MetricsOut | null;
  loading: boolean;
}

const INT_FMT: Intl.NumberFormatOptions = { maximumFractionDigits: 0 };
const PCT_FMT: Intl.NumberFormatOptions = { minimumFractionDigits: 1, maximumFractionDigits: 1 };
const INR_FMT: Intl.NumberFormatOptions = { minimumFractionDigits: 2, maximumFractionDigits: 2 };

/** Accessible 16-tick segmented meter inspired by shadcnuikit KPI Card #2. */
function TickMeter({
  label,
  percent,
  tone = "neutral",
}: {
  label: string;
  percent: number;
  tone?: "neutral" | "emerald" | "amber";
}) {
  const clamped = Math.max(0, Math.min(100, percent));
  const filled = Math.round((clamped / 100) * 16);
  const activeColor =
    tone === "emerald"
      ? "bg-[var(--status-emerald)]"
      : tone === "amber"
        ? "bg-[var(--status-amber)]"
        : "bg-[var(--ink-primary)]";

  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clamped)}
      className="mt-3 flex h-3 items-center gap-[3px]"
    >
      {Array.from({ length: 16 }).map((_, idx) => (
        <span
          key={idx}
          className={`h-full flex-1 rounded-[2px] transition-colors ${
            idx < filled ? activeColor : "bg-[var(--border-hairline)]"
          }`}
        />
      ))}
    </div>
  );
}

export function KpiCards({ metrics, loading }: KpiCardsProps) {
  if (loading && !metrics) {
    return (
      <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <div
            key={i}
            className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-elevated)] p-4"
          >
            <Skeleton className="h-4 w-24" />
            <Skeleton className="mt-3 h-8 w-20" />
            <Skeleton className="mt-3 h-3 w-full" />
            <Skeleton className="mt-2.5 h-3.5 w-32" />
          </div>
        ))}
      </div>
    );
  }

  const m = metrics;
  const total = Math.max(m?.total_ndrs ?? 0, 1);
  const contactedPct = ((m?.contacted ?? 0) / total) * 100;
  const resolvedPct = ((m?.resolved ?? 0) / total) * 100;
  const rescuedPct = m?.rescued_pct ?? 0;
  const ttrHealthPct =
    m?.median_ttr_seconds == null ? 0 : Math.max(15, Math.min(100, 100 - (m.median_ttr_seconds / 7200) * 100));
  const costEfficiencyPct = Math.max(
    12,
    Math.min(100, 100 - ((m?.est_blended_cost_per_rescued_inr ?? 0) / 10) * 100),
  );

  const cards = [
    {
      label: "Contacted NDRs",
      badge: `${m?.open_count ?? 0} open`,
      tone: "neutral" as const,
      percent: contactedPct,
      valueNode: (
        <NumberRoll value={m?.contacted ?? 0} format={INT_FMT} locales="en-IN" duration={480} />
      ),
      footTitle: `${m?.total_ndrs ?? 0} total ingested`,
      footSub: m?.include_eval ? "Includes eval runs" : "Live pilot cohort",
    },
    {
      label: "Resolved",
      badge: `${m?.rescued_count ?? 0} rescued`,
      tone: "emerald" as const,
      percent: resolvedPct,
      valueNode: (
        <NumberRoll value={m?.resolved ?? 0} format={INT_FMT} locales="en-IN" duration={480} />
      ),
      footTitle: `${m?.rto_count ?? 0} confirmed RTO`,
      footSub: `${m?.opted_out_count ?? 0} opted out · ${m?.escalated_count ?? 0} escalated`,
    },
    {
      label: "Rescued rate",
      badge: rescuedPct >= 60 ? "On target" : "Monitoring",
      tone: rescuedPct >= 60 ? ("emerald" as const) : ("amber" as const),
      percent: rescuedPct,
      valueNode: (
        <NumberRoll
          value={rescuedPct}
          format={PCT_FMT}
          locales="en-IN"
          suffix="%"
          duration={520}
        />
      ),
      footTitle: "Reattempt, address, or prepaid",
      footSub: "Excludes RTO & open threads",
    },
    {
      label: "Median TTR",
      badge: "IST SLA",
      tone: "neutral" as const,
      percent: ttrHealthPct,
      valueNode: <span>{formatDurationShort(m?.median_ttr_seconds ?? null)}</span>,
      footTitle: `Mean ${formatDurationShort(m?.mean_ttr_seconds ?? null)}`,
      footSub: "NDR attempt to TMS commit",
    },
    {
      label: "Est. ₹ / rescued",
      badge: "Blended",
      tone: "neutral" as const,
      percent: costEfficiencyPct,
      valueNode: (
        <NumberRoll
          value={m?.est_blended_cost_per_rescued_inr ?? 0}
          format={INR_FMT}
          locales="en-IN"
          prefix="₹"
          duration={520}
        />
      ),
      footTitle: `LLM spend ₹${(m?.est_llm_cost_inr ?? 0).toFixed(2)}`,
      footSub: "Includes ₹0.88 session est.",
    },
  ];

  return (
    <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
      {cards.map((card) => (
        <SpotlightCard
          key={card.label}
          className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-elevated)]"
        >
          <article className="flex h-full flex-col justify-between p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-[13px] font-medium text-[var(--ink-muted)]">
              {card.label}
            </span>
            <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--paper-wash)] px-2 py-0.5 text-[12px] font-medium text-[var(--ink-secondary)]">
              <span
                aria-hidden="true"
                className={`size-1.5 rounded-full ${
                  card.tone === "emerald"
                    ? "bg-[var(--status-emerald)]"
                    : card.tone === "amber"
                      ? "bg-[var(--status-amber)]"
                      : "bg-[var(--ink-low)]"
                }`}
              />
              <span className="font-tech">{card.badge}</span>
            </span>
          </div>

          <div className="font-tech mt-3 text-[26px] leading-none font-semibold tracking-tight text-[var(--ink-primary)]">
            {card.valueNode}
          </div>

          <TickMeter label={card.label} percent={card.percent} tone={card.tone} />

          <div className="mt-3 space-y-0.5">
            <p className="truncate text-[13px] font-medium text-[var(--ink-secondary)]">
              {card.footTitle}
            </p>
            <p className="truncate text-[12px] text-[var(--ink-low)]">{card.footSub}</p>
          </div>
          </article>
        </SpotlightCard>
      ))}
    </div>
  );
}
