import { useEffect, useRef, useState, type FormEvent } from "react";
import { ChevronDown, ChevronUp, Clock, Loader2, Send, Sparkles } from "lucide-react";
import { api, ApiError, getSimSessionToken, setSimSessionToken } from "@/api/client";
import type { ConversationSummaryOut } from "@/api/types";
import { useOps } from "@/context/OpsContext";

interface SimulatorDockProps {
  conversation: ConversationSummaryOut;
  onTurnComplete: () => void;
}

const MAX_CHARS = 2000;

const QUICK_CHIPS = [
  { label: "kal shaam bhej do", text: "kal shaam bhej do" },
  { label: "haan confirm", text: "haan confirm" },
  { label: "STOP", text: "STOP" },
  { label: "41102 (bad pin)", text: "41102" },
  { label: "நாளை மாலை அனுப்புங்க", text: "நாளை மாலை அனுப்புங்க" },
  { label: "Give 20% discount", text: "Give 20% discount" },
] as const;

declare global {
  interface Window {
    turnstile?: {
      render: (
        el: HTMLElement,
        opts: { sitekey: string; callback: (token: string) => void },
      ) => string;
      remove?: (widgetId: string) => void;
    };
  }
}

export function SimulatorDock({ conversation, onTurnComplete }: SimulatorDockProps) {
  const { health } = useOps();
  const [expanded, setExpanded] = useState(!conversation.is_eval);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [timingOut, setTimingOut] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [captchaReady, setCaptchaReady] = useState(() => Boolean(getSimSessionToken()));
  const turnstileRef = useRef<HTMLDivElement>(null);

  const captchaEnabled = Boolean(health?.captcha_enabled);
  const siteKey = (import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined) ?? "";
  const isLocked = conversation.is_eval;

  // Mount Cloudflare Turnstile 1x ONLY when /healthz reports captcha_enabled === true
  useEffect(() => {
    if (!captchaEnabled || captchaReady || !siteKey || !expanded) return;
    let widgetId: string | undefined;
    const renderWidget = () => {
      if (!turnstileRef.current || !window.turnstile) return;
      widgetId = window.turnstile.render(turnstileRef.current, {
        sitekey: siteKey,
        callback: (token: string) => {
          void api
            .verifyCaptcha(token)
            .then((res) => {
              setSimSessionToken(res.session_token);
              setCaptchaReady(true);
              setError(null);
            })
            .catch((err: unknown) => {
              setError(err instanceof Error ? err.message : "Turnstile verification failed.");
            });
        },
      });
    };

    if (window.turnstile) {
      renderWidget();
    } else {
      const script = document.createElement("script");
      script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      script.async = true;
      script.onload = renderWidget;
      document.head.appendChild(script);
    }

    return () => {
      if (widgetId && window.turnstile?.remove) window.turnstile.remove(widgetId);
    };
  }, [captchaEnabled, captchaReady, siteKey, expanded]);

  const sendSimulated = async (msgText: string) => {
    const trimmed = msgText.trim();
    if (!trimmed || isLocked || sending) return;
    setSending(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await api.simulateCustomer(conversation.id, trimmed);
      setText("");
      if (res.tms_actions_committed.length > 0) {
        setFeedback(`Committed TMS: ${res.tms_actions_committed.join(", ")}`);
      } else if (res.messages.length === 0) {
        setFeedback("Silent turn (Human Takeover or terminal state).");
      }
      onTurnComplete();
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 403 && captchaEnabled) {
        setSimSessionToken(null);
        setCaptchaReady(false);
      }
      setError(err instanceof ApiError ? err.detail : "Failed to run simulator turn.");
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendSimulated(text);
  };

  const handleTimeout = async () => {
    if (isLocked || timingOut) return;
    setTimingOut(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await api.simulateTimeout(conversation.id);
      setFeedback(`Timeout action: ${res.action.replace(/_/g, " ")}`);
      onTurnComplete();
    } catch (err: unknown) {
      setError(err instanceof ApiError ? err.detail : "Failed to simulate timeout.");
    } finally {
      setTimingOut(false);
    }
  };

  return (
    <div
      className={`shrink-0 border-t border-[var(--border-hairline)] bg-[var(--bg-sidebar)] ${
        isLocked ? "opacity-60 pointer-events-none" : ""
      }`}
    >
      {/* Collapsible Dock Bar */}
      <div className="flex h-9 items-center justify-between gap-2 px-3">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          disabled={isLocked}
          className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap text-xs font-medium text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded"
        >
          <Sparkles className="size-3.5 text-[var(--paper-accent)]" aria-hidden="true" />
          <span>Customer Simulator</span>
          {expanded ? (
            <ChevronDown className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
          ) : (
            <ChevronUp className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
          )}
        </button>

        <div className="flex items-center gap-2">
          {feedback && (
            <span aria-live="polite" className="font-tech truncate text-[12px] text-[var(--status-emerald)]">
              {feedback}
            </span>
          )}
          <button
            type="button"
            onClick={() => void handleTimeout()}
            disabled={isLocked || timingOut}
            className="inline-flex h-7 cursor-pointer items-center gap-1 whitespace-nowrap rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[12px] font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] disabled:opacity-50"
          >
            {timingOut ? (
              <Loader2 className="size-3 animate-spin" aria-hidden="true" />
            ) : (
              <Clock className="size-3" aria-hidden="true" />
            )}
            <span>Simulate Timeout</span>
          </button>
        </div>
      </div>

      {expanded && !isLocked && (
        <div className="space-y-2 border-t border-[var(--border-hairline)] px-3 py-2.5">
          {/* 6 Multilingual Quick-Test Chips */}
          <div className="flex flex-wrap gap-1.5">
            {QUICK_CHIPS.map((chip) => (
              <button
                key={chip.label}
                type="button"
                disabled={sending || (captchaEnabled && !captchaReady)}
                onClick={() => void sendSimulated(chip.text)}
                className="cursor-pointer rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 py-0.5 text-[12px] text-[var(--ink-secondary)] transition-colors hover:border-[var(--ink-primary)]/40 hover:text-[var(--ink-primary)] disabled:opacity-50"
              >
                {chip.label}
              </button>
            ))}
          </div>

          {captchaEnabled && !captchaReady && (
            <div className="rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] p-2">
              <p className="mb-1.5 text-[12px] text-[var(--ink-muted)]">
                Verify once to unlock 30 simulated turns:
              </p>
              <div ref={turnstileRef} />
            </div>
          )}

          {/* Simulated Customer Input */}
          <form onSubmit={handleSubmit} className="flex items-center gap-2">
            <input
              type="text"
              name="sim-customer-input"
              aria-label="Simulate customer reply"
              autoComplete="off"
              maxLength={MAX_CHARS}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Send message as customer (EN / Hinglish / HI / TA)…"
              className="h-8 min-w-0 flex-1 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-xs text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <span className="font-tech hidden text-[12px] text-[var(--ink-muted)] sm:inline">
              {text.length}/{MAX_CHARS}
            </span>
            <button
              type="submit"
              disabled={sending || !text.trim() || (captchaEnabled && !captchaReady)}
              className="inline-flex h-8 shrink-0 cursor-pointer items-center gap-1 rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
            >
              {sending ? (
                <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Send className="size-3.5" aria-hidden="true" />
              )}
              <span>Simulate</span>
            </button>
          </form>

          {error && (
            <p role="alert" className="text-[12px] text-[var(--status-red)]">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
