import { Inbox, Search, SlidersHorizontal, X } from "lucide-react";
import { formatElapsedSince } from "@/api/client";
import type { BrandConfigOut, ConversationQueryParams, ConversationSummaryOut } from "@/api/types";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

interface QueuePaneProps {
  items: ConversationSummaryOut[];
  total: number;
  loading: boolean;
  selectedId: string | null;
  filters: ConversationQueryParams;
  brands: BrandConfigOut[];
  awbInput: string;
  onPatchFilters: (patch: Partial<ConversationQueryParams>, replaceAll?: boolean) => void;
  onAwbInputChange: (next: string) => void;
  onClearFilters: () => void;
  onSelect: (conv: ConversationSummaryOut) => void;
  className?: string;
}

function statusDot(conv: ConversationSummaryOut): string {
  if (conv.status === "resolved") return "bg-[var(--status-emerald)]";
  if (conv.status === "escalated" || conv.status === "rto_confirmed") return "bg-[var(--status-red)]";
  if (conv.status === "opted_out") return "bg-[var(--ink-low)]";
  return "bg-gradient-to-br from-[#bbf7d0] via-[#4ade80] to-[#10b981] shadow-[0_0_8px_rgba(74,222,128,0.4)]";
}

function humanReason(code: string): string {
  const s = code.replace(/_/g, " ").toLowerCase();
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

export function QueuePane({
  items,
  total,
  loading,
  selectedId,
  filters,
  brands,
  awbInput,
  onPatchFilters,
  onAwbInputChange,
  onClearFilters,
  onSelect,
  className,
}: QueuePaneProps) {
  const brandNames = Array.from(
    new Set(["Wakefit", ...brands.map((b) => b.brand_name).filter((n) => n !== "default")]),
  );
  const extraFilterCount =
    (filters.brand ? 1 : 0) + (filters.language ? 1 : 0) + (filters.reason_code ? 1 : 0);

  const quickTabs = [
    { id: "all", label: "All", active: !filters.status && !filters.owner, apply: () => onPatchFilters({ status: undefined, owner: undefined }) },
    { id: "open", label: "Open", active: filters.status === "open" && !filters.owner, apply: () => onPatchFilters({ status: "open", owner: undefined }) },
    { id: "human", label: "Human", active: filters.owner === "human", apply: () => onPatchFilters({ owner: "human", status: undefined }) },
    { id: "resolved", label: "Rescued", active: filters.status === "resolved", apply: () => onPatchFilters({ status: "resolved", owner: undefined }) },
  ];

  return (
    <section
      aria-label="Conversation queue"
      className={cn(
        "flex h-full w-full shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[#060608] md:w-[308px]",
        className,
      )}
    >
      {/* Top Controls: Compact Status Pills + Small Filter Popover */}
      <div className="shrink-0 space-y-2.5 border-b border-[var(--border-hairline)] p-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1 rounded-lg bg-white/[0.04] p-0.5">
            {quickTabs.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={t.apply}
                className={cn(
                  "cursor-pointer rounded-md px-2.5 py-1 text-[12px] font-medium transition-colors",
                  t.active
                    ? "silver-rim bg-white/[0.1] text-white"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]",
                )}
              >
                {t.label}
              </button>
            ))}
          </div>

          <Popover>
            <PopoverTrigger asChild>
              <button
                type="button"
                aria-label="More filters"
                className={cn(
                  "relative grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg border border-[var(--border-hairline)] bg-white/[0.03] text-[var(--ink-muted)] transition-colors hover:bg-white/[0.07] hover:text-white",
                  extraFilterCount > 0 && "border-white/25 text-white",
                )}
              >
                <SlidersHorizontal className="size-3.5" aria-hidden="true" />
                {extraFilterCount > 0 && (
                  <span className="font-tech absolute -top-1 -right-1 grid size-4 place-items-center rounded-full bg-white/90 text-[11px] font-semibold text-black">
                    {extraFilterCount}
                  </span>
                )}
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-64 space-y-3 p-3.5">
              <div className="flex items-center justify-between">
                <span className="text-[13px] font-semibold text-[var(--ink-primary)]">
                  Filter queue ({total})
                </span>
                {(extraFilterCount > 0 || filters.status || filters.owner || awbInput) && (
                  <button
                    type="button"
                    onClick={onClearFilters}
                    className="cursor-pointer text-[12px] text-[var(--ink-muted)] hover:text-white"
                  >
                    Reset all
                  </button>
                )}
              </div>

              <div className="space-y-2.5 text-[13px]">
                <label className="block space-y-1">
                  <span className="text-[12px] text-[var(--ink-muted)]">Brand</span>
                  <select
                    value={filters.brand ?? ""}
                    onChange={(e) => onPatchFilters({ brand: e.target.value || undefined })}
                    className="h-8 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[13px]"
                  >
                    <option value="">All brands</option>
                    {brandNames.map((b) => (
                      <option key={b} value={b}>
                        {b}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-[12px] text-[var(--ink-muted)]">Language</span>
                  <select
                    value={filters.language ?? ""}
                    onChange={(e) => onPatchFilters({ language: e.target.value || undefined })}
                    className="h-8 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[13px]"
                  >
                    <option value="">All languages</option>
                    <option value="en">English</option>
                    <option value="hinglish">Hinglish</option>
                    <option value="hi">Hindi</option>
                    <option value="ta">Tamil</option>
                  </select>
                </label>

                <label className="block space-y-1">
                  <span className="text-[12px] text-[var(--ink-muted)]">Status</span>
                  <select
                    value={filters.status ?? ""}
                    onChange={(e) =>
                      onPatchFilters({ status: e.target.value || undefined, owner: undefined })
                    }
                    className="h-8 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-2.5 text-[13px]"
                  >
                    <option value="">Any status</option>
                    <option value="open">Open</option>
                    <option value="escalated">Escalated</option>
                    <option value="opted_out">Opted out</option>
                    <option value="resolved">Rescued</option>
                    <option value="rto_confirmed">RTO</option>
                  </select>
                </label>
              </div>
            </PopoverContent>
          </Popover>
        </div>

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
            placeholder="Filter AWB…"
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

      {/* Calm 2-Line Scannable Queue Rows */}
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
                    "flex w-full cursor-pointer items-center gap-3 rounded-xl px-3 py-3 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    selected
                      ? "silver-rim bg-white/[0.08] ring-1 ring-white/15"
                      : "hover:bg-white/[0.04]",
                  )}
                >
                  <Avatar className="size-8 shrink-0">
                    <AvatarFallback className="border border-[var(--border-hairline)] bg-[#141418] text-[12px] font-semibold text-[var(--ink-secondary)]">
                      {conv.customer_first_name.slice(0, 1).toUpperCase()}
                    </AvatarFallback>
                  </Avatar>

                  <div className="min-w-0 flex-1">
                    {/* Line 1: Buyer + Status Dot + Time */}
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <span className="truncate text-[14px] font-medium text-[var(--ink-primary)]">
                          {conv.customer_first_name}
                        </span>
                        <span
                          aria-label={conv.status.replace(/_/g, " ")}
                          title={conv.status.replace(/_/g, " ")}
                          className={`size-2 shrink-0 rounded-full ${statusDot(conv)}`}
                        />
                      </div>
                      <span className="font-tech shrink-0 text-[12px] text-[var(--ink-low)]">
                        {elapsed}
                      </span>
                    </div>

                    {/* Line 2: Plain Reason + Monospace AWB */}
                    <div className="mt-0.5 flex items-center justify-between gap-2 text-[12px] text-[var(--ink-muted)]">
                      <span className="truncate">{humanReason(conv.reason_code)}</span>
                      <span translate="no" className="font-tech shrink-0 text-[var(--ink-low)]">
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
