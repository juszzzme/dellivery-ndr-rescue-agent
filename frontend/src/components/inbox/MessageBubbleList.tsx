import { useEffect, useRef, useState } from "react";
import { ArrowDown, ExternalLink } from "lucide-react";
import { formatIstTime } from "@/api/client";
import type { ConversationSummaryOut, MessageOut } from "@/api/types";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import { Skeleton } from "@/components/ui/skeleton";
import { useOpsPersona } from "@/lib/avatars";

interface MessageBubbleListProps {
  conversation: ConversationSummaryOut;
  messages: MessageOut[];
  loading: boolean;
}

const URL_SPLIT_RE = /(https?:\/\/[^\s<>"]+)/g;

function renderMessageText(text: string) {
  const parts = text.split(URL_SPLIT_RE);
  return parts.map((part, idx) => {
    if (part.startsWith("https://") || part.startsWith("http://")) {
      return (
        <a
          key={idx}
          href={part}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 font-medium underline underline-offset-2 break-all hover:opacity-80"
        >
          <span>{part}</span>
          <ExternalLink className="inline size-3.5 shrink-0" aria-hidden="true" />
        </a>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

/**
 * Balanced obsidian chat feed with distinct DiceBear avatars for Customer, AI Bot,
 * and Human Ops-in-charge, plus calm reading measure (max-w-[620px]).
 */
export function MessageBubbleList({
  conversation,
  messages,
  loading,
}: MessageBubbleListProps) {
  const { persona } = useOpsPersona();
  const scrollRef = useRef<HTMLDivElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);
  const prevCountRef = useRef(0);
  const [showJumpDown, setShowJumpDown] = useState(false);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    const nearBottom = distFromBottom <= 80;
    stickToBottomRef.current = nearBottom;
    setShowJumpDown(!nearBottom && messages.length > 3);
  };

  useEffect(() => {
    const grew = messages.length > prevCountRef.current;
    prevCountRef.current = messages.length;
    if (grew && stickToBottomRef.current) {
      endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [messages.length]);

  useEffect(() => {
    stickToBottomRef.current = true;
    prevCountRef.current = 0;
    setShowJumpDown(false);
  }, [conversation.id]);

  if (loading && messages.length === 0) {
    return (
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5 sm:px-6">
        <div className="mx-auto max-w-[820px] space-y-4">
          <Skeleton className="h-16 w-3/4 rounded-2xl" />
          <Skeleton className="ml-auto h-14 w-2/3 rounded-2xl" />
          <Skeleton className="h-12 w-1/2 rounded-2xl" />
        </div>
      </div>
    );
  }

  return (
    <div className="relative min-h-0 flex-1 bg-[#09090c]">
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="h-full overflow-y-auto overscroll-contain px-4 py-5 sm:px-6"
      >
        <div className="mx-auto flex max-w-[820px] flex-col gap-4">
          {/* Context Marker */}
          <div className="flex items-center gap-3">
            <div className="h-px flex-1 bg-[var(--border-hairline)]" />
            <span className="font-tech rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-0.5 text-[11px] text-[var(--ink-muted)]">
              {conversation.reason_code.replace(/_/g, " ")} · Attempt #{conversation.attempt_no}
            </span>
            <div className="h-px flex-1 bg-[var(--border-hairline)]" />
          </div>

          {messages.length === 0 ? (
            <div className="flex min-h-[200px] items-center justify-center text-[13px] text-[var(--ink-muted)]">
              No messages recorded on this thread yet.
            </div>
          ) : (
            messages.map((msg) => {
              const isCustomer = msg.sender === "customer";
              const isHumanAgent = msg.sender === "human_agent";
              const isRight = !isCustomer;

              const senderLabel = isCustomer
                ? conversation.customer_first_name
                : isHumanAgent
                  ? persona.name
                  : "Dellivery AI";

              return (
                <article
                  key={msg.id}
                  className={`flex gap-2.5 ${isRight ? "flex-row-reverse" : "flex-row"}`}
                >
                  <OpsAvatar
                    role={isCustomer ? "customer" : isHumanAgent ? "human" : "bot"}
                    seed={`${conversation.awb}-${conversation.id}`}
                    persona={persona}
                    alt={senderLabel}
                    size="md"
                    className="mt-1"
                  />

                  <div
                    className={`flex max-w-[82%] min-w-0 flex-col ${isRight ? "items-end" : "items-start"}`}
                  >
                    <div className="mb-1 flex flex-wrap items-center gap-1.5 text-[12px] text-[var(--ink-muted)]">
                      <span className="font-medium text-[var(--ink-secondary)]">{senderLabel}</span>
                      <span
                        className={
                          isCustomer
                            ? "rounded-full border border-[var(--border-hairline)] bg-white/[0.04] px-1.5 py-0.2 text-[11px] text-[var(--ink-muted)]"
                            : isHumanAgent
                              ? "rounded-full border border-[var(--bubble-human-border)]/50 bg-[var(--bubble-human-bg)] px-1.5 py-0.2 text-[11px] font-medium text-[var(--status-amber)]"
                              : "rounded-full border border-white/12 bg-white/[0.05] px-1.5 py-0.2 text-[11px] text-[#c7cbd4]"
                        }
                      >
                        {isCustomer ? "Customer" : isHumanAgent ? "Human Ops" : "AI Bot"}
                      </span>
                      {msg.detected_language && (
                        <span className="font-tech text-[11px] uppercase text-[var(--ink-low)]">
                          {msg.detected_language}
                        </span>
                      )}
                      <span className="font-tech text-[11px] text-[var(--ink-low)]">
                        {formatIstTime(msg.created_at)}
                      </span>
                    </div>

                    <div
                      className={
                        isCustomer
                          ? "indic-copy rounded-2xl rounded-tl-sm border border-[var(--border-hairline)] bg-[#16161c] px-3.5 py-2.5 text-[13.5px] leading-relaxed whitespace-pre-wrap break-words text-[var(--ink-primary)]"
                          : isHumanAgent
                            ? "indic-copy rounded-2xl rounded-tr-sm border border-[var(--bubble-human-border)]/55 bg-[var(--bubble-human-bg)] px-3.5 py-2.5 text-[13.5px] leading-relaxed whitespace-pre-wrap break-words text-[var(--ink-primary)]"
                            : "silver-rim indic-copy rounded-2xl rounded-tr-sm border border-white/[0.1] bg-[#111116] px-3.5 py-2.5 text-[13.5px] leading-relaxed whitespace-pre-wrap break-words text-[var(--ink-primary)]"
                      }
                    >
                      {renderMessageText(msg.text)}
                    </div>
                  </div>
                </article>
              );
            })
          )}
          <div ref={endRef} />
        </div>
      </div>

      {showJumpDown && (
        <button
          type="button"
          onClick={() => endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" })}
          className="absolute bottom-3 left-1/2 inline-flex -translate-x-1/2 cursor-pointer items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1.5 text-[12px] font-medium text-[var(--ink-primary)] shadow-sm transition-colors hover:bg-[var(--bg-hover)]"
        >
          <ArrowDown className="size-3.5" aria-hidden="true" />
          Latest messages
        </button>
      )}
    </div>
  );
}
