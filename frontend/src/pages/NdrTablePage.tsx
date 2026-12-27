import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ArrowDown, ArrowUp, ArrowUpDown, PackageX } from "lucide-react";
import { api } from "@/api/client";
import type { BrandConfigOut, ConversationSummaryOut } from "@/api/types";
import { NdrExpandableRow } from "@/components/ndr/NdrExpandableRow";
import { NdrFiltersBar, type FunnelTab } from "@/components/ndr/NdrFiltersBar";
import { NdrMobileCard } from "@/components/ndr/NdrMobileCard";
import { NdrStageCards } from "@/components/ndr/NdrStageCards";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useOps } from "@/context/OpsContext";
import { useSmartPoll } from "@/hooks/useSmartPoll";

type SortKey = "raised" | "brand" | "awb" | "customer" | "payment" | "status" | "attempts";
type SortDir = "asc" | "desc";

function bucketForStatus(status: string): FunnelTab {
  if (status === "resolved") return "requested";
  if (status === "rto_confirmed" || status === "opted_out") return "closed";
  return "required";
}

function compareRows(a: ConversationSummaryOut, b: ConversationSummaryOut, key: SortKey): number {
  switch (key) {
    case "raised":
      return (a.ndr_attempted_at ?? a.created_at).localeCompare(b.ndr_attempted_at ?? b.created_at);
    case "brand":
      return a.brand.localeCompare(b.brand);
    case "awb":
      return a.awb.localeCompare(b.awb);
    case "customer":
      return a.customer_first_name.localeCompare(b.customer_first_name);
    case "payment":
      return a.payment_mode.localeCompare(b.payment_mode);
    case "status":
      return a.status.localeCompare(b.status);
    case "attempts":
      return a.attempt_no - b.attempt_no;
  }
}

const COLUMNS: Array<{ key?: SortKey; label: string; align?: "right" }> = [
  { key: "raised", label: "Raised" },
  { key: "brand", label: "Brand" },
  { key: "awb", label: "AWB & reason" },
  { key: "customer", label: "Customer" },
  { key: "payment", label: "Payment" },
  { key: "status", label: "Status" },
  { key: "attempts", label: "Delivery info" },
  { label: "Action", align: "right" },
];

export function NdrTablePage() {
  const { includeEval } = useOps();
  const [searchParams, setSearchParams] = useSearchParams();
  const [items, setItems] = useState<ConversationSummaryOut[]>([]);
  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [sortKey, setSortKey] = useState<SortKey>("raised");
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  const tab = (searchParams.get("tab") as FunnelTab | null) ?? "required";
  const awbQuery = searchParams.get("awb") ?? "";
  const reasonFilter = searchParams.get("reason") ?? "";
  const brandFilter = searchParams.get("brand") ?? "";
  const langFilter = searchParams.get("lang") ?? "";
  const ownerFilter = searchParams.get("owner") ?? "";

  useEffect(() => {
    const controller = new AbortController();
    api
      .listBrands(controller.signal)
      .then((list) => setBrands(list))
      .catch(() => setBrands([]));
    return () => controller.abort();
  }, []);

  const loadRows = useCallback(
    async (signal: AbortSignal) => {
      try {
        const res = await api.listConversations(
          {
            include_eval: includeEval,
            awb: awbQuery || undefined,
            reason_code: reasonFilter || undefined,
            brand: brandFilter || undefined,
            language: langFilter || undefined,
            owner: ownerFilter || undefined,
            limit: 100,
          },
          signal,
        );
        setItems(res.items);
      } finally {
        setLoading(false);
      }
    },
    [includeEval, awbQuery, reasonFilter, brandFilter, langFilter, ownerFilter],
  );

  useSmartPoll(
    loadRows,
    [includeEval, awbQuery, reasonFilter, brandFilter, langFilter, ownerFilter],
    { intervalMs: 2500, enabled: true },
  );

  const counts = useMemo(() => {
    const c = { required: 0, requested: 0, closed: 0 };
    for (const row of items) c[bucketForStatus(row.status)] += 1;
    return c;
  }, [items]);

  const sortedRows = useMemo(() => {
    const filtered = items.filter((row) => bucketForStatus(row.status) === tab);
    return [...filtered].sort((a, b) => {
      const cmp = compareRows(a, b, sortKey);
      return sortDir === "asc" ? cmp : -cmp;
    });
  }, [items, tab, sortKey, sortDir]);

  const handleSort = (key: SortKey) => {
    if (sortKey === key) setSortDir((prev) => (prev === "asc" ? "desc" : "asc"));
    else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const brandNames = Array.from(
    new Set(["Wakefit", ...brands.map((b) => b.brand_name).filter((n) => n !== "default")]),
  );

  const hasFilters = Boolean(awbQuery || reasonFilter || brandFilter || langFilter || ownerFilter);

  return (
    <div className="h-full overflow-y-auto overscroll-contain bg-black p-4 sm:p-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[19px] font-semibold tracking-tight text-[var(--ink-primary)]">
              Failed Delivery Shipments
            </h2>
            <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
              Pick a recovery stage below to inspect shipments, parcel history, or jump straight into Inbox.
            </p>
          </div>
          <span className="font-tech rounded-full border border-[var(--border-hairline)] bg-[#0c0c0f] px-3 py-1 text-[12px] text-[var(--ink-muted)]">
            {sortedRows.length} shown
          </span>
        </div>

        <NdrStageCards activeTab={tab} counts={counts} onSelectTab={(next) => setParam("tab", next)} />

        <NdrFiltersBar
          awbQuery={awbQuery}
          reasonFilter={reasonFilter}
          brandFilter={brandFilter}
          langFilter={langFilter}
          ownerFilter={ownerFilter}
          brandNames={brandNames}
          hasFilters={hasFilters}
          onSetParam={setParam}
          onClearFilters={() => setSearchParams(tab === "required" ? {} : { tab })}
        />

        {/* Mobile Scannable Cards (<768px) */}
        <div className="space-y-3 md:hidden">
          {loading && items.length === 0 ? (
            Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-36 w-full rounded-xl" />
            ))
          ) : sortedRows.length === 0 ? (
            <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-[var(--border-hairline)] bg-[#0a0a0d] px-6 py-12 text-center">
              <PackageX className="size-6 text-[var(--ink-muted)]" aria-hidden="true" />
              <p className="text-[14px] font-medium text-[var(--ink-primary)]">
                No shipments in this stage
              </p>
              <p className="text-[13px] text-[var(--ink-muted)]">
                Switch recovery stages above or click <strong>New NDR</strong>.
              </p>
            </div>
          ) : (
            sortedRows.map((conv) => <NdrMobileCard key={conv.id} conv={conv} />)
          )}
        </div>

        {/* Desktop Sortable Table (>=768px) */}
        <div className="silver-rim hidden overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[#0a0a0d] md:block">
          <div className="overflow-x-auto overscroll-contain">
            {loading && items.length === 0 ? (
              <div className="space-y-2 p-5">
                {Array.from({ length: 5 }).map((_, i) => (
                  <Skeleton key={i} className="h-12 w-full rounded-lg" />
                ))}
              </div>
            ) : sortedRows.length === 0 ? (
              <div className="flex flex-col items-center justify-center gap-2 px-6 py-16 text-center">
                <PackageX className="size-6 text-[var(--ink-muted)]" aria-hidden="true" />
                <p className="text-[14px] font-medium text-[var(--ink-primary)]">
                  No shipments in this bucket
                </p>
                <p className="max-w-sm text-[13px] text-[var(--ink-muted)]">
                  Switch stages above, clear active filters, or click <strong>New NDR</strong> in
                  the top bar.
                </p>
              </div>
            ) : (
              <Table className="min-w-[820px]">
                <TableHeader className="bg-[#0e0e12]">
                  <TableRow className="text-[12px] font-medium">
                    {COLUMNS.map((col) => {
                      const active = col.key === sortKey;
                      const SortIcon = !active
                        ? ArrowUpDown
                        : sortDir === "asc"
                          ? ArrowUp
                          : ArrowDown;
                      return (
                        <TableHead
                          key={col.label}
                          className={col.align === "right" ? "text-right" : undefined}
                        >
                          {col.key ? (
                            <button
                              type="button"
                              onClick={() => handleSort(col.key!)}
                              className={`inline-flex cursor-pointer items-center gap-1 text-[12px] font-medium transition-colors ${
                                active
                                  ? "text-[var(--ink-primary)]"
                                  : "text-[var(--ink-muted)] hover:text-[var(--ink-primary)]"
                              }`}
                            >
                              <span>{col.label}</span>
                              <SortIcon className="size-3.5" aria-hidden="true" />
                            </button>
                          ) : (
                            <span className="text-[12px] font-medium text-[var(--ink-muted)]">
                              {col.label}
                            </span>
                          )}
                        </TableHead>
                      );
                    })}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {sortedRows.map((conv) => (
                    <NdrExpandableRow key={conv.id} conv={conv} />
                  ))}
                </TableBody>
              </Table>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
