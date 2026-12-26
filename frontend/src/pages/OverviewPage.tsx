import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Clock, Inbox } from "lucide-react";
import { api, formatElapsedSince } from "@/api/client";
import type { ConversationSummaryOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { KpiCards } from "@/components/overview/KpiCards";
import { RescueBreakdown } from "@/components/overview/RescueBreakdown";
import { Skeleton } from "@/components/ui/skeleton";
import { useOps } from "@/context/OpsContext";
import { useSmartPoll } from "@/hooks/useSmartPoll";

function statusDotColor(status: string): string {
  if (status === "resolved") return "bg-[var(--status-emerald)]";
  if (status === "escalated" || status === "rto_confirmed") return "bg-[var(--status-red)]";
  if (status === "opted_out") return "bg-[var(--ink-low)]";
  return "bg-[var(--status-amber)]";
}

export function OverviewPage() {
  const { metrics, metricsLoading, includeEval } = useOps();
  const [recent, setRecent] = useState<ConversationSummaryOut[]>([]);
  const [recentLoading, setRecentLoading] = useState(true);

  const loadRecent = useCallback(
    async (signal: AbortSignal) => {
      try {
        const res = await api.listConversations({ include_eval: includeEval, limit: 8 }, signal);
        setRecent(res.items);
      } finally {
        setRecentLoading(false);
      }
    },
    [includeEval],
  );

  useSmartPoll(loadRecent, [includeEval], { intervalMs: 2500, enabled: true });

  return (
    <div className="h-full overflow-y-auto overscroll-contain p-4 sm:p-6">
      <div className="mx-auto flex max-w-6xl flex-col gap-5">
        {/* Clean Workspace Header CTA */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-[18px] font-semibold tracking-tight text-[var(--ink-primary)]">
              Gurugram NDR Control Tower
            </h2>
            <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
              Updates every 2.5s while visible and pauses automatically when hidden.
            </p>
          </div>
          <Link
            to="/inbox"
            className="btn-silver inline-flex h-9 items-center justify-center gap-1.5 self-start whitespace-nowrap rounded-lg px-4 text-[13px] font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:self-auto"
          >
            <span>Open Inbox</span>
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
        </div>

        <KpiCards metrics={metrics} loading={metricsLoading} />

        <RescueBreakdown metrics={metrics} />

        {/* Recent Shipments Preview List */}
        <section className="rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-elevated)]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-5 py-3.5">
            <div>
              <h3 className="text-[15px] font-semibold text-[var(--ink-primary)]">
                Recent conversations
              </h3>
              <p className="text-[13px] text-[var(--ink-muted)]">
                Select any shipment to inspect its chat thread, simulator, and parcel timeline.
              </p>
            </div>
            <Link
              to="/ndr"
              className="text-[13px] font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
            >
              View all shipments →
            </Link>
          </div>

          {recentLoading && recent.length === 0 ? (
            <div className="space-y-2 p-4">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-12 w-full rounded-lg" />
              ))}
            </div>
          ) : recent.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
              <Inbox className="size-6 text-[var(--ink-muted)]" aria-hidden="true" />
              <p className="text-[14px] font-medium text-[var(--ink-primary)]">
                No conversations yet
              </p>
              <p className="max-w-sm text-[13px] text-[var(--ink-muted)]">
                Click <strong>New NDR</strong> or sync TMS in the top bar to ingest failed
                deliveries.
              </p>
            </div>
          ) : (
            <div className="divide-y divide-[var(--border-hairline)]">
              {recent.map((conv) => (
                <div
                  key={conv.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 transition-colors hover:bg-[var(--bg-hover)]"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="grid size-9 shrink-0 place-items-center rounded-full border border-[var(--border-hairline)] bg-[var(--paper-wash)] text-[13px] font-semibold text-[var(--ink-primary)]">
                      {conv.customer_first_name.slice(0, 1).toUpperCase()}
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <Link
                          to={`/inbox?awb=${encodeURIComponent(conv.awb)}`}
                          className="truncate text-[14px] font-medium text-[var(--ink-primary)] hover:underline"
                        >
                          {conv.customer_first_name}
                        </Link>
                        <span
                          translate="no"
                          className="font-tech text-[13px] text-[var(--ink-muted)]"
                        >
                          {conv.awb}
                        </span>
                        <CopyButton
                          text={conv.awb}
                          label={`Copy AWB ${conv.awb}`}
                          variant="ghost"
                          size="xs"
                        />
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[13px] text-[var(--ink-muted)]">
                        <span translate="no">{conv.brand}</span>
                        <span>·</span>
                        <span>{conv.reason_code.replace(/_/g, " ")}</span>
                        <span>·</span>
                        <span className="font-tech uppercase">{conv.active_language}</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2.5">
                    <span className="font-tech inline-flex items-center gap-1 text-[12px] text-[var(--ink-muted)]">
                      <Clock className="size-3.5" aria-hidden="true" />
                      {formatElapsedSince(conv.ndr_attempted_at ?? conv.created_at)}
                    </span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-0.5 text-[12px] font-medium capitalize text-[var(--ink-secondary)]">
                      <span
                        aria-hidden="true"
                        className={`size-1.5 rounded-full ${statusDotColor(conv.status)}`}
                      />
                      {conv.status.replace(/_/g, " ")}
                    </span>
                    <Link
                      to={`/inbox?awb=${encodeURIComponent(conv.awb)}`}
                      className="inline-flex h-8 items-center rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[13px] font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
                    >
                      Open
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
