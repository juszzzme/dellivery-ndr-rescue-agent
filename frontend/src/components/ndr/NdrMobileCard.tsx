import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronDown, ChevronUp, Loader2 } from "lucide-react";
import { api, formatElapsedSince, formatIstTime } from "@/api/client";
import type { ConversationSummaryOut, ShipmentEventOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { EventTimeline } from "@/components/inbox/EventTimeline";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";

interface NdrMobileCardProps {
  conv: ConversationSummaryOut;
}

function statusDotClass(status: string): string {
  if (status === "resolved") return "bg-[var(--status-emerald)]";
  if (status === "escalated" || status === "rto_confirmed") return "bg-[var(--status-red)]";
  if (status === "opted_out") return "bg-[var(--ink-low)]";
  return "bg-[var(--status-amber)]";
}

function humanReason(code: string): string {
  const s = code.replace(/_/g, " ").toLowerCase();
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

export function NdrMobileCard({ conv }: NdrMobileCardProps) {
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
        setError(err instanceof Error ? err.message : "Failed to load parcel history.");
      } finally {
        setLoadingEvents(false);
      }
    }
  };

  return (
    <article className="silver-rim rounded-xl border border-[var(--border-hairline)] bg-[#0b0b0f] p-3.5">
      <div className="flex items-start justify-between gap-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          <OpsAvatar
            role="customer"
            seed={`${conv.awb}-${conv.id}`}
            alt={conv.customer_first_name}
            size="md"
          />
          <div className="min-w-0">
            <p className="truncate text-[14px] font-semibold text-[var(--ink-primary)]">
              {conv.customer_first_name}
            </p>
            <div className="flex items-center gap-1 text-[12px] text-[var(--ink-muted)]">
              <span translate="no" className="font-tech truncate">
                {conv.awb}
              </span>
              <CopyButton text={conv.awb} label={`Copy AWB ${conv.awb}`} variant="ghost" size="xs" />
            </div>
          </div>
        </div>

        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[#111116] px-2.5 py-0.5 text-[11.5px] font-medium capitalize text-[var(--ink-secondary)]">
          <span aria-hidden="true" className={`size-1.5 rounded-full ${statusDotClass(conv.status)}`} />
          {conv.status.replace(/_/g, " ")}
        </span>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 rounded-lg border border-white/[0.06] bg-[#08080b] px-3 py-2 text-[12px]">
        <div className="min-w-0">
          <p className="text-[11px] text-[var(--ink-low)]">Failure reason</p>
          <p className="truncate font-medium text-[var(--ink-secondary)]">
            {humanReason(conv.reason_code)}
          </p>
        </div>
        <div className="min-w-0 text-right">
          <p className="text-[11px] text-[var(--ink-low)]">Brand · Payment</p>
          <p translate="no" className="font-tech truncate text-[var(--ink-secondary)]">
            {conv.brand} · {conv.payment_mode}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-[var(--ink-low)]">Raised (IST)</p>
          <p className="font-tech text-[var(--ink-muted)]">
            {formatIstTime(conv.ndr_attempted_at ?? conv.created_at)} ({formatElapsedSince(conv.ndr_attempted_at ?? conv.created_at)})
          </p>
        </div>
        <div className="text-right">
          <p className="text-[11px] text-[var(--ink-low)]">Attempts</p>
          <p className="font-tech text-[var(--ink-muted)]">
            #{conv.attempt_no} · {conv.owner === "human" ? "Human Ops" : "AI Bot"}
          </p>
        </div>
      </div>

      <div className="mt-3 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => void handleToggle()}
          aria-expanded={expanded}
          className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-lg border border-[var(--border-hairline)] bg-[#101015] px-2.5 text-[12px] font-medium text-[var(--ink-secondary)] hover:text-white"
        >
          <span>{expanded ? "Hide history" : "Parcel history"}</span>
          {expanded ? (
            <ChevronUp className="size-3.5" aria-hidden="true" />
          ) : (
            <ChevronDown className="size-3.5" aria-hidden="true" />
          )}
        </button>

        <Link
          to={`/inbox?select=${encodeURIComponent(conv.awb)}`}
          className="btn-silver inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-[12px] font-medium"
        >
          <span>Open in Inbox</span>
          <ArrowRight className="size-3.5" aria-hidden="true" />
        </Link>
      </div>

      {expanded && (
        <div className="mt-3 border-t border-[var(--border-hairline)] pt-3">
          {loadingEvents ? (
            <div className="flex items-center gap-2 py-2 text-[12.5px] text-[var(--ink-muted)]">
              <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
              <span>Loading parcel timeline…</span>
            </div>
          ) : error ? (
            <p role="alert" className="text-[12.5px] text-[var(--status-red)]">
              {error}
            </p>
          ) : (
            <EventTimeline events={events ?? []} />
          )}
        </div>
      )}
    </article>
  );
}
