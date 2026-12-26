import { AlertTriangle } from "lucide-react";
import type { ConversationSummaryOut, OverrideAction } from "@/api/types";
import type { IstDateOption } from "@/lib/istDates";

export interface OverrideFormValues {
  selectedDate: string;
  slot: "morning" | "afternoon" | "evening";
  note: string;
  line1: string;
  landmark: string;
  pincode: string;
  city: string;
  rtoReason: string;
}

interface ManualOverrideFieldsProps {
  action: OverrideAction;
  conversation: ConversationSummaryOut;
  validDates: IstDateOption[];
  values: OverrideFormValues;
  onChange: <K extends keyof OverrideFormValues>(key: K, val: OverrideFormValues[K]) => void;
}

const SLOTS = ["morning", "afternoon", "evening"] as const;

export function ManualOverrideFields({
  action,
  conversation,
  validDates,
  values,
  onChange,
}: ManualOverrideFieldsProps) {
  if (action === "reattempt") {
    return (
      <>
        <div className="space-y-1.5">
          <span className="text-xs font-medium text-[var(--ink-secondary)]">
            Valid IST Date (Sundays excluded)
          </span>
          <div className="grid grid-cols-3 gap-2">
            {validDates.map((d) => (
              <button
                key={d.iso}
                type="button"
                onClick={() => onChange("selectedDate", d.iso)}
                className={`font-tech cursor-pointer rounded-md border px-2 py-2 text-xs transition-colors ${
                  values.selectedDate === d.iso
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
                }`}
              >
                {d.label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-1.5">
          <span className="text-xs font-medium text-[var(--ink-secondary)]">Time Slot</span>
          <div className="grid grid-cols-3 gap-2">
            {SLOTS.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => onChange("slot", s)}
                className={`cursor-pointer rounded-md border px-2 py-1.5 text-xs capitalize transition-colors ${
                  values.slot === s
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-[var(--border-hairline)] bg-[var(--bg-surface)] text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
                }`}
              >
                {s}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-1">
          <label htmlFor="ov-note" className="text-xs font-medium text-[var(--ink-secondary)]">
            Courier Note (optional, PII scrubbed)
          </label>
          <input
            id="ov-note"
            type="text"
            maxLength={200}
            autoComplete="off"
            value={values.note}
            onChange={(e) => onChange("note", e.target.value)}
            placeholder="e.g. Gate 2 security desk…"
            className="h-8 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs"
          />
        </div>
      </>
    );
  }

  if (action === "address") {
    return (
      <>
        <div className="space-y-1">
          <label htmlFor="ov-line1" className="text-xs font-medium text-[var(--ink-secondary)]">
            Address Line 1
          </label>
          <input
            id="ov-line1"
            type="text"
            required
            value={values.line1}
            onChange={(e) => onChange("line1", e.target.value)}
            placeholder="e.g. Flat 402, Lotus Tower, Sector 45…"
            className="h-8 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs"
          />
        </div>
        <div className="grid grid-cols-2 gap-2.5">
          <div className="space-y-1">
            <label htmlFor="ov-landmark" className="text-xs font-medium text-[var(--ink-secondary)]">
              Landmark
            </label>
            <input
              id="ov-landmark"
              type="text"
              value={values.landmark}
              onChange={(e) => onChange("landmark", e.target.value)}
              placeholder="e.g. Near HDFC ATM…"
              className="h-8 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs"
            />
          </div>
          <div className="space-y-1">
            <label htmlFor="ov-pin" className="text-xs font-medium text-[var(--ink-secondary)]">
              6-Digit Pincode
            </label>
            <input
              id="ov-pin"
              type="text"
              required
              spellCheck={false}
              inputMode="numeric"
              maxLength={6}
              value={values.pincode}
              onChange={(e) => onChange("pincode", e.target.value)}
              placeholder="122003"
              className="font-tech h-8 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs"
            />
          </div>
        </div>
        <div className="space-y-1">
          <label htmlFor="ov-city" className="text-xs font-medium text-[var(--ink-secondary)]">
            City (optional)
          </label>
          <input
            id="ov-city"
            type="text"
            value={values.city}
            onChange={(e) => onChange("city", e.target.value)}
            placeholder="e.g. Gurugram…"
            className="h-8 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs"
          />
        </div>
      </>
    );
  }

  if (action === "payment-mode") {
    return (
      <p className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-sidebar)] p-3 text-xs text-[var(--ink-secondary)]">
        Confirm switching{" "}
        <span translate="no" className="font-tech font-semibold">
          {conversation.awb}
        </span>{" "}
        from <strong>{conversation.payment_mode}</strong> to online <strong>Prepaid</strong>.
      </p>
    );
  }

  return (
    <div className="space-y-2.5">
      <div className="flex items-start gap-2 rounded-md border border-[var(--status-red)]/30 bg-[var(--status-red-bg)] p-2.5 text-xs text-[var(--status-red)]">
        <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        <span>Marking RTO returns the parcel to origin and stops future delivery attempts.</span>
      </div>
      <div className="space-y-1">
        <label htmlFor="ov-rto" className="text-xs font-medium text-[var(--ink-secondary)]">
          RTO Reason
        </label>
        <input
          id="ov-rto"
          type="text"
          maxLength={120}
          value={values.rtoReason}
          onChange={(e) => onChange("rtoReason", e.target.value)}
          className="h-8 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs"
        />
      </div>
    </div>
  );
}
