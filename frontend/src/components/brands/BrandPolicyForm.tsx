import { useEffect, useState, type FormEvent } from "react";
import { Check, Loader2 } from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { AllowedAction, BrandConfigOut, SupportedLanguage } from "@/api/types";
import { Checkbox } from "@/components/ui/checkbox";
import { Switch } from "@/components/ui/switch";

interface BrandPolicyFormProps {
  brand: BrandConfigOut;
  onSaved: (updated: BrandConfigOut) => void;
}

const ACTION_CHOICES: Array<{ value: AllowedAction; label: string }> = [
  { value: "reattempt", label: "Reattempt" },
  { value: "address", label: "Update address" },
  { value: "prepaid", label: "COD → Prepaid" },
  { value: "rto", label: "Confirm RTO" },
];

const LANG_CHOICES: Array<{ value: SupportedLanguage; label: string }> = [
  { value: "en", label: "English" },
  { value: "hinglish", label: "Hinglish" },
  { value: "hi", label: "Hindi (हिन्दी)" },
  { value: "ta", label: "Tamil (தமிழ்)" },
];

const FIELD_CLASS =
  "h-9 w-full rounded-lg border border-white/12 bg-[#111116] px-3 text-[13px] text-[var(--ink-primary)] focus-visible:border-white/35 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white/20";

/**
 * Grouped human-psychology policy editor:
 * 1. Voice & Escalation  2. Automation Guardrails  3. Follow-up Limits
 */
export function BrandPolicyForm({ brand, onSaved }: BrandPolicyFormProps) {
  const [tone, setTone] = useState(brand.tone);
  const [actions, setActions] = useState<AllowedAction[]>(brand.allowed_actions);
  const [languages, setLanguages] = useState<SupportedLanguage[]>(brand.supported_languages);
  const [maxReminders, setMaxReminders] = useState(brand.max_reminders);
  const [escalationPhone, setEscalationPhone] = useState(brand.escalation_phone);
  const [voiceFallback, setVoiceFallback] = useState(brand.allow_voice_fallback);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTone(brand.tone);
    setActions(brand.allowed_actions);
    setLanguages(brand.supported_languages);
    setMaxReminders(brand.max_reminders);
    setEscalationPhone(brand.escalation_phone);
    setVoiceFallback(brand.allow_voice_fallback);
    setError(null);
    setSavedNotice(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [brand.brand_name]);

  const toggleAction = (val: AllowedAction) => {
    setActions((prev) => (prev.includes(val) ? prev.filter((a) => a !== val) : [...prev, val]));
  };

  const toggleLang = (val: SupportedLanguage) => {
    setLanguages((prev) => (prev.includes(val) ? prev.filter((l) => l !== val) : [...prev, val]));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSavedNotice(false);

    if (!tone.trim()) {
      setError("Brand tone is required.");
      return;
    }
    if (languages.length === 0) {
      setError("Select at least one supported language.");
      return;
    }
    if (escalationPhone.trim().length < 3) {
      setError("Escalation phone must be at least 3 characters.");
      return;
    }

    setSaving(true);
    try {
      const updated = await api.updateBrand(brand.brand_name, {
        tone: tone.trim(),
        allowed_actions: actions,
        supported_languages: languages,
        max_reminders: Math.max(0, Math.min(2, Number(maxReminders))),
        escalation_phone: escalationPhone.trim(),
        allow_voice_fallback: voiceFallback,
      });
      onSaved(updated);
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 2500);
    } catch (err: unknown) {
      setError(err instanceof ApiError ? err.detail : "Could not save brand rules.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-6">
      {/* Group 1: Voice & Escalation */}
      <fieldset className="space-y-4 rounded-xl border border-[var(--border-hairline)] bg-[#0d0d12] p-4">
        <legend className="px-1.5 text-[11.5px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
          1. Voice &amp; Escalation
        </legend>

        <div className="grid gap-3 sm:grid-cols-[1fr_260px] sm:items-center">
          <div>
            <label htmlFor="brand-tone" className="text-[13.5px] font-medium text-[var(--ink-primary)]">
              Conversation tone
            </label>
            <p className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
              How the AI addresses buyers in every automated message.
            </p>
          </div>
          <input
            id="brand-tone"
            type="text"
            maxLength={80}
            value={tone}
            onChange={(e) => setTone(e.target.value)}
            placeholder="e.g. warm, crisp, luxury-polite"
            className={FIELD_CLASS}
          />
        </div>

        <div className="grid gap-3 border-t border-white/[0.06] pt-4 sm:grid-cols-[1fr_260px] sm:items-center">
          <div>
            <label htmlFor="brand-phone" className="text-[13.5px] font-medium text-[var(--ink-primary)]">
              Escalation support phone
            </label>
            <p className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
              Shared when a thread escalates to human ops or flags abuse.
            </p>
          </div>
          <input
            id="brand-phone"
            type="tel"
            maxLength={40}
            value={escalationPhone}
            onChange={(e) => setEscalationPhone(e.target.value)}
            placeholder="1800-123-4567"
            className={`font-tech ${FIELD_CLASS}`}
          />
        </div>
      </fieldset>

      {/* Group 2: Automation Guardrails */}
      <fieldset className="space-y-4 rounded-xl border border-[var(--border-hairline)] bg-[#0d0d12] p-4">
        <legend className="px-1.5 text-[11.5px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
          2. Automation Guardrails
        </legend>

        <div className="grid gap-3 sm:grid-cols-[1fr_340px] sm:items-start">
          <div>
            <p className="text-[13.5px] font-medium text-[var(--ink-primary)]">
              Allowed TMS actions
            </p>
            <p className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
              Unchecked actions will be handed off to human ops instead of auto-committing.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {ACTION_CHOICES.map((opt) => (
              <label
                key={opt.value}
                className="flex cursor-pointer items-center gap-2 rounded-lg border border-white/10 bg-[#111116] px-3 py-2 text-[12.5px] text-[var(--ink-primary)] hover:border-white/20"
              >
                <Checkbox
                  checked={actions.includes(opt.value)}
                  onCheckedChange={() => toggleAction(opt.value)}
                />
                <span className="whitespace-nowrap">{opt.label}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="grid gap-3 border-t border-white/[0.06] pt-4 sm:grid-cols-[1fr_340px] sm:items-start">
          <div>
            <p className="text-[13.5px] font-medium text-[var(--ink-primary)]">
              Supported languages
            </p>
            <p className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
              Buyers replying in these scripts receive localized confirmation prompts.
            </p>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {LANG_CHOICES.map((opt) => (
              <label
                key={opt.value}
                className="flex cursor-pointer items-center gap-2 rounded-lg border border-white/10 bg-[#111116] px-3 py-2 text-[12.5px] text-[var(--ink-primary)] hover:border-white/20"
              >
                <Checkbox
                  checked={languages.includes(opt.value)}
                  onCheckedChange={() => toggleLang(opt.value)}
                />
                <span className="whitespace-nowrap">{opt.label}</span>
              </label>
            ))}
          </div>
        </div>
      </fieldset>

      {/* Group 3: Follow-up Limits */}
      <fieldset className="space-y-4 rounded-xl border border-[var(--border-hairline)] bg-[#0d0d12] p-4">
        <legend className="px-1.5 text-[11.5px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
          3. Follow-up Limits
        </legend>

        <div className="grid gap-3 sm:grid-cols-[1fr_260px] sm:items-center">
          <div>
            <label htmlFor="brand-reminders" className="text-[13.5px] font-medium text-[var(--ink-primary)]">
              No-reply reminder cap
            </label>
            <p className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
              Maximum automated follow-ups before escalating to ops.
            </p>
          </div>
          <select
            id="brand-reminders"
            value={maxReminders}
            onChange={(e) => setMaxReminders(Number(e.target.value))}
            className={`font-tech ${FIELD_CLASS}`}
          >
            <option value={0}>0 — Escalate immediately</option>
            <option value={1}>1 reminder</option>
            <option value={2}>2 reminders</option>
          </select>
        </div>

        <div className="flex items-center justify-between gap-4 border-t border-white/[0.06] pt-4">
          <div>
            <p className="text-[13.5px] font-medium text-[var(--ink-primary)]">Voice fallback</p>
            <p className="mt-0.5 text-[12.5px] text-[var(--ink-muted)]">
              Permit automated voice outreach when WhatsApp messages go unanswered.
            </p>
          </div>
          <Switch checked={voiceFallback} onCheckedChange={setVoiceFallback} />
        </div>
      </fieldset>

      {/* Footer Save Bar */}
      <div>
        {error && (
          <p
            role="alert"
            className="mb-3 rounded-lg border border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-3 py-2 text-[13px] text-[var(--status-red)]"
          >
            {error}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <span aria-live="polite" className="text-[13px] text-[var(--status-emerald)]">
            {savedNotice ? "Saved — active immediately on next customer turn." : ""}
          </span>
          <button
            type="submit"
            disabled={saving}
            className="btn-silver inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg px-4 text-[13px] font-medium disabled:opacity-60"
          >
            {saving ? (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            ) : savedNotice ? (
              <Check className="size-4" aria-hidden="true" />
            ) : null}
            <span>{saving ? "Saving…" : savedNotice ? "Saved" : "Save changes"}</span>
          </button>
        </div>
      </div>
    </form>
  );
}
