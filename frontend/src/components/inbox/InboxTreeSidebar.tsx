import { useState } from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Headphones,
  Inbox,
  Layers,
  PanelLeftClose,
  Tag,
} from "lucide-react";
import type { BrandConfigOut, ConversationQueryParams } from "@/api/types";
import { InboxSettingsFooter } from "@/components/inbox/InboxSettingsFooter";
import { useOps } from "@/context/OpsContext";
import { cn } from "@/lib/utils";

interface InboxTreeSidebarProps {
  filters: ConversationQueryParams;
  brands: BrandConfigOut[];
  onPatchFilters: (patch: Partial<ConversationQueryParams>, replaceAll?: boolean) => void;
  onCollapse?: () => void;
  onItemSelected?: () => void;
  className?: string;
}

export function InboxTreeSidebar({
  filters,
  brands,
  onPatchFilters,
  onCollapse,
  onItemSelected,
  className,
}: InboxTreeSidebarProps) {
  const { metrics } = useOps();
  const [viewsOpen, setViewsOpen] = useState(true);
  const [brandsOpen, setBrandsOpen] = useState(true);

  const brandNames = Array.from(
    new Set(["Wakefit", ...brands.map((b) => b.brand_name).filter((n) => n !== "default")]),
  );

  const viewItems = [
    {
      id: "all",
      label: "All Threads",
      icon: Layers,
      active: !filters.status && !filters.owner,
      count: undefined as number | undefined,
      apply: () => onPatchFilters({ status: undefined, owner: undefined }),
    },
    {
      id: "open",
      label: "All Open",
      icon: Inbox,
      active: filters.status === "open" && !filters.owner,
      count: metrics?.open_count,
      apply: () => onPatchFilters({ status: "open", owner: undefined }),
    },
    {
      id: "human",
      label: "Human Takeover",
      icon: Headphones,
      active: filters.owner === "human",
      count: undefined,
      apply: () => onPatchFilters({ owner: "human", status: undefined }),
    },
    {
      id: "escalated",
      label: "Escalated",
      icon: AlertTriangle,
      active: filters.status === "escalated" && !filters.owner,
      count: metrics?.escalated_count,
      apply: () => onPatchFilters({ status: "escalated", owner: undefined }),
    },
    {
      id: "opted_out",
      label: "Opted Out",
      icon: Ban,
      active: filters.status === "opted_out" && !filters.owner,
      count: undefined,
      apply: () => onPatchFilters({ status: "opted_out", owner: undefined }),
    },
    {
      id: "resolved",
      label: "Resolved",
      icon: CheckCircle2,
      active: filters.status === "resolved" && !filters.owner,
      count: metrics?.rescued_count,
      apply: () => onPatchFilters({ status: "resolved", owner: undefined }),
    },
  ];

  const handleSelect = (fn: () => void) => {
    fn();
    onItemSelected?.();
  };

  return (
    <aside
      aria-label="Inbox views sidebar"
      className={cn(
        "flex h-full w-[212px] shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[#040406]",
        className,
      )}
    >
      <div className="flex h-12 shrink-0 items-center justify-between border-b border-[var(--border-hairline)] px-3">
        <span className="text-[12px] font-semibold tracking-wide text-[var(--ink-secondary)]">
          Inbox Views
        </span>
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            aria-label="Collapse inbox views sidebar"
            className="grid size-7 cursor-pointer place-items-center rounded-md text-[var(--ink-muted)] transition-colors hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <PanelLeftClose className="size-4" aria-hidden="true" />
          </button>
        )}
      </div>

      {/* Collapsible Tree: Status Queues & Brands (No Top-Bar Duplicates, No Languages) */}
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-2 py-3">
        <div>
          <button
            type="button"
            onClick={() => setViewsOpen((v) => !v)}
            aria-expanded={viewsOpen}
            className="flex w-full cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-medium uppercase tracking-wider text-[var(--ink-low)] hover:text-[var(--ink-secondary)]"
          >
            {viewsOpen ? (
              <ChevronDown className="size-3" aria-hidden="true" />
            ) : (
              <ChevronRight className="size-3" aria-hidden="true" />
            )}
            <span>Queues</span>
          </button>

          {viewsOpen && (
            <ul className="mt-1 space-y-0.5 pl-1">
              {viewItems.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => handleSelect(item.apply)}
                      aria-current={item.active ? "true" : undefined}
                      className={cn(
                        "flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        item.active
                          ? "silver-rim bg-white/[0.09] font-medium text-white"
                          : "text-[var(--ink-muted)] hover:bg-white/[0.04] hover:text-[var(--ink-primary)]",
                      )}
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <Icon className="size-3.5 shrink-0 opacity-80" aria-hidden="true" />
                        <span className="truncate">{item.label}</span>
                      </span>
                      {item.count !== undefined && item.count > 0 && (
                        <span className="font-tech shrink-0 text-[11px] text-[var(--ink-low)]">
                          {item.count}
                        </span>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div>
          <button
            type="button"
            onClick={() => setBrandsOpen((v) => !v)}
            aria-expanded={brandsOpen}
            className="flex w-full cursor-pointer items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-medium uppercase tracking-wider text-[var(--ink-low)] hover:text-[var(--ink-secondary)]"
          >
            {brandsOpen ? (
              <ChevronDown className="size-3" aria-hidden="true" />
            ) : (
              <ChevronRight className="size-3" aria-hidden="true" />
            )}
            <span>Brands</span>
          </button>

          {brandsOpen && (
            <ul className="mt-1 space-y-0.5 pl-1">
              <li>
                <button
                  type="button"
                  onClick={() => handleSelect(() => onPatchFilters({ brand: undefined }))}
                  className={cn(
                    "flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    !filters.brand
                      ? "silver-rim bg-white/[0.09] font-medium text-white"
                      : "text-[var(--ink-muted)] hover:bg-white/[0.04] hover:text-[var(--ink-primary)]",
                  )}
                >
                  <Tag className="size-3.5 shrink-0 opacity-75" aria-hidden="true" />
                  <span className="truncate">All Brands</span>
                </button>
              </li>
              {brandNames.map((b) => {
                const active = filters.brand === b;
                return (
                  <li key={b}>
                    <button
                      type="button"
                      onClick={() =>
                        handleSelect(() => onPatchFilters({ brand: active ? undefined : b }))
                      }
                      className={cn(
                        "flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        active
                          ? "silver-rim bg-white/[0.09] font-medium text-white"
                          : "text-[var(--ink-muted)] hover:bg-white/[0.04] hover:text-[var(--ink-primary)]",
                      )}
                    >
                      <span
                        aria-hidden="true"
                        className="size-1.5 shrink-0 rounded-full bg-white/35"
                      />
                      <span translate="no" className="truncate">
                        {b}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>

      <InboxSettingsFooter />
    </aside>
  );
}
