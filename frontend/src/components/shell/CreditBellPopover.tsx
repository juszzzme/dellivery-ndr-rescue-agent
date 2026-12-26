import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Cpu } from "lucide-react";
import { NotificationBell } from "@/components/notification-bell";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useOps } from "@/context/OpsContext";
import { formatInr } from "@/api/client";

export function CreditBellPopover() {
  const { metrics, alertCount } = useOps();
  const credit = metrics?.llm_credit_status;
  const hasCreditAlert = Boolean(
    credit && (credit.primary_credit_exhausted || credit.sim_budget_tripped || credit.eval_budget_tripped),
  );

  return (
    <Popover>
      <PopoverTrigger asChild>
        <div className="inline-flex">
          <NotificationBell
            count={alertCount}
            size={34}
            label="System alerts & LLM credit shield"
            ringKey={credit?.last_alert_at_ist ?? undefined}
          />
        </div>
      </PopoverTrigger>

      <PopoverContent align="end" className="w-80 p-3">
        <div className="flex items-center justify-between border-b border-[var(--border-hairline)] pb-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--ink-primary)]">
            <Cpu className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>LLM Credit Shield &amp; Alerts</span>
          </div>
          <span
            className={`font-tech inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[12px] font-medium ${
              hasCreditAlert
                ? "bg-[var(--status-amber-bg)] text-[var(--status-amber)]"
                : "bg-[var(--status-emerald-bg)] text-[var(--status-emerald)]"
            }`}
          >
            {hasCreditAlert ? "Failover / Cap" : "Healthy"}
          </span>
        </div>

        <div className="mt-2.5 space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-muted)]">Active Provider</span>
            <span translate="no" className="font-tech font-medium text-[var(--ink-primary)]">
              {credit?.active_provider ?? "—"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-muted)]">Primary / Fallback</span>
            <span translate="no" className="font-tech text-[var(--ink-secondary)]">
              {credit ? `${credit.primary_provider} → ${credit.fallback_provider ?? "none"}` : "—"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-muted)]">Est. LLM Spend</span>
            <span className="font-tech text-[var(--ink-primary)]">
              {metrics ? formatInr(metrics.est_llm_cost_inr) : "—"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-muted)]">Escalated Threads</span>
            <Link
              to="/inbox?status=escalated"
              className="font-tech font-medium text-[var(--ink-primary)] underline-offset-2 hover:underline"
            >
              {metrics?.escalated_count ?? 0}
            </Link>
          </div>
        </div>

        {credit?.last_alert_reason ? (
          <div className="mt-3 flex items-start gap-2 rounded-md border border-[var(--status-amber)]/30 bg-[var(--status-amber-bg)] p-2 text-xs text-[var(--status-amber)]">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
            <div className="min-w-0">
              <p className="font-medium break-words">{credit.last_alert_reason}</p>
              {credit.last_alert_at_ist && (
                <p className="font-tech mt-0.5 text-[12px] opacity-80">{credit.last_alert_at_ist}</p>
              )}
            </div>
          </div>
        ) : (
          <div className="mt-3 flex items-center gap-1.5 rounded-md bg-[var(--status-emerald-bg)] px-2.5 py-2 text-xs text-[var(--status-emerald)]">
            <CheckCircle2 className="size-3.5 shrink-0" aria-hidden="true" />
            <span>Primary provider healthy. Sim &amp; Eval caps nominal.</span>
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}
