import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronDown, ChevronUp, Loader2 } from "lucide-react";
import { api, formatElapsedSince, formatIstTime } from "@/api/client";
import type { ConversationSummaryOut, ShipmentEventOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { EventTimeline } from "@/components/inbox/EventTimeline";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import { TableCell, TableRow } from "@/components/ui/table";

interface NdrExpandableRowProps {
  conv: ConversationSummaryOut;
}

function statusDotClass(status: string): string {
  if (status === "resolved") return "bg-[var(--status-emerald)]";
  if (status === "escalated" || status === "rto_confirmed") return "bg-[var(--status-red)]";
  if (status === "opted_out") return "bg-[var(--ink-low)]";
  return "bg-[var(--status-amber)]";
}

export function NdrExpandableRow({ conv }: NdrExpandableRowProps) {
  const [expanded, setExpanded] = useState(false);
  const [loadingEvents, setLoadingEvents] = useState(false);
  const [events, setEvents] = useState<ShipmentEventOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleToggle = async () => {
    const nextOpen = !expanded;
    setExpanded(nextOpen);
    if (nextOpen && events === null) {
      setLoadingEvents(true);
      setError(null);
      try {
        const detail = await api.getConversation(conv.id, 0);
        setEvents(detail.events);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Failed to load shipment history.");
      } finally {
        setLoadingEvents(false);
      }
    }
  };

  return (
    <>
      <TableRow className="text-[13px] hover:bg-[var(--bg-hover)]/60">
        {/* Raised */}
        <TableCell className="whitespace-nowrap">
          <div className="font-tech text-[13px] font-medium text-[var(--ink-primary)]">
            {formatIstTime(conv.ndr_attempted_at ?? conv.created_at)}
          </div>
          <div className="font-tech text-[12px] text-[var(--ink-low)]">
            {formatElapsedSince(conv.ndr_attempted_at ?? conv.created_at)}
          </div>
        </TableCell>

        {/* Brand */}
        <TableCell>
          <span translate="no" className="font-medium text-[var(--ink-primary)]">
            {conv.brand}
          </span>
          <div className="font-tech text-[12px] uppercase text-[var(--ink-low)]">
            {conv.active_language}
          </div>
        </TableCell>

        {/* AWB & Reason */}
        <TableCell className="whitespace-nowrap">
          <div className="flex items-center gap-1">
            <span translate="no" className="font-tech font-medium text-[var(--ink-primary)]">
              {conv.awb}
            </span>
            <CopyButton text={conv.awb} label={`Copy AWB ${conv.awb}`} variant="ghost" size="xs" />
          </div>
          <div className="truncate text-[12px] text-[var(--ink-muted)]">
            {conv.reason_code.replace(/_/g, " ")}
          </div>
        </TableCell>

        {/* Masked Customer */}
        <TableCell>
          <div className="flex items-center gap-2.5">
            <OpsAvatar
              role="customer"
              seed={`${conv.awb}-${conv.id}`}
              alt={conv.customer_first_name}
              size="sm"
            />
            <div className="min-w-0">
              <div className="font-medium text-[var(--ink-primary)]">{conv.customer_first_name}</div>
              <div translate="no" className="font-tech text-[12px] text-[var(--ink-muted)]">
                {conv.phone_masked}
              </div>
            </div>
          </div>
        </TableCell>

        {/* Payment */}
        <TableCell>
          <span className="font-tech inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--paper-wash)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--ink-secondary)]">
            <span
              aria-hidden="true"
              className={`size-1.5 rounded-full ${
                conv.payment_mode.toUpperCase() === "COD"
                  ? "bg-[var(--status-amber)]"
                  : "bg-[var(--status-emerald)]"
              }`}
            />
            {conv.payment_mode}
          </span>
        </TableCell>

        {/* Status & Owner */}
        <TableCell>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-0.5 text-[12px] font-medium capitalize text-[var(--ink-secondary)]">
              <span
                aria-hidden="true"
                className={`size-1.5 rounded-full ${statusDotClass(conv.status)}`}
              />
              {conv.status.replace(/_/g, " ")}
            </span>
            {conv.owner === "human" && (
              <span className="rounded-full border border-[var(--status-amber)]/40 bg-[var(--status-amber-bg)] px-2 py-0.5 text-[12px] font-medium text-[var(--status-amber)]">
                Human
              </span>
            )}
            {conv.is_eval && (
              <span className="font-tech rounded-full border border-[var(--border-hairline)] px-2 py-0.5 text-[12px] text-[var(--ink-low)]">
                Eval
              </span>
            )}
          </div>
        </TableCell>

        {/* Delivery Info + Expand */}
        <TableCell className="whitespace-nowrap">
          <div className="font-tech text-[13px] font-medium text-[var(--ink-primary)]">
            {conv.attempt_no} attempt{conv.attempt_no === 1 ? "" : "s"}
          </div>
          <button
            type="button"
            onClick={() => void handleToggle()}
            aria-expanded={expanded}
            className="mt-0.5 inline-flex cursor-pointer items-center gap-1 rounded text-[12px] font-medium text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span>{expanded ? "Hide history" : "View history"}</span>
            {expanded ? (
              <ChevronUp className="size-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="size-3.5" aria-hidden="true" />
            )}
          </button>
        </TableCell>

        {/* Action */}
        <TableCell className="text-right whitespace-nowrap">
          <div className="flex items-center justify-end gap-2">
            {conv.outcome_action && (
              <span className="font-tech hidden text-[12px] text-[var(--status-emerald)] xl:inline">
                {conv.outcome_action}
              </span>
            )}
            <Link
              to={`/inbox?select=${encodeURIComponent(conv.awb)}`}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[12px] font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span>Inbox</span>
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          </div>
        </TableCell>
      </TableRow>

      {expanded && (
        <TableRow className="bg-[var(--bg-sidebar)]/80 hover:bg-[var(--bg-sidebar)]/80">
          <TableCell colSpan={8} className="p-4">
            <div className="grid gap-4 md:grid-cols-[260px_minmax(0,1fr)]">
              <div className="space-y-2.5 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4 text-[13px]">
                <p className="text-[12px] font-semibold text-[var(--ink-muted)]">
                  Shipment snapshot
                </p>
                <div className="flex justify-between gap-2">
                  <span className="text-[var(--ink-muted)]">FSM state</span>
                  <span className="font-tech font-medium text-[var(--ink-primary)]">
                    {conv.fsm_state}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-[var(--ink-muted)]">Owner</span>
                  <span className="font-tech capitalize text-[var(--ink-primary)]">
                    {conv.owner}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-[var(--ink-muted)]">Reminders</span>
                  <span className="font-tech text-[var(--ink-primary)]">
                    {conv.reminder_sent_count}
                  </span>
                </div>
                <Link
                  to={`/inbox?select=${encodeURIComponent(conv.awb)}`}
                  className="btn-silver mt-2 inline-flex h-8 w-full items-center justify-center gap-1.5 rounded-lg text-[13px] font-medium"
                >
                  <span>Open in Inbox</span>
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                </Link>
              </div>

              <div className="min-w-0 rounded-xl border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-4">
                <div className="mb-3 flex items-center justify-between">
                  <span className="text-[13px] font-semibold text-[var(--ink-primary)]">
                    Parcel timeline
                  </span>
                  {events && (
                    <span className="font-tech text-[12px] text-[var(--ink-muted)]">
                      {events.length} events
                    </span>
                  )}
                </div>
                {loadingEvents ? (
                  <div className="flex items-center gap-2 py-4 text-[13px] text-[var(--ink-muted)]">
                    <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                    <span>Loading parcel timeline…</span>
                  </div>
                ) : error ? (
                  <p role="alert" className="text-[13px] text-[var(--status-red)]">
                    {error}
                  </p>
                ) : (
                  <EventTimeline events={events ?? []} />
                )}
              </div>
            </div>
          </TableCell>
        </TableRow>
      )}
    </>
  );
}
