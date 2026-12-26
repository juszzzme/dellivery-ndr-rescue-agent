import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Info, Loader2 } from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { ConversationSummaryOut, OverrideAction } from "@/api/types";
import {
  ManualOverrideFields,
  type OverrideFormValues,
} from "@/components/inbox/ManualOverrideFields";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { getValidIstReattemptDates } from "@/lib/istDates";

interface ManualOverrideDialogProps {
  conversation: ConversationSummaryOut;
  action: OverrideAction | null;
  onClose: () => void;
  onCommitted: (updated: ConversationSummaryOut) => void;
}

const TITLES: Record<OverrideAction, { title: string; desc: string; cta: string }> = {
  reattempt: {
    title: "Manual Override: Schedule Reattempt",
    desc: "Commits a valid IST non-Sunday delivery slot through the crash-safe TMS outbox.",
    cta: "Commit Reattempt",
  },
  address: {
    title: "Manual Override: Update Delivery Address",
    desc: "Commits a corrected address and 6-digit pincode directly to TMS.",
    cta: "Commit Address Update",
  },
  "payment-mode": {
    title: "Manual Override: Switch COD to Prepaid",
    desc: "Switches shipment payment mode to online Prepaid in TMS.",
    cta: "Switch to Prepaid",
  },
  rto: {
    title: "Manual Override: Confirm RTO",
    desc: "Marks this shipment for Return to Origin (RTO) in TMS. This action is irreversible.",
    cta: "Confirm RTO in TMS",
  },
};

export function ManualOverrideDialog({
  conversation,
  action,
  onClose,
  onCommitted,
}: ManualOverrideDialogProps) {
  const validDates = useMemo(() => getValidIstReattemptDates(), []);
  const [values, setValues] = useState<OverrideFormValues>(() => ({
    selectedDate: validDates[0]?.iso ?? "",
    slot: "evening",
    note: "",
    line1: "",
    landmark: "",
    pincode: "",
    city: "",
    rtoReason: "ops_manual_rto",
  }));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    if (validDates[0]) {
      setValues((prev) => ({ ...prev, selectedDate: validDates[0].iso }));
    }
  }, [action, validDates]);

  if (!action) return null;
  const meta = TITLES[action];

  const handleField = <K extends keyof OverrideFormValues>(
    key: K,
    val: OverrideFormValues[K],
  ) => {
    setValues((prev) => ({ ...prev, [key]: val }));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    let payload: Record<string, unknown> = {};
    if (action === "reattempt") {
      if (!values.selectedDate) {
        setError("Select a valid IST delivery date.");
        setSubmitting(false);
        return;
      }
      payload = {
        date: values.selectedDate,
        slot: values.slot,
        ...(values.note.trim() ? { note: values.note.trim() } : {}),
      };
    } else if (action === "address") {
      if (!values.line1.trim() || !/^[1-9]\d{5}$/.test(values.pincode.trim())) {
        setError("Enter an address line and valid 6-digit Indian pincode.");
        setSubmitting(false);
        return;
      }
      payload = {
        line1: values.line1.trim(),
        landmark: values.landmark.trim() || "Near main road",
        pincode: values.pincode.trim(),
        ...(values.city.trim() ? { city: values.city.trim() } : {}),
      };
    } else if (action === "payment-mode") {
      payload = { mode: "prepaid" };
    } else {
      payload = { reason: values.rtoReason.trim() || "ops_manual_rto" };
    }

    try {
      const res = await api.override(conversation.id, action, payload);
      onCommitted(res.conversation);
      onClose();
    } catch (err: unknown) {
      setError(err instanceof ApiError ? err.detail : "Manual override failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={Boolean(action)} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="overscroll-contain sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{meta.title}</DialogTitle>
          <DialogDescription>
            {meta.desc} (
            <span translate="no" className="font-tech">
              {conversation.awb}
            </span>
            )
          </DialogDescription>
        </DialogHeader>

        {conversation.status === "opted_out" && (
          <div className="flex items-start gap-2 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-sidebar)] p-2.5 text-xs text-[var(--ink-secondary)]">
            <Info className="mt-0.5 size-3.5 shrink-0 text-[var(--ink-muted)]" aria-hidden="true" />
            <span>
              Customer opted out of messaging. This override commits directly to TMS with{" "}
              <strong>0 outbound customer messages</strong>.
            </span>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-3.5">
          <ManualOverrideFields
            action={action}
            conversation={conversation}
            validDates={validDates}
            values={values}
            onChange={handleField}
          />

          {error && (
            <p
              role="alert"
              className="rounded-md bg-[var(--status-red-bg)] px-2.5 py-2 text-xs text-[var(--status-red)]"
            >
              {error}
            </p>
          )}

          <DialogFooter>
            <button
              type="button"
              onClick={onClose}
              className="inline-flex h-8 cursor-pointer items-center rounded-md border border-[var(--border-hairline)] px-3 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className={`inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md px-3.5 text-xs font-medium hover:opacity-90 disabled:opacity-50 ${
                action === "rto"
                  ? "bg-[var(--status-red)] text-white"
                  : "bg-primary text-primary-foreground"
              }`}
            >
              {submitting && <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />}
              <span>{submitting ? "Committing…" : meta.cta}</span>
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
