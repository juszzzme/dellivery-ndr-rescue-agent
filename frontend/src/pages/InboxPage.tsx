import { useCallback, useEffect, useState } from "react";
import type { ConversationSummaryOut } from "@/api/types";
import { ChatPane } from "@/components/inbox/ChatPane";
import { InboxTreeSidebar } from "@/components/inbox/InboxTreeSidebar";
import { InspectorPane } from "@/components/inbox/InspectorPane";
import { QueuePane } from "@/components/inbox/QueuePane";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useOps } from "@/context/OpsContext";
import { useInboxQueueState } from "@/hooks/useInboxQueueState";
import { useInboxThread } from "@/hooks/useInboxThread";

type MobilePane = "queue" | "chat" | "details";

export function InboxPage() {
  const { includeEval, refreshMetrics } = useOps();

  const [treeOpenDesktop, setTreeOpenDesktop] = useState(true);
  const [treeSheetOpen, setTreeSheetOpen] = useState(false);
  const [inspectorOpenDesktop, setInspectorOpenDesktop] = useState(false);
  const [inspectorSheetOpen, setInspectorSheetOpen] = useState(false);
  const [isXlViewport, setIsXlViewport] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1280 : true,
  );
  const [mobilePane, setMobilePane] = useState<MobilePane>("chat");

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1280px)");
    const sync = () => setIsXlViewport(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  const focusChatMobile = useCallback(() => setMobilePane("chat"), []);
  const queue = useInboxQueueState(includeEval, focusChatMobile);
  const thread = useInboxThread(queue.selectedId);

  const handleConversationPatched = useCallback(
    (updated: ConversationSummaryOut) => {
      thread.patchConversation(updated);
      queue.setQueueItems((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      refreshMetrics();
    },
    [thread, queue, refreshMetrics],
  );

  const handleRefreshAll = useCallback(() => {
    thread.refreshNow();
    queue.refreshQueue();
    refreshMetrics();
  }, [thread, queue, refreshMetrics]);

  const handleOverrideCommitted = useCallback(
    (updated: ConversationSummaryOut) => {
      handleConversationPatched(updated);
      handleRefreshAll();
    },
    [handleConversationPatched, handleRefreshAll],
  );

  const handleOpenViews = () => {
    if (window.innerWidth >= 1280) setTreeOpenDesktop(true);
    else setTreeSheetOpen(true);
  };

  const handleToggleInspector = () => {
    if (window.innerWidth < 768) {
      setMobilePane((p) => (p === "details" ? "chat" : "details"));
    } else if (window.innerWidth >= 1280) {
      setInspectorOpenDesktop((v) => !v);
    } else {
      setInspectorSheetOpen((v) => !v);
    }
  };

  return (
    <div className="flex h-full w-full flex-col overflow-hidden bg-black">
      {/* Mobile 3-Pane Switcher (<768px) */}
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

      {/* Balanced 4-Panel Desktop Workspace: Tree | Queue | Chat | Details */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {treeOpenDesktop && (
          <div className="hidden h-full xl:block">
            <InboxTreeSidebar
              filters={queue.filters}
              brands={queue.brands}
              onPatchFilters={queue.patchFilters}
              onCollapse={() => setTreeOpenDesktop(false)}
            />
          </div>
        )}

        <div
          className={
            mobilePane === "queue" ? "flex h-full w-full md:w-auto" : "hidden h-full md:flex"
          }
        >
          <QueuePane
            items={queue.queueItems}
            total={queue.queueTotal}
            loading={queue.queueLoading}
            selectedId={queue.selectedId}
            filters={queue.filters}
            awbInput={queue.awbInput}
            showViewsToggle={!treeOpenDesktop}
            onOpenViews={handleOpenViews}
            onAwbInputChange={queue.setAwbInput}
            onClearFilters={queue.clearFilters}
            onSelect={(conv) => {
              queue.setSelectedId(conv.id);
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
            inspectorOpen={isXlViewport ? inspectorOpenDesktop : inspectorSheetOpen}
            onToggleInspector={handleToggleInspector}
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
          <div className="hidden h-full xl:block">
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

      {/* Left Inbox Views Drawer (<1280px) */}
      <Sheet open={treeSheetOpen} onOpenChange={setTreeSheetOpen}>
        <SheetContent side="left" className="w-[248px] max-w-[85vw] p-0" showCloseButton={false}>
          <SheetTitle className="sr-only">Inbox views</SheetTitle>
          <SheetDescription className="sr-only">Filter threads by queue or brand</SheetDescription>
          <InboxTreeSidebar
            filters={queue.filters}
            brands={queue.brands}
            onPatchFilters={queue.patchFilters}
            onCollapse={() => setTreeSheetOpen(false)}
            onItemSelected={() => setTreeSheetOpen(false)}
            className="w-full border-r-0"
          />
        </SheetContent>
      </Sheet>

      {/* Right Shipment Details Drawer (768px–1279px) */}
      <Sheet open={inspectorSheetOpen} onOpenChange={setInspectorSheetOpen}>
        <SheetContent side="right" className="w-[336px] max-w-[92vw] p-0" showCloseButton={false}>
          <SheetTitle className="sr-only">Shipment details</SheetTitle>
          <SheetDescription className="sr-only">
            Inspect shipment summary, manual actions, and parcel timeline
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
