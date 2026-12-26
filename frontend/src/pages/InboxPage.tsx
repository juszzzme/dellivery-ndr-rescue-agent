import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "@/api/client";
import type {
  BrandConfigOut,
  ConversationQueryParams,
  ConversationSummaryOut,
} from "@/api/types";
import { ChatPane } from "@/components/inbox/ChatPane";
import { InspectorPane } from "@/components/inbox/InspectorPane";
import { QueuePane } from "@/components/inbox/QueuePane";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useOps } from "@/context/OpsContext";
import { useInboxThread } from "@/hooks/useInboxThread";
import { useSmartPoll } from "@/hooks/useSmartPoll";

type MobilePane = "queue" | "chat" | "details";

export function InboxPage() {
  const { includeEval, refreshMetrics } = useOps();
  const [searchParams, setSearchParams] = useSearchParams();

  // Calm 3-Panel Desktop Layout (Queue | Chat | Details), plus Sheet drawer on narrow windows
  const [inspectorOpenDesktop, setInspectorOpenDesktop] = useState(true);
  const [inspectorSheetOpen, setInspectorSheetOpen] = useState(false);
  const [mobilePane, setMobilePane] = useState<MobilePane>("chat");

  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [queueItems, setQueueItems] = useState<ConversationSummaryOut[]>([]);
  const [queueTotal, setQueueTotal] = useState(0);
  const [queueLoading, setQueueLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [awbInput, setAwbInput] = useState(() => searchParams.get("awb") ?? "");

  useEffect(() => {
    setAwbInput(searchParams.get("awb") ?? "");
  }, [searchParams]);

  useEffect(() => {
    const current = searchParams.get("awb") ?? "";
    if (awbInput === current) return;
    const timer = window.setTimeout(() => {
      const next = new URLSearchParams(searchParams);
      if (awbInput.trim()) next.set("awb", awbInput.trim());
      else next.delete("awb");
      setSearchParams(next, { replace: true });
    }, 250);
    return () => window.clearTimeout(timer);
  }, [awbInput, searchParams, setSearchParams]);

  const filters = useMemo<ConversationQueryParams>(
    () => ({
      status: searchParams.get("status") ?? undefined,
      owner: searchParams.get("owner") ?? undefined,
      brand: searchParams.get("brand") ?? undefined,
      language: searchParams.get("language") ?? undefined,
      reason_code: searchParams.get("reason_code") ?? undefined,
      awb: searchParams.get("awb") ?? undefined,
      include_eval: includeEval,
      limit: 50,
    }),
    [searchParams, includeEval],
  );

  useEffect(() => {
    const controller = new AbortController();
    api
      .listBrands(controller.signal)
      .then((list) => setBrands(list))
      .catch(() => setBrands([]));
    return () => controller.abort();
  }, []);

  const loadQueue = useCallback(
    async (signal: AbortSignal) => {
      try {
        const res = await api.listConversations(filters, signal);
        setQueueItems(res.items);
        setQueueTotal(res.total);

        setSelectedId((prev) => {
          const requestedAwb = filters.awb?.toLowerCase();
          if (requestedAwb) {
            const match = res.items.find((c) => c.awb.toLowerCase() === requestedAwb);
            if (match) return match.id;
          }
          if (prev && res.items.some((c) => c.id === prev)) return prev;
          return res.items[0]?.id ?? null;
        });
      } finally {
        setQueueLoading(false);
      }
    },
    [filters],
  );

  const { refreshNow: refreshQueue } = useSmartPoll(
    loadQueue,
    [
      filters.status,
      filters.owner,
      filters.brand,
      filters.language,
      filters.reason_code,
      filters.awb,
      includeEval,
    ],
    { intervalMs: 2500, enabled: true },
  );

  const thread = useInboxThread(selectedId);

  const patchFilters = useCallback(
    (patch: Partial<ConversationQueryParams>, replaceAll = false) => {
      const next = replaceAll ? new URLSearchParams() : new URLSearchParams(searchParams);
      const keys: Array<keyof ConversationQueryParams> = [
        "status",
        "owner",
        "brand",
        "language",
        "reason_code",
        "awb",
      ];
      for (const k of keys) {
        if (k in patch) {
          const val = patch[k];
          if (val) next.set(k, String(val));
          else next.delete(k);
        }
      }
      setSearchParams(next);
    },
    [searchParams, setSearchParams],
  );

  const handleClearFilters = useCallback(() => {
    setAwbInput("");
    setSearchParams(new URLSearchParams());
  }, [setSearchParams]);

  const handleConversationPatched = useCallback(
    (updated: ConversationSummaryOut) => {
      thread.patchConversation(updated);
      setQueueItems((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      refreshMetrics();
    },
    [thread, refreshMetrics],
  );

  const handleRefreshAll = useCallback(() => {
    thread.refreshNow();
    refreshQueue();
    refreshMetrics();
  }, [thread, refreshQueue, refreshMetrics]);

  const handleOverrideCommitted = useCallback(
    (updated: ConversationSummaryOut) => {
      handleConversationPatched(updated);
      handleRefreshAll();
    },
    [handleConversationPatched, handleRefreshAll],
  );

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-black">
      {/* Narrow/Mobile 3-Pane Switcher (<768px) */}
      <div className="flex h-11 shrink-0 items-center justify-center border-b border-[var(--border-hairline)] bg-[#060608] px-3 md:hidden">
        <div className="inline-flex rounded-lg bg-white/[0.04] p-0.5">
          {(["queue", "chat", "details"] as const).map((pane) => (
            <button
              key={pane}
              type="button"
              onClick={() => setMobilePane(pane)}
              className={`cursor-pointer rounded-md px-4 py-1 text-[12px] font-medium capitalize transition-colors ${
                mobilePane === pane
                  ? "silver-rim bg-white/[0.1] text-white"
                  : "text-[var(--ink-muted)] hover:text-white"
              }`}
            >
              {pane}
            </button>
          ))}
        </div>
      </div>

      {/* 3-Panel Desktop Workspace: Queue | Conversation | Details */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div
          className={
            mobilePane === "queue" ? "flex h-full w-full md:w-auto" : "hidden h-full md:flex"
          }
        >
          <QueuePane
            items={queueItems}
            total={queueTotal}
            loading={queueLoading}
            selectedId={selectedId}
            filters={filters}
            brands={brands}
            awbInput={awbInput}
            onPatchFilters={patchFilters}
            onAwbInputChange={setAwbInput}
            onClearFilters={handleClearFilters}
            onSelect={(conv) => {
              setSelectedId(conv.id);
              setMobilePane("chat");
            }}
          />
        </div>

        <div
          className={
            mobilePane === "chat" ? "flex min-w-0 flex-1" : "hidden min-w-0 flex-1 md:flex"
          }
        >
          <ChatPane
            conversation={thread.conversation}
            messages={thread.messages}
            loading={thread.loading}
            inspectorOpen={inspectorOpenDesktop}
            onToggleInspector={() =>
              window.innerWidth >= 1120
                ? setInspectorOpenDesktop((v) => !v)
                : setInspectorSheetOpen((v) => !v)
            }
            onConversationPatched={handleConversationPatched}
            onRefreshThread={handleRefreshAll}
          />
        </div>

        {mobilePane === "details" && (
          <div className="flex h-full w-full md:hidden">
            <InspectorPane
              conversation={thread.conversation}
              pendingAction={thread.pendingAction}
              events={thread.events}
              className="w-full border-l-0"
              onOverrideCommitted={handleOverrideCommitted}
            />
          </div>
        )}

        {inspectorOpenDesktop && (
          <div className="hidden h-full min-[1120px]:block">
            <InspectorPane
              conversation={thread.conversation}
              pendingAction={thread.pendingAction}
              events={thread.events}
              onClose={() => setInspectorOpenDesktop(false)}
              onOverrideCommitted={handleOverrideCommitted}
            />
          </div>
        )}
      </div>

      {/* Slide-over Details Drawer for medium/minimized windows (768px–1119px) */}
      <Sheet open={inspectorSheetOpen} onOpenChange={setInspectorSheetOpen}>
        <SheetContent side="right" className="w-[340px] max-w-[92vw] p-0" showCloseButton={false}>
          <SheetTitle className="sr-only">Shipment details</SheetTitle>
          <SheetDescription className="sr-only">
            Inspect shipment summary, manual actions, and timeline
          </SheetDescription>
          <InspectorPane
            conversation={thread.conversation}
            pendingAction={thread.pendingAction}
            events={thread.events}
            onClose={() => setInspectorSheetOpen(false)}
            className="w-full border-l-0"
            onOverrideCommitted={handleOverrideCommitted}
          />
        </SheetContent>
      </Sheet>
    </div>
  );
}
