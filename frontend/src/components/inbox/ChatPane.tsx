import { useState } from "react";
import { Bot, Headphones, Loader2, Lock, MessageSquare, PanelRight } from "lucide-react";
import { api, ApiError } from "@/api/client";
import type { ConversationSummaryOut, MessageOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { InboxComposerDeck } from "@/components/inbox/InboxComposerDeck";
import { MessageBubbleList } from "@/components/inbox/MessageBubbleList";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { cn } from "@/lib/utils";

interface ChatPaneProps {
  conversation: ConversationSummaryOut | null;
  messages: MessageOut[];
  loading: boolean;
  inspectorOpen: boolean;
  onToggleInspector: () => void;
  onConversationPatched: (next: ConversationSummaryOut) => void;
  onRefreshThread: () => void;
}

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

  return (
    <section
      aria-label={`Chat with ${conversation.customer_first_name}`}
      className="flex min-w-0 flex-1 flex-col bg-[#09090c]"
    >
      {/* Clean Thread Header with Customer Avatar, Take Over, and Explicit Details Button */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[var(--border-hairline)] bg-[#060608] px-3.5 sm:px-4">
        <div className="flex min-w-0 items-center gap-2">
          <OpsAvatar
            role="customer"
            seed={`${conversation.awb}-${conversation.id}`}
            alt={conversation.customer_first_name}
            size="sm"
          />

          <Breadcrumb>
            <BreadcrumbList className="flex-nowrap text-[13.5px]">
              <BreadcrumbItem className="hidden xl:inline-flex">
                <span translate="no" className="text-[var(--ink-muted)]">
                  {conversation.brand}
                </span>
              </BreadcrumbItem>
              <BreadcrumbSeparator className="hidden xl:inline-flex" />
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
            <span className="hidden shrink-0 items-center gap-1 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-hover)] px-2 py-0.5 text-[11.5px] font-medium text-[var(--ink-secondary)] sm:inline-flex">
              <Lock className="size-3" aria-hidden="true" />
              Eval
            </span>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <div className={isEval ? "pointer-events-none opacity-60" : ""}>
            <button
              type="button"
              disabled={isEval || togglingOwner}
              onClick={() => void handleToggleOwner()}
              className={cn(
                "inline-flex h-8 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 text-[12.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:px-3",
                isHumanOwner
                  ? "border border-[var(--status-amber)]/40 bg-[var(--status-amber-bg)] text-[var(--status-amber)] hover:opacity-90"
                  : "btn-silver",
              )}
            >
              {togglingOwner ? (
                <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
              ) : isHumanOwner ? (
                <Bot className="size-3.5" aria-hidden="true" />
              ) : (
                <Headphones className="size-3.5" aria-hidden="true" />
              )}
              <span>{isHumanOwner ? "Hand back" : "Take over"}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={onToggleInspector}
            aria-pressed={inspectorOpen}
            className={cn(
              "hidden h-8 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 text-[12.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring md:inline-flex",
              inspectorOpen
                ? "silver-rim border-white/18 bg-white/[0.09] text-white"
                : "border-[var(--border-hairline)] bg-[#0d0d11] text-[var(--ink-secondary)] hover:bg-white/[0.06] hover:text-white",
            )}
          >
            <PanelRight className="size-3.5" aria-hidden="true" />
            <span>Details</span>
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

      {/* Balanced Activity-Stream Chat Surface */}
      <MessageBubbleList conversation={conversation} messages={messages} loading={loading} />

      {/* Unified Mode-Switched Rich Composer (Customer Simulator vs Human Ops) */}
      <InboxComposerDeck
        conversation={conversation}
        togglingOwner={togglingOwner}
        onTakeOver={() => void handleToggleOwner()}
        onTurnComplete={onRefreshThread}
      />
    </section>
  );
}
