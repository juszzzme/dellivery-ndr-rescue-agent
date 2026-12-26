import { useState } from "react";
import { AlertCircle, Check, ChevronDown, ChevronRight } from "lucide-react";
import { formatIstTime } from "@/api/client";
import type { ShipmentEventOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";

interface EventTimelineProps {
  events: ShipmentEventOut[];
}

interface HumanEventCopy {
  title: string;
  subtitle?: string;
  state: "completed" | "warning" | "error" | "info";
}

function humanizeEvent(ev: ShipmentEventOut): HumanEventCopy {
  const type = ev.event_type;
  const action = typeof ev.details.action === "string" ? ev.details.action : null;

  if (type.includes("RECONCILED")) {
    return {
      title: "Verified & reconciled with TMS",
      subtitle: action ? `Action: ${action.replace(/_/g, " ")}` : "Recovered after transient timeout",
      state: "completed",
    };
  }
  if (type.includes("COMMITTED")) {
    return {
      title: action ? `TMS updated: ${action.replace(/_/g, " ")}` : "Committed to TMS",
      subtitle: "Idempotent write confirmed",
      state: "completed",
    };
  }
  if (type.includes("FAILED")) {
    return {
      title: "TMS write failed",
      subtitle: "Flagged for operator review",
      state: "error",
    };
  }
  if (type.includes("ABUSE")) {
    return {
      title: "Escalated for abuse policy",
      subtitle: "Zero TMS mutations executed",
      state: "error",
    };
  }
  if (type.includes("OPT_OUT") || type.includes("STOP")) {
    return {
      title: "Buyer opted out (STOP)",
      subtitle: "Permanent silence enforced",
      state: "warning",
    };
  }
  if (type.includes("HUMAN_TAKEOVER") || type.includes("TAKEOVER")) {
    return {
      title: "Human ops claimed thread",
      subtitle: "AI paused until handback",
      state: "warning",
    };
  }
  if (type.includes("HANDBACK")) {
    return {
      title: "Handed back to AI",
      subtitle: "Automated triage resumed",
      state: "completed",
    };
  }
  if (type.includes("ESCALATED")) {
    return {
      title: "Escalated to support desk",
      subtitle: "Requires manual follow-up",
      state: "warning",
    };
  }
  if (type.includes("INGEST") || type.includes("OPENED") || type.includes("CREATED")) {
    return {
      title: "Failed delivery logged",
      subtitle: "Masked PII & started outreach",
      state: "completed",
    };
  }
  if (type.includes("CONFIRM")) {
    return {
      title: "Confirmation requested",
      subtitle: "Waiting for explicit buyer approval",
      state: "info",
    };
  }
  return {
    title: type.replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase()),
    subtitle: action ? `Action: ${action}` : undefined,
    state: "info",
  };
}

/**
 * Human-readable Order-Status Timeline inspired by @reui/c-timeline-3:
 * Clear milestone titles + completed check nodes + collapsible technical Idempotency-Key.
 */
export function EventTimeline({ events }: EventTimelineProps) {
  const [expandedIds, setExpandedIds] = useState<Record<number, boolean>>({});

  if (events.length === 0) {
    return (
      <p className="text-[13px] text-[var(--ink-muted)]">No shipment milestones recorded yet.</p>
    );
  }

  const toggleTech = (id: number) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <ol className="relative space-y-4 pl-6">
      {events.map((ev, index) => {
        const copy = humanizeEvent(ev);
        const idemKey =
          typeof ev.details.idempotency_key === "string" ? ev.details.idempotency_key : null;
        const isLast = index === events.length - 1;
        const techOpen = Boolean(expandedIds[ev.id]);

        return (
          <li key={ev.id} className="relative">
            {!isLast && (
              <span
                aria-hidden="true"
                className="absolute top-5 -left-[15px] bottom-[-18px] w-px bg-[var(--border-hairline)]"
              />
            )}

            {/* ReUI c-timeline-3 status indicator node */}
            <span
              aria-hidden="true"
              className={`absolute top-0.5 -left-6 grid size-5 place-items-center rounded-full border ${
                copy.state === "completed"
                  ? "border-[var(--status-emerald)] bg-[var(--status-emerald)] text-white"
                  : copy.state === "error"
                    ? "border-[var(--status-red)] bg-[var(--status-red-bg)] text-[var(--status-red)]"
                    : copy.state === "warning"
                      ? "border-[var(--status-amber)] bg-[var(--status-amber-bg)] text-[var(--status-amber)]"
                      : "border-[var(--paper-border-strong)] bg-[var(--bg-surface)] text-[var(--ink-low)]"
              }`}
            >
              {copy.state === "completed" ? (
                <Check className="size-3" strokeWidth={2.6} />
              ) : copy.state === "error" ? (
                <AlertCircle className="size-3" />
              ) : (
                <span className="size-1.5 rounded-full bg-current" />
              )}
            </span>

            <div className="min-w-0">
              <div className="flex items-baseline justify-between gap-2">
                <p className="text-[13px] font-medium leading-snug text-[var(--ink-primary)]">
                  {copy.title}
                </p>
                <span className="font-tech shrink-0 text-[12px] text-[var(--ink-low)]">
                  {formatIstTime(ev.created_at)}
                </span>
              </div>

              {copy.subtitle && (
                <p className="mt-0.5 text-[12px] text-[var(--ink-muted)]">{copy.subtitle}</p>
              )}

              <button
                type="button"
                onClick={() => toggleTech(ev.id)}
                className="mt-1 inline-flex cursor-pointer items-center gap-1 text-[12px] text-[var(--ink-low)] hover:text-[var(--ink-primary)]"
              >
                {techOpen ? (
                  <ChevronDown className="size-3" aria-hidden="true" />
                ) : (
                  <ChevronRight className="size-3" aria-hidden="true" />
                )}
                <span>Technical details</span>
              </button>

              {techOpen && (
                <div className="mt-1.5 space-y-1 rounded-lg border border-[var(--border-hairline)] bg-[var(--paper-wash)] p-2 text-[12px]">
                  <div className="flex items-center justify-between gap-2">
                    <span translate="no" className="font-tech truncate text-[var(--ink-secondary)]">
                      {ev.event_type}
                    </span>
                    <span className="font-tech shrink-0 text-[var(--ink-low)]">{ev.actor}</span>
                  </div>
                  {idemKey && (
                    <div className="flex items-center gap-1 rounded border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2 py-1">
                      <span
                        translate="no"
                        className="font-tech min-w-0 flex-1 truncate text-[12px] text-[var(--ink-secondary)]"
                        title={idemKey}
                      >
                        {idemKey}
                      </span>
                      <CopyButton
                        text={idemKey}
                        label="Copy Idempotency-Key"
                        variant="ghost"
                        size="xs"
                      />
                    </div>
                  )}
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
