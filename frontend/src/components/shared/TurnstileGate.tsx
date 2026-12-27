import { Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import { useOps } from "@/context/OpsContext";
import { useTurnstileGate } from "@/hooks/useTurnstileGate";

interface TurnstileGateProps {
  enabled: boolean;
  label?: string;
}

/**
 * Shared Cloudflare Turnstile verification card used by both Customer Simulator and
 * Create Sandbox NDR. Completing once unlocks both flows for 30 turns / 30 minutes.
 */
export function TurnstileGate({
  enabled,
  label = "Verify once to unlock 30 simulated turns:",
}: TurnstileGateProps) {
  const { markSimSessionReady } = useOps();
  const { turnstileRef, status, errorMessage, retry } = useTurnstileGate(
    enabled,
    markSimSessionReady,
  );

  if (!enabled) return null;

  return (
    <div className="space-y-2 rounded-lg border border-[var(--border-hairline)] bg-[#0d0d11] p-2.5">
      <div className="flex items-center justify-between gap-2">
        <p className="inline-flex items-center gap-1.5 text-[12px] text-[var(--ink-secondary)]">
          <ShieldCheck className="size-3.5 shrink-0 text-[var(--status-emerald)]" aria-hidden="true" />
          <span>{label}</span>
        </p>
        {(status === "loading" || status === "verifying") && (
          <span className="inline-flex items-center gap-1 text-[11px] text-[var(--ink-muted)]">
            <Loader2 className="size-3 animate-spin" aria-hidden="true" />
            <span>{status === "verifying" ? "Verifying…" : "Loading check…"}</span>
          </span>
        )}
      </div>

      <div ref={turnstileRef} className="min-h-[65px]" />

      {errorMessage && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-2.5 py-1.5">
          <p role="alert" className="text-[12px] text-[var(--status-red)]">
            {errorMessage}
          </p>
          <button
            type="button"
            onClick={retry}
            className="inline-flex h-7 shrink-0 cursor-pointer items-center gap-1 rounded-md border border-white/15 bg-black/40 px-2.5 text-[11.5px] font-medium text-[var(--ink-primary)] hover:bg-black/65"
          >
            <RefreshCw className="size-3" aria-hidden="true" />
            <span>Retry verification</span>
          </button>
        </div>
      )}
    </div>
  );
}
