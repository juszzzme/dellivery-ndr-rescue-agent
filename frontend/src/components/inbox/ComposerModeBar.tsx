import { ChevronDown, ChevronUp, Clock, Loader2, Sparkles } from "lucide-react";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import type { OpsPersona } from "@/lib/avatars";
import { cn } from "@/lib/utils";

export type ComposerMode = "simulator" | "human";

interface ComposerModeBarProps {
  mode: ComposerMode;
  persona: OpsPersona;
  feedback: string | null;
  isEval: boolean;
  timingOut: boolean;
  mobileCollapsed: boolean;
  onToggleMobileCollapse: () => void;
  onModeChange: (next: ComposerMode) => void;
  onSimulateTimeout: () => void;
}

export function ComposerModeBar({
  mode,
  persona,
  feedback,
  isEval,
  timingOut,
  mobileCollapsed,
  onToggleMobileCollapse,
  onModeChange,
  onSimulateTimeout,
}: ComposerModeBarProps) {
  return (
    <div className="flex min-w-0 flex-wrap items-center justify-between gap-1.5 sm:gap-2">
      <div
        role="tablist"
        aria-label="Reply identity mode"
        className="inline-flex min-w-0 max-w-full items-center gap-1 rounded-xl border border-white/12 bg-[#0e0e13] p-0.5 sm:p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={mode === "simulator"}
          onClick={() => onModeChange("simulator")}
          className={cn(
            "inline-flex h-7 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-2 text-[12px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:h-8 lg:gap-2 lg:px-3 lg:text-[12.5px]",
            mode === "simulator"
              ? "silver-rim bg-white/[0.13] text-white"
              : "text-[var(--ink-secondary)] hover:bg-white/[0.04] hover:text-white",
          )}
        >
          <span
            aria-hidden="true"
            className={cn(
              "size-1.5 rounded-full lg:size-2",
              mode === "simulator" ? "bg-[var(--status-emerald)]" : "bg-white/25",
            )}
          />
          <Sparkles className="hidden size-3.5 text-white/80 lg:inline" aria-hidden="true" />
          <span className="lg:hidden">Simulator</span>
          <span className="hidden lg:inline">Customer Simulator</span>
          <span className="hidden rounded-md bg-white/[0.1] px-1.5 py-0.5 text-[11px] text-[var(--ink-secondary)] xl:inline">
            Buyer
          </span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={mode === "human"}
          onClick={() => onModeChange("human")}
          className={cn(
            "inline-flex h-7 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-2 text-[12px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:h-8 lg:gap-2 lg:px-3 lg:text-[12.5px]",
            mode === "human"
              ? "border border-[var(--bubble-human-border)] bg-[var(--bubble-human-bg)] text-[var(--status-amber)]"
              : "text-[var(--ink-secondary)] hover:bg-white/[0.04] hover:text-white",
          )}
        >
          <OpsAvatar role="human" persona={persona} size="sm" className="hidden size-5 lg:inline-flex" />
          <span className="lg:hidden">Ops</span>
          <span className="hidden lg:inline">Human Ops</span>
          <span className="hidden text-[12px] opacity-85 xl:inline">
            · {persona.name.split(" ")[0]}
          </span>
        </button>
      </div>

      <div className="flex min-w-0 items-center gap-1.5 sm:gap-2">
        {feedback && (
          <span
            aria-live="polite"
            className="font-tech hidden max-w-[180px] truncate text-[12px] text-[var(--status-emerald)] xl:inline"
          >
            {feedback}
          </span>
        )}
        {mode === "simulator" && (
          <button
            type="button"
            onClick={onSimulateTimeout}
            disabled={isEval || timingOut}
            title="Simulate customer timeout"
            aria-label="Simulate Timeout"
            className="inline-flex h-7 shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg border border-white/12 bg-[#101016] px-2 text-[12px] font-medium text-[var(--ink-secondary)] transition-colors hover:border-white/25 hover:bg-white/[0.06] hover:text-white disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring lg:h-8 lg:px-2.5 lg:text-[12.5px]"
          >
            {timingOut ? (
              <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Clock className="size-3.5" aria-hidden="true" />
            )}
            <span className="hidden sm:inline xl:hidden">Timeout</span>
            <span className="hidden xl:inline">Simulate Timeout</span>
          </button>
        )}

        <button
          type="button"
          onClick={onToggleMobileCollapse}
          aria-expanded={!mobileCollapsed}
          aria-label={mobileCollapsed ? "Expand reply box" : "Collapse reply box"}
          className="inline-flex h-7 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-white/12 bg-[#101016] px-2 text-[var(--ink-secondary)] hover:bg-white/[0.06] hover:text-white sm:hidden"
        >
          {mobileCollapsed ? (
            <ChevronUp className="size-3.5" aria-hidden="true" />
          ) : (
            <ChevronDown className="size-3.5" aria-hidden="true" />
          )}
        </button>
      </div>
    </div>
  );
}
