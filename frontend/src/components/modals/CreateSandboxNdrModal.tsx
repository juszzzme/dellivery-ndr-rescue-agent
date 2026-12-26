import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { BrandConfigOut, SupportedLanguage } from "@/api/types";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useOps } from "@/context/OpsContext";

interface CreateSandboxNdrModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const REASON_OPTIONS = [
  { value: "COD_NOT_READY", label: "COD Not Ready" },
  { value: "ADDRESS_ISSUE", label: "Address Issue" },
  { value: "CUSTOMER_UNAVAILABLE", label: "Customer Unavailable" },
  { value: "CUSTOMER_NOT_REACHABLE", label: "Customer Not Reachable" },
  { value: "CUSTOMER_REFUSED", label: "Customer Refused" },
] as const;

const LANGUAGE_OPTIONS: Array<{ value: SupportedLanguage; label: string }> = [
  { value: "hinglish", label: "Hinglish" },
  { value: "en", label: "English" },
  { value: "hi", label: "Hindi (हिन्दी)" },
  { value: "ta", label: "Tamil (தமிழ்)" },
];

export function CreateSandboxNdrModal({ open, onOpenChange }: CreateSandboxNdrModalProps) {
  const navigate = useNavigate();
  const { refreshMetrics } = useOps();
  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [reasonCode, setReasonCode] = useState("COD_NOT_READY");
  const [language, setLanguage] = useState<SupportedLanguage>("hinglish");
  const [brand, setBrand] = useState("default");
  const [customerName, setCustomerName] = useState("Aarav Sharma");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    api
      .listBrands(controller.signal)
      .then((list) => setBrands(list))
      .catch(() => setBrands([]));
    return () => controller.abort();
  }, [open]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createSandboxNdr({
        reason_code: reasonCode,
        preferred_language: language,
        brand,
        customer_name: customerName.trim() || "Demo Customer",
      });
      refreshMetrics();
      onOpenChange(false);
      navigate(`/inbox?awb=${encodeURIComponent(created.awb)}`);
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? err.detail
          : "Could not create sandbox NDR. Verify backend and TMS sandbox connectivity.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="overscroll-contain sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Create Sandbox NDR</DialogTitle>
          <DialogDescription>
            Seeds a fresh NDR in Mock TMS sandbox and triggers Turn-0 outreach immediately.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="sbx-reason" className="text-xs font-medium text-[var(--ink-secondary)]">
              NDR Reason Code
            </label>
            <select
              id="sbx-reason"
              value={reasonCode}
              onChange={(e) => setReasonCode(e.target.value)}
              className="h-9 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {REASON_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label htmlFor="sbx-lang" className="text-xs font-medium text-[var(--ink-secondary)]">
                Preferred Language
              </label>
              <select
                id="sbx-lang"
                value={language}
                onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
                className="h-9 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {LANGUAGE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="sbx-brand" className="text-xs font-medium text-[var(--ink-secondary)]">
                Brand policy
              </label>
              <select
                id="sbx-brand"
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                className="h-9 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="default">TMS Default (Auto)</option>
                {brands
                  .filter((b) => b.brand_name.toLowerCase() !== "default")
                  .map((b) => (
                    <option key={b.brand_name} value={b.brand_name}>
                      {b.brand_name}
                    </option>
                  ))}
              </select>
            </div>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="sbx-name" className="text-xs font-medium text-[var(--ink-secondary)]">
              Customer Name
            </label>
            <input
              id="sbx-name"
              type="text"
              autoComplete="off"
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="e.g. Priya Menon…"
              className="h-9 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>

          {error && (
            <p role="alert" className="rounded-md bg-[var(--status-red-bg)] px-3 py-2 text-xs text-[var(--status-red)]">
              {error}
            </p>
          )}

          <DialogFooter>
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="inline-flex h-9 cursor-pointer items-center justify-center rounded-md border border-[var(--border-hairline)] px-4 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-md bg-primary px-4 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-60"
            >
              {submitting && <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />}
              <span>{submitting ? "Creating…" : "Create Sandbox NDR"}</span>
            </button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
