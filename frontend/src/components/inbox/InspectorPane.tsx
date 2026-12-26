import { useState } from "react";
import {
  CalendarClock,
  ChevronDown,
  ChevronRight,
  Code2,
  CreditCard,
  MapPin,
  RotateCcw,
  X,
} from "lucide-react";
import type { ConversationSummaryOut, OverrideAction, ShipmentEventOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { EventTimeline } from "@/components/inbox/EventTimeline";
import { ManualOverrideDialog } from "@/components/inbox/ManualOverrideDialog";
import { Steps } from "@/components/steps";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

interface InspectorPaneProps {
  conversation: ConversationSummaryOut | null;
  pendingAction: Record<string, unknown>;
  events: ShipmentEventOut[];
  onClose?: () => void;
  onOverrideCommitted: (updated: ConversationSummaryOut) => void;
  className?: string;
}

type InspectorTab = "overview" | "timeline";

const FSM_STEPS = [{ label: "Open" }, { label: "Confirming" }, { label: "Resolved" }];

function stepIndexFor(conv: ConversationSummaryOut): number {
  if (
    conv.status === "resolved" ||
    conv.status === "rto_confirmed" ||
    conv.status === "opted_out" ||
    conv.fsm_state === "RESOLVED" ||
    conv.fsm_state === "RTO_CONFIRMED" ||
    conv.fsm_state === "OPTED_OUT"
  ) {
    return 3;
  }
  if (conv.fsm_state === "AWAITING_CONFIRMATION") return 1;
  return 0;
}

export function InspectorPane({
  conversation,
  pendingAction,
  events,
  onClose,
  onOverrideCommitted,
  className,
}: InspectorPaneProps) {
  const [tab, setTab] = useState<InspectorTab>("overview");
  const [jsonOpen, setJsonOpen] = useState(false);
  const [overrideAction, setOverrideAction] = useState<OverrideAction | null>(null);

  if (!conversation) {
    return (
      <aside
        aria-label="Shipment details"
        className={cn(
          "flex h-full w-[336px] shrink-0 flex-col border-l border-[var(--border-hairline)] bg-[#060608] p-5 text-[13px] text-[var(--ink-muted)]",
          className,
        )}
      >
        <p className="mt-8 text-center">Select a thread to view shipment details.</p>
      </aside>
    );
  }

  const isEval = conversation.is_eval;
  const hasPending = Object.keys(pendingAction).length > 0;
  const pendingJson = JSON.stringify(pendingAction, null, 2);

  return (
    <aside
      aria-label="Shipment details and timeline"
      className={cn(
        "flex h-full w-[336px] shrink-0 flex-col border-l border-[var(--border-hairline)] bg-[#060608]",
        className,
      )}
    >
      {/* Clean 2-Tab Header (Reduces cognitive load — Overview & Actions vs Timeline) */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-3.5">
        <div className="flex items-center gap-1 rounded-lg bg-white/[0.04] p-0.5">
          <button
            type="button"
            onClick={() => setTab("overview")}
            className={cn(
              "cursor-pointer rounded-md px-3 py-1 text-[12px] font-medium transition-colors",
              tab === "overview"
                ? "silver-rim bg-white/[0.1] text-white"
                : "text-[var(--ink-muted)] hover:text-white",
            )}
          >
            Overview
          </button>
          <button
            type="button"
            onClick={() => setTab("timeline")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1 text-[12px] font-medium transition-colors",
              tab === "timeline"
                ? "silver-rim bg-white/[0.1] text-white"
                : "text-[var(--ink-muted)] hover:text-white",
            )}
          >
            <span>Timeline</span>
            <span className="font-tech text-[12px] opacity-75">{events.length}</span>
          </button>
        </div>

        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close details panel"
            className="grid size-8 cursor-pointer place-items-center rounded-lg text-[var(--ink-muted)] hover:bg-white/[0.06] hover:text-white"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Tab Body */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4">
        {tab === "overview" ? (
          <div className="space-y-5">
            {/* Rescue Progress Card */}
            <section className="silver-rim rounded-xl border border-[var(--border-hairline)] bg-[#0d0d10] p-3.5">
              <div className="mb-3 flex items-center justify-between gap-2">
                <span className="text-[12px] font-medium text-[var(--ink-muted)]">
                  Rescue progress
                </span>
                <span className="font-tech rounded-md border border-[var(--border-hairline)] bg-white/[0.04] px-2 py-0.5 text-[12px] text-[var(--ink-secondary)]">
                  {conversation.fsm_state}
                </span>
              </div>
              <Steps steps={FSM_STEPS} current={stepIndexFor(conversation)} />
            </section>

            {/* Clean Masked Shipment Summary */}
            <section className="space-y-2.5 rounded-xl border border-[var(--border-hairline)] bg-[#0d0d10] p-3.5 text-[13px]">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--ink-muted)]">AWB</span>
                <span className="flex items-center gap-1">
                  <span translate="no" className="font-tech font-medium text-[var(--ink-primary)]">
                    {conversation.awb}
                  </span>
                  <CopyButton text={conversation.awb} label="Copy AWB" variant="ghost" size="xs" />
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--ink-muted)]">Phone</span>
                <span translate="no" className="font-tech text-[var(--ink-primary)]">
                  {conversation.phone_masked}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--ink-muted)]">Brand</span>
                <span translate="no" className="font-medium text-[var(--ink-primary)]">
                  {conversation.brand}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--ink-muted)]">Payment</span>
                <span className="font-tech text-[var(--ink-primary)]">
                  {conversation.payment_mode} · Attempt #{conversation.attempt_no}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[var(--ink-muted)]">Reason</span>
                <span className="truncate text-right text-[var(--ink-secondary)]">
                  {conversation.reason_code.replace(/_/g, " ")}
                </span>
              </div>
            </section>

            {/* Manual Overrides */}
            <section
              aria-label="Manual TMS overrides"
              className={`space-y-2.5 ${isEval ? "pointer-events-none opacity-55" : ""}`}
            >
              <div className="flex items-center justify-between">
                <h3 className="text-[13px] font-semibold text-[var(--ink-primary)]">
                  Manual actions
                </h3>
                {isEval && (
                  <span className="font-tech text-[12px] text-[var(--ink-muted)]">Read only</span>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  disabled={isEval}
                  onClick={() => setOverrideAction("reattempt")}
                  className="silver-rim inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[#121216] px-2.5 text-[13px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.08]"
                >
                  <CalendarClock className="size-4 text-[var(--ink-muted)]" aria-hidden="true" />
                  <span>Reattempt</span>
                </button>
                <button
                  type="button"
                  disabled={isEval}
                  onClick={() => setOverrideAction("address")}
                  className="silver-rim inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[#121216] px-2.5 text-[13px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.08]"
                >
                  <MapPin className="size-4 text-[var(--ink-muted)]" aria-hidden="true" />
                  <span>Address</span>
                </button>
                <button
                  type="button"
                  disabled={isEval}
                  onClick={() => setOverrideAction("payment-mode")}
                  className="silver-rim inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[#121216] px-2.5 text-[13px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.08]"
                >
                  <CreditCard className="size-4 text-[var(--ink-muted)]" aria-hidden="true" />
                  <span>Prepaid</span>
                </button>
                <button
                  type="button"
                  disabled={isEval}
                  onClick={() => setOverrideAction("rto")}
                  className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-2.5 text-[13px] font-medium text-[var(--status-red)] hover:opacity-90"
                >
                  <RotateCcw className="size-4" aria-hidden="true" />
                  <span>Mark RTO</span>
                </button>
              </div>
            </section>

            {/* Collapsible Pending Action JSON */}
            <Collapsible
              open={jsonOpen}
              onOpenChange={setJsonOpen}
              className="rounded-xl border border-[var(--border-hairline)] bg-[#0d0d10]"
            >
              <CollapsibleTrigger className="flex w-full cursor-pointer items-center justify-between px-3.5 py-2.5 text-[13px] font-medium text-[var(--ink-secondary)] hover:bg-white/[0.04]">
                <span className="flex items-center gap-2">
                  <Code2 className="size-4 text-[var(--ink-muted)]" aria-hidden="true" />
                  <span>Pending action JSON</span>
                  {hasPending && (
                    <span
                      className="size-1.5 rounded-full bg-[var(--status-amber)]"
                      aria-hidden="true"
                    />
                  )}
                </span>
                {jsonOpen ? (
                  <ChevronDown className="size-4 text-[var(--ink-muted)]" aria-hidden="true" />
                ) : (
                  <ChevronRight className="size-4 text-[var(--ink-muted)]" aria-hidden="true" />
                )}
              </CollapsibleTrigger>
              <CollapsibleContent className="border-t border-[var(--border-hairline)] p-3">
                <div className="mb-1 flex justify-end">
                  <CopyButton text={pendingJson} label="Copy JSON" variant="ghost" size="xs" />
                </div>
                <pre
                  translate="no"
                  className="font-tech max-h-40 overflow-auto text-[12px] leading-relaxed text-[var(--ink-secondary)]"
                >
                  {pendingJson}
                </pre>
              </CollapsibleContent>
            </Collapsible>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-[13px] text-[var(--ink-muted)]">
              Milestones for <span className="font-tech text-[var(--ink-primary)]">{conversation.awb}</span>
            </p>
            <EventTimeline events={events} />
          </div>
        )}
      </div>

      <ManualOverrideDialog
        conversation={conversation}
        action={overrideAction}
        onClose={() => setOverrideAction(null)}
        onCommitted={onOverrideCommitted}
      />
    </aside>
  );
}
