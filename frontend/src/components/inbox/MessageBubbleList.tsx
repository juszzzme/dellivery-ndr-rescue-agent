import { useEffect, useRef, useState } from "react";
import { ArrowDown, Bot, ExternalLink, Headphones, User } from "lucide-react";
import { formatIstTime } from "@/api/client";
import type { ConversationSummaryOut, MessageOut } from "@/api/types";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Skeleton } from "@/components/ui/skeleton";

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
 * Editorial Activity-Stream Chat Surface inspired by shadcn/ui June 2026 Chat Components
 * (Message, Bubble, Marker, MessageScroller) — centered max-w-[680px] reading measure,
 * crisp monochrome hierarchy, and sticky scroll-to-latest pill.
 */
export function MessageBubbleList({
  conversation,
  messages,
  loading,
}: MessageBubbleListProps) {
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
      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-5">
        <div className="mx-auto max-w-[680px] space-y-4">
          <Skeleton className="h-16 w-3/4 rounded-2xl" />
          <Skeleton className="ml-auto h-14 w-2/3 rounded-2xl" />
          <Skeleton className="h-12 w-1/2 rounded-2xl" />
        </div>
      </div>
    );
  }

  return (
    <div className="relative min-h-0 flex-1 bg-[#0b0b0e]">
      <div
        ref={scrollRef}
        onScroll={handleScroll}
        className="h-full overflow-y-auto overscroll-contain px-4 py-5 sm:px-6"
      >
        <div className="mx-auto flex max-w-[680px] flex-col gap-5">
          {/* Marker pill for shipment context */}
          <div className="flex items-center gap-3">
            <div className="h-px flex-1 bg-[var(--border-hairline)]" />
            <span className="font-tech rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-0.5 text-[12px] text-[var(--ink-muted)]">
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
                  ? "Ops Agent"
                  : "Dellivery AI";

              return (
                <article
                  key={msg.id}
                  className={`flex gap-3 ${isRight ? "flex-row-reverse" : "flex-row"}`}
                >
                  <Avatar className="mt-1 size-8 shrink-0">
                    <AvatarFallback
                      className={
                        isCustomer
                          ? "border border-[var(--border-hairline)] bg-[var(--paper-wash)] text-[var(--ink-primary)]"
                          : isHumanAgent
                            ? "border border-[var(--bubble-human-border)]/50 bg-[var(--bubble-human-bg)] text-[var(--status-amber)]"
                            : "bg-primary text-primary-foreground"
                      }
                    >
                      {isCustomer ? (
                        <User className="size-4" aria-hidden="true" />
                      ) : isHumanAgent ? (
                        <Headphones className="size-4" aria-hidden="true" />
                      ) : (
                        <Bot className="size-4" aria-hidden="true" />
                      )}
                    </AvatarFallback>
                  </Avatar>

                  <div
                    className={`flex max-w-[85%] min-w-0 flex-col ${isRight ? "items-end" : "items-start"}`}
                  >
                    <div className="mb-1.5 flex items-center gap-2 text-[12px] text-[var(--ink-muted)]">
                      <span className="font-medium text-[var(--ink-secondary)]">{senderLabel}</span>
                      {isHumanAgent && (
                        <span className="inline-flex items-center gap-1 rounded-full border border-[var(--bubble-human-border)]/45 bg-[var(--bubble-human-bg)] px-2 py-0.5 text-[12px] font-medium text-[var(--status-amber)]">
                          Human Ops
                        </span>
                      )}
                      {msg.detected_language && (
                        <span className="font-tech uppercase text-[var(--ink-low)]">
                          {msg.detected_language}
                        </span>
                      )}
                      <span className="font-tech text-[var(--ink-low)]">
                        {formatIstTime(msg.created_at)}
                      </span>
                    </div>

                    <div
                      className={
                        isCustomer
                          ? "indic-copy rounded-2xl rounded-tl-sm border border-[var(--border-hairline)] bg-[#17171d] px-4 py-3 text-[14px] leading-relaxed whitespace-pre-wrap break-words text-[var(--ink-primary)]"
                          : isHumanAgent
                            ? "indic-copy rounded-2xl rounded-tr-sm border border-[var(--bubble-human-border)]/55 bg-[var(--bubble-human-bg)] px-4 py-3 text-[14px] leading-relaxed whitespace-pre-wrap break-words text-[var(--ink-primary)]"
                            : "silver-rim indic-copy rounded-2xl rounded-tr-sm border border-white/[0.1] bg-[#111115] px-4 py-3 text-[14px] leading-relaxed whitespace-pre-wrap break-words text-[var(--ink-primary)]"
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
