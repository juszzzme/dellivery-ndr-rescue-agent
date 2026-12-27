import { useEffect, useState, type FormEvent } from "react";
import { Headphones, Loader2 } from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { ConversationSummaryOut } from "@/api/types";
import { ComposerModeBar, type ComposerMode } from "@/components/inbox/ComposerModeBar";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import { RichComposer } from "@/components/inbox/RichComposer";
import { TurnstileGate } from "@/components/shared/TurnstileGate";
import { useOps } from "@/context/OpsContext";
import { isSessionResetError } from "@/hooks/useTurnstileGate";
import { useOpsPersona } from "@/lib/avatars";
import { cn } from "@/lib/utils";

interface InboxComposerDeckProps {
  conversation: ConversationSummaryOut;
  togglingOwner: boolean;
  onTakeOver: () => void;
  onTurnComplete: () => void;
}

const QUICK_CHIPS = [
  { label: "kal shaam bhej do", text: "kal shaam bhej do" },
  { label: "haan confirm", text: "haan confirm" },
  { label: "STOP", text: "STOP" },
  { label: "41102 (bad pin)", text: "41102" },
  { label: "நாளை மாலை அனுப்புங்க", text: "நாளை மாலை அனுப்புங்க" },
  { label: "Give 20% discount", text: "Give 20% discount" },
] as const;

export function InboxComposerDeck({
  conversation,
  togglingOwner,
  onTakeOver,
  onTurnComplete,
}: InboxComposerDeckProps) {
  const { health, backendError, simSessionReady, resetSimSession, retryHealth } = useOps();
  const { persona } = useOpsPersona();
  const isEval = conversation.is_eval;
  const isHumanOwner = conversation.owner === "human";

  const [mode, setMode] = useState<ComposerMode>(() => (isHumanOwner ? "human" : "simulator"));
  const [simText, setSimText] = useState("");
  const [agentText, setAgentText] = useState("");
  const [sending, setSending] = useState(false);
  const [timingOut, setTimingOut] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mobileCollapsed, setMobileCollapsed] = useState(false);

  const healthReady = health !== null;
  const captchaEnabled = Boolean(health?.captcha_enabled);
  const needsCaptcha = captchaEnabled && !simSessionReady && !isEval;
  const simLocked = isEval || !healthReady || needsCaptcha;

  useEffect(() => {
    setMode(isHumanOwner ? "human" : "simulator");
  }, [isHumanOwner, conversation.id]);

  useEffect(() => {
    setFeedback(null);
    setError(null);
  }, [conversation.id]);

  const sendSimulated = async (msgText: string) => {
    const trimmed = msgText.trim();
    if (!trimmed || simLocked || sending) return;
    setSending(true);
    setError(null);
    setFeedback(null);
    try {
      const res = await api.simulateCustomer(conversation.id, trimmed);
      setSimText("");
      if (res.tms_actions_committed.length > 0) {
        setFeedback(`Committed TMS: ${res.tms_actions_committed.join(", ")}`);
      } else if (res.messages.length === 0) {
        setFeedback("Silent turn (Human Takeover or terminal state).");
      }
      onTurnComplete();
    } catch (err: unknown) {
      if (captchaEnabled && isSessionResetError(err)) {
        resetSimSession();
        setError("Session verification required — please complete the check above and retry.");
      } else {
        setError(err instanceof ApiError ? err.detail : "Failed to run simulator turn.");
      }
    } finally {
      setSending(false);
    }
  };

  const handleSubmitAgent = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = agentText.trim();
    if (!trimmed || !isHumanOwner || isEval || sending) return;
    setSending(true);
    setError(null);
    setFeedback(null);
    try {
      await api.sendAgentMessage(conversation.id, trimmed);
      setAgentText("");
      onTurnComplete();
    } catch (err: unknown) {
      setError(err instanceof ApiError ? err.detail : "Failed to send Ops message.");
    } finally {
      setSending(false);
    }
  };

  const handleTimeout = async () => {
    if (isEval || !healthReady || timingOut) return;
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
      className={cn(
        "shrink-0 border-t border-[var(--border-hairline)] bg-[#09090c] px-3 pt-1.5 pb-2.5 sm:border-t-0 sm:px-6 sm:pt-2 sm:pb-4",
        isEval && "pointer-events-none opacity-60",
      )}
    >
      <div className="mx-auto max-w-[820px] space-y-2 sm:space-y-2.5">
        <ComposerModeBar
          mode={mode}
          persona={persona}
          feedback={feedback}
          isEval={isEval}
          timingOut={timingOut}
          mobileCollapsed={mobileCollapsed}
          onToggleMobileCollapse={() => setMobileCollapsed((v) => !v)}
          onModeChange={(next) => {
            setMode(next);
            setMobileCollapsed(false);
          }}
          onSimulateTimeout={() => void handleTimeout()}
        />

        <div className={cn(mobileCollapsed && "hidden sm:block")}>
        {mode === "simulator" ? (
          <div className="space-y-2">
            <div className="flex flex-nowrap gap-1.5 overflow-x-auto pb-0.5 [scrollbar-width:none] sm:flex-wrap sm:overflow-visible sm:pb-0 [&::-webkit-scrollbar]:hidden">
              {QUICK_CHIPS.map((chip) => (
                <button
                  key={chip.label}
                  type="button"
                  disabled={sending || simLocked}
                  onClick={() => void sendSimulated(chip.text)}
                  className="shrink-0 cursor-pointer whitespace-nowrap rounded-full border border-[var(--border-hairline)] bg-[#101015] px-2.5 py-0.5 text-[11.5px] text-[var(--ink-secondary)] transition-colors hover:border-white/25 hover:bg-white/[0.06] hover:text-white disabled:opacity-45"
                >
                  {chip.label}
                </button>
              ))}
            </div>

            {!healthReady && !isEval && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-hairline)] bg-[#0d0d11] px-3 py-2 text-[12px] text-[var(--ink-muted)]">
                <span className="inline-flex items-center gap-2">
                  <Loader2 className="size-3.5 shrink-0 animate-spin" aria-hidden="true" />
                  <span>
                    {backendError
                      ? `Connecting to backend (${backendError})…`
                      : "Connecting to backend… Customer simulator will unlock once ready."}
                  </span>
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

            <TurnstileGate enabled={needsCaptcha && mode === "simulator"} />

            <RichComposer
              name="sim-customer-input"
              ariaLabel="Simulate customer reply"
              value={simText}
              onChange={setSimText}
              onSubmit={(e) => {
                e.preventDefault();
                void sendSimulated(simText);
              }}
              placeholder={`Reply as ${conversation.customer_first_name} (EN / Hinglish / HI / TA)…`}
              submitLabel="Send as Customer"
              disabled={simLocked}
              submitting={sending}
              accentTone="simulator"
              footerLeft={
                <span className="inline-flex items-center gap-1.5">
                  <OpsAvatar
                    role="customer"
                    seed={`${conversation.awb}-${conversation.id}`}
                    size="sm"
                    className="size-4"
                  />
                  <span>
                    Simulating{" "}
                    <strong className="font-medium text-[var(--ink-secondary)]">
                      {conversation.customer_first_name}
                    </strong>{" "}
                    — live AI Bot turn
                  </span>
                </span>
              }
            />
          </div>
        ) : (
          <div className="space-y-2">
            {!isHumanOwner && !isEval && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--bubble-human-border)]/45 bg-[var(--bubble-human-bg)] px-3 py-2 text-[12px] text-[var(--status-amber)]">
                <span>AI Bot currently owns this thread. Take over to reply manually.</span>
                <button
                  type="button"
                  disabled={togglingOwner}
                  onClick={onTakeOver}
                  className="inline-flex h-7 cursor-pointer items-center gap-1 rounded-md border border-[var(--status-amber)]/40 bg-black/35 px-2.5 text-[12px] font-medium text-[var(--status-amber)] hover:bg-black/55"
                >
                  <Headphones className="size-3.5" aria-hidden="true" />
                  <span>Take over now</span>
                </button>
              </div>
            )}

            <RichComposer
              name="agent-reply"
              ariaLabel="Send message as Human Ops Agent"
              value={agentText}
              onChange={setAgentText}
              onSubmit={(e) => void handleSubmitAgent(e)}
              placeholder={
                isEval
                  ? "Eval conversations are strictly read-only."
                  : isHumanOwner
                    ? `Reply as ${persona.name} (${persona.role})…`
                    : "Take over this thread above to unlock manual Ops replies…"
              }
              submitLabel="Send as Ops"
              disabled={!isHumanOwner || isEval}
              submitting={sending}
              accentTone="human"
              footerLeft={
                <span className="inline-flex items-center gap-1.5">
                  <OpsAvatar role="human" persona={persona} size="sm" className="size-4" />
                  <span>
                    Replying as{" "}
                    <strong className="font-medium text-[var(--ink-secondary)]">
                      {persona.name}
                    </strong>{" "}
                    ({persona.role})
                  </span>
                </span>
              }
            />
          </div>
        )}
        </div>

        {error && (
          <p role="alert" className="text-[12px] text-[var(--status-red)]">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
