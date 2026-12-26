import { useState, type FormEvent } from "react";
import {
  Bot,
  Headphones,
  Loader2,
  Lock,
  MessageSquare,
  PanelRightClose,
  PanelRightOpen,
  Send,
} from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { ConversationSummaryOut, MessageOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { MessageBubbleList } from "@/components/inbox/MessageBubbleList";
import { SimulatorDock } from "@/components/inbox/SimulatorDock";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Textarea } from "@/components/ui/textarea";

interface ChatPaneProps {
  conversation: ConversationSummaryOut | null;
  messages: MessageOut[];
  loading: boolean;
  inspectorOpen: boolean;
  onToggleInspector: () => void;
  onConversationPatched: (next: ConversationSummaryOut) => void;
  onRefreshThread: () => void;
}

const MAX_AGENT_CHARS = 2000;

export function ChatPane({
  conversation,
  messages,
  loading,
  inspectorOpen,
  onToggleInspector,
  onConversationPatched,
  onRefreshThread,
}: ChatPaneProps) {
  const [togglingOwner, setTogglingOwner] = useState(false);
  const [agentText, setAgentText] = useState("");
  const [sendingAgent, setSendingAgent] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  if (!conversation) {
    return (
      <section
        aria-label="Conversation workspace"
        className="flex min-w-0 flex-1 flex-col items-center justify-center gap-2 bg-[var(--bg-surface)] p-6 text-center"
      >
        <MessageSquare className="size-7 text-[var(--ink-muted)]" aria-hidden="true" />
        <h3 className="text-[15px] font-semibold text-[var(--ink-primary)]">
          Select a conversation
        </h3>
        <p className="max-w-xs text-[13px] text-[var(--ink-muted)]">
          Pick a shipment from the queue or click <strong>New NDR</strong> in the top bar to start
          a live rescue session.
        </p>
      </section>
    );
  }

  const isEval = conversation.is_eval;
  const isHumanOwner = conversation.owner === "human";

  const handleToggleOwner = async () => {
    if (isEval || togglingOwner) return;
    setTogglingOwner(true);
    setActionError(null);
    try {
      const updated = isHumanOwner
        ? await api.handback(conversation.id)
        : await api.takeover(conversation.id);
      onConversationPatched(updated);
      onRefreshThread();
    } catch (err: unknown) {
      setActionError(err instanceof ApiError ? err.detail : "Could not change ownership.");
    } finally {
      setTogglingOwner(false);
    }
  };

  const handleSendAgentMessage = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = agentText.trim();
    if (!trimmed || !isHumanOwner || isEval || sendingAgent) return;
    setSendingAgent(true);
    setActionError(null);
    try {
      await api.sendAgentMessage(conversation.id, trimmed);
      setAgentText("");
      onRefreshThread();
    } catch (err: unknown) {
      setActionError(err instanceof ApiError ? err.detail : "Failed to send Ops message.");
    } finally {
      setSendingAgent(false);
    }
  };

  return (
    <section
      aria-label={`Chat with ${conversation.customer_first_name}`}
      className="flex min-w-0 flex-1 flex-col bg-[var(--bg-surface)]"
    >
      {/* Clean Thread Header */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-4">
        <div className="flex min-w-0 items-center gap-2">
          <Breadcrumb>
            <BreadcrumbList className="flex-nowrap text-[14px]">
              <BreadcrumbItem className="hidden lg:inline-flex">
                <span translate="no" className="text-[var(--ink-muted)]">
                  {conversation.brand}
                </span>
              </BreadcrumbItem>
              <BreadcrumbSeparator className="hidden lg:inline-flex" />
              <BreadcrumbItem className="min-w-0">
                <BreadcrumbPage className="truncate font-semibold text-[var(--ink-primary)]">
                  {conversation.customer_first_name}
                </BreadcrumbPage>
              </BreadcrumbItem>
            </BreadcrumbList>
          </Breadcrumb>

          <span
            translate="no"
            className="font-tech hidden shrink-0 text-[12px] text-[var(--ink-muted)] sm:inline"
          >
            {conversation.awb}
          </span>
          <CopyButton
            text={conversation.awb}
            label={`Copy AWB ${conversation.awb}`}
            variant="ghost"
            size="xs"
          />

          {isEval && (
            <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-hover)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--ink-secondary)]">
              <Lock className="size-3" aria-hidden="true" />
              Eval — Read only
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <div className={isEval ? "pointer-events-none opacity-60" : ""}>
            <button
              type="button"
              disabled={isEval || togglingOwner}
              onClick={() => void handleToggleOwner()}
              className={`inline-flex h-8 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                isHumanOwner
                  ? "border border-[var(--status-amber)]/40 bg-[var(--status-amber-bg)] text-[var(--status-amber)] hover:opacity-90"
                  : "btn-silver"
              }`}
            >
              {togglingOwner ? (
                <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
              ) : isHumanOwner ? (
                <Bot className="size-4" aria-hidden="true" />
              ) : (
                <Headphones className="size-4" aria-hidden="true" />
              )}
              <span>{isHumanOwner ? "Hand back" : "Take over"}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={onToggleInspector}
            aria-label={inspectorOpen ? "Collapse shipment details" : "Open shipment details"}
            className="grid size-8 cursor-pointer place-items-center rounded-lg text-[var(--ink-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {inspectorOpen ? (
              <PanelRightClose className="size-4" aria-hidden="true" />
            ) : (
              <PanelRightOpen className="size-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {actionError && (
        <div
          role="alert"
          className="shrink-0 border-b border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-4 py-2 text-[13px] text-[var(--status-red)]"
        >
          {actionError}
        </div>
      )}

      {/* Editorial Activity-Stream Chat Surface */}
      <MessageBubbleList conversation={conversation} messages={messages} loading={loading} />

      {/* Collapsible Bottom Simulator Dock */}
      <SimulatorDock conversation={conversation} onTurnComplete={onRefreshThread} />

      {/* Sticky Human Agent Composer */}
      <form
        onSubmit={(e) => void handleSendAgentMessage(e)}
        className={`shrink-0 border-t border-[var(--border-hairline)] bg-[var(--bg-surface)] px-4 py-3 ${
          isEval ? "pointer-events-none opacity-60" : ""
        }`}
      >
        <div className="mx-auto flex max-w-[680px] items-end gap-2">
          <Textarea
            name="agent-reply"
            aria-label="Send message as Human Ops Agent"
            rows={2}
            maxLength={MAX_AGENT_CHARS}
            disabled={!isHumanOwner || isEval || sendingAgent}
            value={agentText}
            onChange={(e) => setAgentText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void handleSendAgentMessage(e);
              }
            }}
            placeholder={
              isEval
                ? "Eval conversations are strictly read-only."
                : isHumanOwner
                  ? "Reply as Human Ops Agent (Enter to send, Shift+Enter for newline)…"
                  : "Click “Take over” above to reply manually as an Ops Agent…"
            }
            className="min-h-[56px] max-h-28 resize-none text-[13px]"
          />
          <button
            type="submit"
            disabled={!isHumanOwner || isEval || sendingAgent || !agentText.trim()}
            aria-label="Send Human Ops reply"
            className="btn-silver inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-[13px] font-medium disabled:opacity-40"
          >
            {sendingAgent ? (
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="size-4" aria-hidden="true" />
            )}
            <span>Send</span>
          </button>
        </div>
      </form>
    </section>
  );
}
