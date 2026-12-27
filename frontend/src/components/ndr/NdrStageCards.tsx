import { AlertCircle, CheckCircle2, RotateCcw } from "lucide-react";
import type { FunnelTab } from "@/components/ndr/NdrFiltersBar";
import { cn } from "@/lib/utils";

interface NdrStageCardsProps {
  activeTab: FunnelTab;
  counts: { required: number; requested: number; closed: number };
  onSelectTab: (tab: FunnelTab) => void;
}

export function NdrStageCards({ activeTab, counts, onSelectTab }: NdrStageCardsProps) {
  const buckets: Array<{
    key: FunnelTab;
    title: string;
    hint: string;
    count: number;
    icon: typeof AlertCircle;
    dot: string;
  }> = [
    {
      key: "required",
      title: "Needs Action",
      hint: "Awaiting buyer confirmation or ops intervention before next attempt.",
      count: counts.required,
      icon: AlertCircle,
      dot: "bg-[var(--status-amber)]",
    },
    {
      key: "requested",
      title: "Rescued",
      hint: "Confirmed by buyer and committed cleanly to Dellivery TMS.",
      count: counts.requested,
      icon: CheckCircle2,
      dot: "bg-[var(--status-emerald)]",
    },
    {
      key: "closed",
      title: "Closed / RTO",
      hint: "Confirmed return-to-origin or permanently opted out via STOP.",
      count: counts.closed,
      icon: RotateCcw,
      dot: "bg-[var(--ink-low)]",
    },
  ];

  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {buckets.map((b) => {
        const Icon = b.icon;
        const active = activeTab === b.key;
        return (
          <button
            key={b.key}
            type="button"
            onClick={() => onSelectTab(b.key)}
            aria-pressed={active}
            className={cn(
              "flex cursor-pointer flex-col items-start rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              active
                ? "silver-rim border-white/22 bg-[#121218]"
                : "border-[var(--border-hairline)] bg-[#09090d] hover:border-white/15 hover:bg-[#0e0e13]",
            )}
          >
            <div className="flex w-full items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 text-[13px] font-semibold text-[var(--ink-primary)]">
                <span aria-hidden="true" className={`size-2 rounded-full ${b.dot}`} />
                <span>{b.title}</span>
              </span>
              <span className="font-tech inline-flex items-center gap-1 text-[16px] font-semibold text-white">
                {b.count}
                <Icon className="size-3.5 text-[var(--ink-low)]" aria-hidden="true" />
              </span>
            </div>
            <p className="mt-1.5 text-[12px] leading-relaxed text-[var(--ink-muted)]">{b.hint}</p>
          </button>
        );
      })}
    </div>
  );
}
