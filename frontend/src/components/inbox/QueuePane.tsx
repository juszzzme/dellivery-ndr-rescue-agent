import { Inbox, PanelLeftOpen, Search, X } from "lucide-react";
import { formatElapsedSince } from "@/api/client";
import type { ConversationQueryParams, ConversationSummaryOut } from "@/api/types";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

interface QueuePaneProps {
  items: ConversationSummaryOut[];
  total: number;
  loading: boolean;
  selectedId: string | null;
  filters: ConversationQueryParams;
  awbInput: string;
  showViewsToggle?: boolean;
  onOpenViews?: () => void;
  onAwbInputChange: (next: string) => void;
  onClearFilters: () => void;
  onSelect: (conv: ConversationSummaryOut) => void;
  className?: string;
}

function statusDot(conv: ConversationSummaryOut): string {
  if (conv.status === "resolved") return "bg-[var(--status-emerald)]";
  if (conv.status === "escalated" || conv.status === "rto_confirmed") return "bg-[var(--status-red)]";
  if (conv.status === "opted_out") return "bg-[var(--ink-low)]";
  return "bg-[var(--status-emerald)] shadow-[0_0_6px_rgba(52,211,153,0.45)]";
}

function humanReason(code: string): string {
  const s = code.replace(/_/g, " ").toLowerCase();
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

function activeViewLabel(filters: ConversationQueryParams): string {
  if (filters.owner === "human") return "Human Takeover";
  if (filters.status === "open") return "All Open";
  if (filters.status === "escalated") return "Escalated";
  if (filters.status === "opted_out") return "Opted Out";
  if (filters.status === "resolved") return "Resolved";
  return "All Threads";
}

export function QueuePane({
  items,
  total,
  loading,
  selectedId,
  filters,
  awbInput,
  showViewsToggle = false,
  onOpenViews,
  onAwbInputChange,
  onClearFilters,
  onSelect,
  className,
}: QueuePaneProps) {
  const hasFilters = Boolean(filters.status || filters.owner || filters.brand || awbInput);

  return (
    <section
      aria-label="Conversation queue"
      className={cn(
        "flex h-full w-full shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[#060608] md:w-[272px] xl:w-[288px]",
        className,
      )}
    >
      {/* Top Bar: Active View Label + Optional Views Toggle + Search */}
      <div className="shrink-0 space-y-2.5 border-b border-[var(--border-hairline)] p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            {onOpenViews && (
              <button
                type="button"
                onClick={onOpenViews}
                aria-label="Open inbox views"
                className={cn(
                  "inline-flex h-7 shrink-0 cursor-pointer items-center gap-1 rounded-md border border-[var(--border-hairline)] bg-white/[0.04] px-2 text-[12px] font-medium text-[var(--ink-secondary)] transition-colors hover:bg-white/[0.08] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  !showViewsToggle && "xl:hidden",
                )}
              >
                <PanelLeftOpen className="size-3.5" aria-hidden="true" />
                <span>Views</span>
              </button>
            )}
            <div className="flex min-w-0 items-center gap-1.5">
              <span className="truncate text-[13px] font-semibold text-[var(--ink-primary)]">
                {activeViewLabel(filters)}
              </span>
              <span className="font-tech shrink-0 rounded-full bg-white/[0.07] px-1.5 py-0.2 text-[11px] text-[var(--ink-muted)]">
                {total}
              </span>
            </div>
          </div>

          {hasFilters && (
            <button
              type="button"
              onClick={onClearFilters}
              className="shrink-0 cursor-pointer text-[12px] text-[var(--ink-muted)] transition-colors hover:text-white"
            >
              Reset
            </button>
          )}
        </div>

        {filters.brand && (
          <div className="flex items-center gap-1.5 text-[12px] text-[var(--ink-muted)]">
            <span>Brand:</span>
            <span
              translate="no"
              className="rounded-md border border-[var(--border-hairline)] bg-white/[0.05] px-2 py-0.5 text-[var(--ink-primary)]"
            >
              {filters.brand}
            </span>
          </div>
        )}

        {/* Clean AWB Filter */}
        <div className="relative flex items-center">
          <Search
            className="pointer-events-none absolute left-3 size-3.5 text-[var(--ink-low)]"
            aria-hidden="true"
          />
          <input
            type="search"
            name="awb-search"
            aria-label="Filter by AWB"
            spellCheck={false}
            autoComplete="off"
            value={awbInput}
            onChange={(e) => onAwbInputChange(e.target.value)}
            placeholder="Filter by AWB…"
            className="font-tech h-8 w-full rounded-lg border border-[var(--border-hairline)] bg-[#0c0c0e] pr-7 pl-8 text-[13px] text-[var(--ink-primary)] placeholder:font-sans placeholder:text-[var(--ink-low)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          {awbInput && (
            <button
              type="button"
              aria-label="Clear AWB search"
              onClick={() => onAwbInputChange("")}
              className="absolute right-1.5 grid size-5 cursor-pointer place-items-center rounded text-[var(--ink-muted)] hover:text-white"
            >
              <X className="size-3.5" aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      {/* Calm 2-Line Scannable Queue Rows with Unique DiceBear Customer Avatars */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-2">
        {loading && items.length === 0 ? (
          <div className="space-y-2 p-1">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-14 w-full rounded-xl" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2 px-4 py-12 text-center">
            <Inbox className="size-5 text-[var(--ink-muted)]" aria-hidden="true" />
            <p className="text-[14px] font-medium text-[var(--ink-primary)]">No matching threads</p>
            <p className="text-[13px] text-[var(--ink-muted)]">
              Clear filters or click <strong>New NDR</strong> above.
            </p>
          </div>
        ) : (
          <div className="space-y-1" role="listbox" aria-label="NDR conversations">
            {items.map((conv) => {
              const selected = conv.id === selectedId;
              const elapsed = formatElapsedSince(conv.ndr_attempted_at ?? conv.created_at);
              return (
                <button
                  key={conv.id}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onClick={() => onSelect(conv)}
                  className={cn(
                    "flex w-full cursor-pointer items-center gap-2.5 rounded-xl px-2.5 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    selected
                      ? "silver-rim bg-white/[0.08] ring-1 ring-white/15"
                      : "hover:bg-white/[0.04]",
                  )}
                >
                  <OpsAvatar
                    role="customer"
                    seed={`${conv.awb}-${conv.id}`}
                    alt={conv.customer_first_name}
                    size="md"
                  />

                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-1.5">
                        <span className="truncate text-[13.5px] font-medium text-[var(--ink-primary)]">
                          {conv.customer_first_name}
                        </span>
                        <span
                          aria-label={conv.status.replace(/_/g, " ")}
                          title={conv.status.replace(/_/g, " ")}
                          className={`size-2 shrink-0 rounded-full ${statusDot(conv)}`}
                        />
                        {conv.owner === "human" && (
                          <span className="rounded bg-[var(--status-amber-bg)] px-1.5 py-0.2 text-[10px] font-medium text-[var(--status-amber)]">
                            Ops
                          </span>
                        )}
                      </div>
                      <span className="font-tech shrink-0 text-[11px] text-[var(--ink-low)]">
                        {elapsed}
                      </span>
                    </div>

                    <div className="mt-0.5 flex items-center justify-between gap-2 text-[12px] text-[var(--ink-muted)]">
                      <span className="truncate">{humanReason(conv.reason_code)}</span>
                      <span translate="no" className="font-tech shrink-0 text-[11px] text-[var(--ink-low)]">
                        {conv.awb}
                      </span>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
