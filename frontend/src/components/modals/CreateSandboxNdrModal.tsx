import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Loader2, PackagePlus } from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { BrandConfigOut, SupportedLanguage } from "@/api/types";
import { TurnstileGate } from "@/components/shared/TurnstileGate";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useOps } from "@/context/OpsContext";
import { isSessionResetError } from "@/hooks/useTurnstileGate";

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

const FIELD_CLASS =
  "h-9 w-full rounded-lg border border-white/12 bg-[#101015] px-3 text-[13.5px] text-[var(--ink-primary)] placeholder:text-[var(--ink-low)] transition-colors hover:border-white/20 focus-visible:border-white/35 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/25";

export function CreateSandboxNdrModal({ open, onOpenChange }: CreateSandboxNdrModalProps) {
  const navigate = useNavigate();
  const { health, simSessionReady, resetSimSession, refreshMetrics, retryHealth } = useOps();
  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [reasonCode, setReasonCode] = useState("COD_NOT_READY");
  const [language, setLanguage] = useState<SupportedLanguage>("hinglish");
  const [brand, setBrand] = useState("default");
  const [customerName, setCustomerName] = useState("Aarav Sharma");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const healthReady = health !== null;
  const captchaEnabled = Boolean(health?.captcha_enabled);
  const needsCaptcha = open && captchaEnabled && !simSessionReady;
  const submitBlocked = submitting || !healthReady || needsCaptcha;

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
    if (submitBlocked) return;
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
      // Use ?select=<awb> so the new thread opens WITHOUT hiding earlier sandbox threads
      navigate(`/inbox?select=${encodeURIComponent(created.awb)}`);
    } catch (err: unknown) {
      if (captchaEnabled && isSessionResetError(err)) {
        resetSimSession();
        setError("Session verification required — please complete the check above and retry.");
      } else {
        setError(
          err instanceof ApiError
            ? err.detail
            : "Could not create sandbox NDR. Verify backend and TMS sandbox connectivity.",
        );
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="silver-rim overscroll-contain overflow-hidden rounded-2xl border border-white/15 bg-[#09090d] p-0 text-[var(--ink-primary)] shadow-[0_24px_70px_rgba(0,0,0,0.85)] sm:max-w-md">
        {/* Specular brushed-silver top hairline */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-white/35 to-transparent"
        />

        <DialogHeader className="border-b border-[var(--border-hairline)] bg-[#0c0c11] px-5 pt-5 pb-4 text-left">
          <div className="flex items-center gap-3">
            <span className="silver-rim grid size-9 shrink-0 place-items-center rounded-xl border border-white/14 bg-[#14151c] text-[#e4e6ec]">
              <PackagePlus className="size-4" aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <DialogTitle className="text-[16px] font-semibold tracking-tight text-white">
                Create Sandbox NDR
              </DialogTitle>
              <DialogDescription className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
                Seeds a fresh failed delivery in Mock TMS and starts Turn-0 outreach.
              </DialogDescription>
            </div>
          </div>
        </DialogHeader>

        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4 px-5 py-5">
          <div className="space-y-1.5">
            <label
              htmlFor="sbx-reason"
              className="block text-[12px] font-medium text-[var(--ink-secondary)]"
            >
              NDR Reason Code
            </label>
            <select
              id="sbx-reason"
              value={reasonCode}
              onChange={(e) => setReasonCode(e.target.value)}
              className={FIELD_CLASS}
            >
              {REASON_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label
                htmlFor="sbx-lang"
                className="block text-[12px] font-medium text-[var(--ink-secondary)]"
              >
                Preferred Language
              </label>
              <select
                id="sbx-lang"
                value={language}
                onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
                className={FIELD_CLASS}
              >
                {LANGUAGE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="sbx-brand"
                className="block text-[12px] font-medium text-[var(--ink-secondary)]"
              >
                Brand Policy
              </label>
              <select
                id="sbx-brand"
                value={brand}
                onChange={(e) => setBrand(e.target.value)}
                className={FIELD_CLASS}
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
            <label
              htmlFor="sbx-name"
              className="block text-[12px] font-medium text-[var(--ink-secondary)]"
            >
              Customer Name
            </label>
            <input
              id="sbx-name"
              type="text"
              autoComplete="off"
              value={customerName}
              onChange={(e) => setCustomerName(e.target.value)}
              placeholder="e.g. Priya Menon…"
              className={FIELD_CLASS}
            />
          </div>

          {!healthReady && (
            <div className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[#0d0d11] px-3 py-2 text-[12px] text-[var(--ink-muted)]">
              <span className="inline-flex items-center gap-2">
                <Loader2 className="size-3.5 shrink-0 animate-spin" aria-hidden="true" />
                <span>Connecting to backend…</span>
              </span>
              <button
                type="button"
                onClick={retryHealth}
                className="inline-flex h-6 shrink-0 cursor-pointer items-center rounded-md border border-white/15 bg-white/[0.05] px-2 text-[11px] font-medium text-[var(--ink-primary)] hover:bg-white/[0.1]"
              >
                Retry
              </button>
            </div>
          )}

          <TurnstileGate
            enabled={needsCaptcha}
            label="Verify once to create sandbox NDRs & chat as customer:"
          />

          {error && (
            <p
              role="alert"
              className="rounded-lg border border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-3 py-2 text-[12.5px] text-[var(--status-red)]"
            >
              {error}
            </p>
          )}

          <DialogFooter className="gap-2 border-t border-[var(--border-hairline)] pt-4">
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="inline-flex h-9 cursor-pointer items-center justify-center rounded-lg border border-white/12 bg-white/[0.03] px-4 text-[13px] font-medium text-[var(--ink-secondary)] transition-colors hover:border-white/22 hover:bg-white/[0.07] hover:text-white"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitBlocked}
              className="btn-silver inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg px-4 text-[13px] font-medium disabled:opacity-60"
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
