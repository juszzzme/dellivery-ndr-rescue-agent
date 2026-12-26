import { Search, X } from "lucide-react";
import { SegmentedControl } from "@/components/segmented-control";

export type FunnelTab = "required" | "requested" | "closed";

interface NdrFiltersBarProps {
  tab: FunnelTab;
  counts: { required: number; requested: number; closed: number };
  awbQuery: string;
  reasonFilter: string;
  brandFilter: string;
  langFilter: string;
  ownerFilter: string;
  brandNames: string[];
  hasFilters: boolean;
  onSetParam: (key: string, value: string) => void;
  onClearFilters: () => void;
}

export function NdrFiltersBar({
  tab,
  counts,
  awbQuery,
  reasonFilter,
  brandFilter,
  langFilter,
  ownerFilter,
  brandNames,
  hasFilters,
  onSetParam,
  onClearFilters,
}: NdrFiltersBarProps) {
  return (
    <div className="silver-rim space-y-3 rounded-xl border border-[var(--border-hairline)] bg-[#0a0a0d] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl
          label="Shipments status filter"
          radius="rounded"
          size="sm"
          value={tab}
          onValueChange={(v) => onSetParam("tab", v)}
          options={[
            { value: "required", label: `Action required (${counts.required})` },
            { value: "requested", label: `Rescued (${counts.requested})` },
            { value: "closed", label: `RTO / Opted out (${counts.closed})` },
          ]}
        />

        {hasFilters && (
          <button
            type="button"
            onClick={onClearFilters}
            className="inline-flex cursor-pointer items-center gap-1 text-[13px] font-medium text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
          >
            <X className="size-3.5" aria-hidden="true" />
            <span>Clear filters</span>
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-[var(--ink-muted)]"
            aria-hidden="true"
          />
          <input
            type="search"
            name="ndr-awb-search"
            aria-label="Search shipments by AWB"
            spellCheck={false}
            autoComplete="off"
            value={awbQuery}
            onChange={(e) => onSetParam("awb", e.target.value)}
            placeholder="Search AWB (e.g. DLV…)"
            className="font-tech h-9 w-full rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-sidebar)] pr-3 pl-9 text-[13px] text-[var(--ink-primary)] placeholder:font-sans placeholder:text-[var(--ink-muted)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </div>

        <select
          aria-label="Filter by reason"
          value={reasonFilter}
          onChange={(e) => onSetParam("reason", e.target.value)}
          className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[13px] text-[var(--ink-primary)]"
        >
          <option value="">All reasons</option>
          <option value="COD_NOT_READY">COD not ready</option>
          <option value="ADDRESS_ISSUE">Address issue</option>
          <option value="CUSTOMER_UNAVAILABLE">Customer unavailable</option>
          <option value="CUSTOMER_NOT_REACHABLE">Not reachable</option>
          <option value="CUSTOMER_REFUSED">Customer refused</option>
        </select>

        <select
          aria-label="Filter by brand"
          value={brandFilter}
          onChange={(e) => onSetParam("brand", e.target.value)}
          className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[13px] text-[var(--ink-primary)]"
        >
          <option value="">All brands</option>
          {brandNames.map((b) => (
            <option key={b} value={b}>
              {b}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by language"
          value={langFilter}
          onChange={(e) => onSetParam("lang", e.target.value)}
          className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[13px] text-[var(--ink-primary)]"
        >
          <option value="">All languages</option>
          <option value="en">English</option>
          <option value="hinglish">Hinglish</option>
          <option value="hi">Hindi</option>
          <option value="ta">Tamil</option>
        </select>

        <select
          aria-label="Filter by owner"
          value={ownerFilter}
          onChange={(e) => onSetParam("owner", e.target.value)}
          className="h-9 rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-[13px] text-[var(--ink-primary)]"
        >
          <option value="">Bot &amp; human</option>
          <option value="bot">AI bot only</option>
          <option value="human">Human takeover</option>
        </select>
      </div>
    </div>
  );
}
