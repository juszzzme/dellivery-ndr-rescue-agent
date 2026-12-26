import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/api/client";
import type {
  ConversationSummaryOut,
  MessageOut,
  ShipmentEventOut,
} from "@/api/types";
import { useSmartPoll } from "@/hooks/useSmartPoll";

export interface InboxThreadState {
  conversation: ConversationSummaryOut | null;
  pendingAction: Record<string, unknown>;
  addressMeta: Record<string, unknown>;
  messages: MessageOut[];
  events: ShipmentEventOut[];
  loading: boolean;
  error: string | null;
  refreshNow: () => void;
  patchConversation: (next: ConversationSummaryOut) => void;
}

/**
 * Incremental `?since_id=` conversation loader with:
 * - `Map<number, MessageOut>` deduplication (0 duplicate bubbles on overlapping POST + poll)
 * - `activeIdRef` guard (prevents stale responses from bleeding into a newly clicked thread)
 * - `useSmartPoll` (`2.5s` visible-only polling, paused strictly on `document.hidden`)
 */
export function useInboxThread(conversationId: string | null): InboxThreadState {
  const [conversation, setConversation] = useState<ConversationSummaryOut | null>(null);
  const [pendingAction, setPendingAction] = useState<Record<string, unknown>>({});
  const [addressMeta, setAddressMeta] = useState<Record<string, unknown>>({});
  const [messages, setMessages] = useState<MessageOut[]>([]);
  const [events, setEvents] = useState<ShipmentEventOut[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const activeIdRef = useRef<string | null>(conversationId);
  const messageMapRef = useRef<Map<number, MessageOut>>(new Map());
  const lastMsgIdRef = useRef<number>(0);

  // Reset thread state cleanly whenever the selected conversation changes
  useEffect(() => {
    activeIdRef.current = conversationId;
    messageMapRef.current = new Map();
    lastMsgIdRef.current = 0;
    setMessages([]);
    setEvents([]);
    setPendingAction({});
    setAddressMeta({});
    setError(null);
    if (!conversationId) {
      setConversation(null);
      setLoading(false);
    } else {
      setLoading(true);
    }
  }, [conversationId]);

  const fetchIncremental = useCallback(
    async (signal: AbortSignal) => {
      const targetId = conversationId;
      if (!targetId) return;

      try {
        const detail = await api.getConversation(targetId, lastMsgIdRef.current, signal);
        // Guard against fast queue switching mid-flight
        if (activeIdRef.current !== targetId) return;

        setConversation(detail.conversation);
        setPendingAction(detail.pending_action ?? {});
        setAddressMeta(detail.address_meta ?? {});
        setEvents(detail.events ?? []);
        setError(null);

        if (detail.messages.length > 0) {
          const map = messageMapRef.current;
          let maxId = lastMsgIdRef.current;
          for (const msg of detail.messages) {
            map.set(msg.id, msg);
            if (msg.id > maxId) maxId = msg.id;
          }
          lastMsgIdRef.current = maxId;
          const sorted = Array.from(map.values()).sort((a, b) => a.id - b.id);
          setMessages(sorted);
        }
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (activeIdRef.current !== targetId) return;
        setError(err instanceof Error ? err.message : "Failed to load conversation.");
      } finally {
        if (activeIdRef.current === targetId) {
          setLoading(false);
        }
      }
    },
    [conversationId],
  );

  const { refreshNow } = useSmartPoll(fetchIncremental, [conversationId], {
    intervalMs: 2500,
    enabled: Boolean(conversationId),
  });

  const patchConversation = useCallback((next: ConversationSummaryOut) => {
    setConversation((prev) => (prev && prev.id === next.id ? next : prev));
  }, []);

  return {
    conversation,
    pendingAction,
    addressMeta,
    messages,
    events,
    loading,
    error,
    refreshNow,
    patchConversation,
  };
}
