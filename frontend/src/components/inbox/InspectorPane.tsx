import { useState } from "react";
import { ChevronDown, ChevronRight, Code2, History, X } from "lucide-react";
import type { ConversationSummaryOut, OverrideAction, ShipmentEventOut } from "@/api/types";
import { CopyButton } from "@/components/copy-button";
import { EventTimeline } from "@/components/inbox/EventTimeline";
import { InspectorSummaryCards } from "@/components/inbox/InspectorSummaryCards";
import { ManualOverrideDialog } from "@/components/inbox/ManualOverrideDialog";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

interface InspectorPaneProps {
  conversation: ConversationSummaryOut | null;
  pendingAction: Record<string, unknown>;
  events: ShipmentEventOut[];
  onClose?: () => void;
  onOverrideCommitted: (updated: ConversationSummaryOut) => void;
  className?: string;
}

type InspectorView = "all" | "timeline";

export function InspectorPane({
  conversation,
  pendingAction,
  events,
  onClose,
  onOverrideCommitted,
  className,
}: InspectorPaneProps) {
  const [view, setView] = useState<InspectorView>("all");
  const [jsonOpen, setJsonOpen] = useState(false);
  const [overrideAction, setOverrideAction] = useState<OverrideAction | null>(null);

  if (!conversation) {
    return (
      <aside
        aria-label="Shipment details"
        className={cn(
          "flex h-full w-[316px] shrink-0 flex-col border-l border-[var(--border-hairline)] bg-[#060608] p-5 text-[13px] text-[var(--ink-muted)]",
          className,
        )}
      >
        <p className="mt-8 text-center">Select a thread to view shipment details.</p>
      </aside>
    );
  }

  const hasPending = Object.keys(pendingAction).length > 0;
  const pendingJson = JSON.stringify(pendingAction, null, 2);

  return (
    <aside
      aria-label="Shipment details and timeline"
      className={cn(
        "flex h-full w-[316px] shrink-0 flex-col border-l border-[var(--border-hairline)] bg-[#060608]",
        className,
      )}
    >
      {/* Unified Header: All Details (with Timeline inline) | Timeline focus toggle */}
      <div className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-[var(--border-hairline)] px-3">
        <div className="flex items-center gap-1 rounded-lg bg-white/[0.04] p-0.5">
          <button
            type="button"
            onClick={() => setView("all")}
            className={cn(
              "cursor-pointer rounded-md px-2.5 py-1 text-[12px] font-medium transition-colors",
              view === "all"
                ? "silver-rim bg-white/[0.1] text-white"
                : "text-[var(--ink-muted)] hover:text-white",
            )}
          >
            All
          </button>
          <button
            type="button"
            onClick={() => setView("timeline")}
            className={cn(
              "inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-[12px] font-medium transition-colors",
              view === "timeline"
                ? "silver-rim bg-white/[0.1] text-white"
                : "text-[var(--ink-muted)] hover:text-white",
            )}
          >
            <span>Timeline</span>
            <span className="font-tech text-[11px] opacity-75">{events.length}</span>
          </button>
        </div>

        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close shipment details"
            className="grid size-8 cursor-pointer place-items-center rounded-lg text-[var(--ink-muted)] hover:bg-white/[0.06] hover:text-white"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Body */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-3.5">
        {view === "timeline" ? (
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <p className="text-[12px] font-medium text-[var(--ink-muted)]">
                Parcel milestones for{" "}
                <span translate="no" className="font-tech text-[var(--ink-primary)]">
                  {conversation.awb}
                </span>
              </p>
              <span className="font-tech text-[11px] text-[var(--ink-low)]">
                {events.length} events
              </span>
            </div>
            <EventTimeline events={events} />
          </div>
        ) : (
          <div className="space-y-4">
            <InspectorSummaryCards
              conversation={conversation}
              onSelectOverride={setOverrideAction}
            />

            {/* Parcel History Timeline — Directly Visible Inline */}
            <section
              aria-label="Parcel history timeline"
              className="rounded-xl border border-[var(--border-hairline)] bg-[#0c0c10] p-3"
            >
              <div className="mb-2.5 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <History className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                  <h3 className="text-[12.5px] font-semibold text-[var(--ink-primary)]">
                    Parcel History
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setView("timeline")}
                  className="font-tech cursor-pointer text-[11px] text-[var(--ink-muted)] transition-colors hover:text-white"
                >
                  Focus ({events.length})
                </button>
              </div>
              <EventTimeline events={events} />
            </section>

            {/* Collapsible Pending Action JSON */}
            <Collapsible
              open={jsonOpen}
              onOpenChange={setJsonOpen}
              className="rounded-xl border border-[var(--border-hairline)] bg-[#0c0c10]"
            >
              <CollapsibleTrigger className="flex w-full cursor-pointer items-center justify-between px-3 py-2 text-[12.5px] font-medium text-[var(--ink-secondary)] hover:bg-white/[0.04]">
                <span className="flex items-center gap-2">
                  <Code2 className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                  <span>Pending action JSON</span>
                  {hasPending && (
                    <span
                      className="size-1.5 rounded-full bg-[var(--status-amber)]"
                      aria-hidden="true"
                    />
                  )}
                </span>
                {jsonOpen ? (
                  <ChevronDown className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                ) : (
                  <ChevronRight className="size-3.5 text-[var(--ink-muted)]" aria-hidden="true" />
                )}
              </CollapsibleTrigger>
              <CollapsibleContent className="border-t border-[var(--border-hairline)] p-3">
                <div className="mb-1 flex justify-end">
                  <CopyButton text={pendingJson} label="Copy JSON" variant="ghost" size="xs" />
                </div>
                <pre
                  translate="no"
                  className="font-tech max-h-40 overflow-auto text-[12px] leading-relaxed text-[var(--ink-secondary)]"
                >
                  {pendingJson}
                </pre>
              </CollapsibleContent>
            </Collapsible>
          </div>
        )}
      </div>

      <ManualOverrideDialog
        conversation={conversation}
        action={overrideAction}
        onClose={() => setOverrideAction(null)}
        onCommitted={onOverrideCommitted}
      />
    </aside>
  );
}
