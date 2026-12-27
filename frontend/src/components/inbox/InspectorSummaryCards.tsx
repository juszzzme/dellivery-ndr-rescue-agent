import { CalendarClock, CreditCard, MapPin, RotateCcw } from "lucide-react";
import type { ConversationSummaryOut, OverrideAction } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { Steps } from "@/components/steps";

interface InspectorSummaryCardsProps {
  conversation: ConversationSummaryOut;
  onSelectOverride: (action: OverrideAction) => void;
}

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

export function InspectorSummaryCards({
  conversation,
  onSelectOverride,
}: InspectorSummaryCardsProps) {
  const isEval = conversation.is_eval;

  return (
    <>
      <section className="silver-rim rounded-xl border border-[var(--border-hairline)] bg-[#0c0c10] p-3">
        <div className="mb-2.5 flex items-center justify-between gap-2">
          <span className="text-[12px] font-medium text-[var(--ink-muted)]">Rescue progress</span>
          <span className="font-tech rounded-md border border-[var(--border-hairline)] bg-white/[0.04] px-2 py-0.5 text-[11px] text-[var(--ink-secondary)]">
            {conversation.fsm_state}
          </span>
        </div>
        <Steps steps={FSM_STEPS} current={stepIndexFor(conversation)} />
      </section>

      <section className="space-y-2 rounded-xl border border-[var(--border-hairline)] bg-[#0c0c10] p-3 text-[12.5px]">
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

      <section
        aria-label="Manual TMS overrides"
        className={`space-y-2 ${isEval ? "pointer-events-none opacity-55" : ""}`}
      >
        <div className="flex items-center justify-between">
          <h3 className="text-[12.5px] font-semibold text-[var(--ink-primary)]">Manual actions</h3>
          {isEval && <span className="font-tech text-[11px] text-[var(--ink-muted)]">Read only</span>}
        </div>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            type="button"
            disabled={isEval}
            onClick={() => onSelectOverride("reattempt")}
            className="silver-rim inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[#121216] px-2 text-[12.5px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.08]"
          >
            <CalendarClock className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>Reattempt</span>
          </button>
          <button
            type="button"
            disabled={isEval}
            onClick={() => onSelectOverride("address")}
            className="silver-rim inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[#121216] px-2 text-[12.5px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.08]"
          >
            <MapPin className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>Address</span>
          </button>
          <button
            type="button"
            disabled={isEval}
            onClick={() => onSelectOverride("payment-mode")}
            className="silver-rim inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--border-hairline)] bg-[#121216] px-2 text-[12.5px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.08]"
          >
            <CreditCard className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>Prepaid</span>
          </button>
          <button
            type="button"
            disabled={isEval}
            onClick={() => onSelectOverride("rto")}
            className="inline-flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-lg border border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-2 text-[12.5px] font-medium text-[var(--status-red)] hover:opacity-90"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            <span>Mark RTO</span>
          </button>
        </div>
      </section>
    </>
  );
}
