import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "@/api/client";
import type {
  BrandConfigOut,
  ConversationQueryParams,
  ConversationSummaryOut,
} from "@/api/types";
import { useSmartPoll } from "@/hooks/useSmartPoll";

export function useInboxQueueState(includeEval: boolean, onSelectMobile?: () => void) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [queueItems, setQueueItems] = useState<ConversationSummaryOut[]>([]);
  const [queueTotal, setQueueTotal] = useState(0);
  const [queueLoading, setQueueLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [awbInput, setAwbInput] = useState(() => searchParams.get("awb") ?? "");
  const lastSelectAwbRef = useRef<string | null>(null);

  const selectAwb = searchParams.get("select") ?? "";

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
          const targetSelect = selectAwb.trim().toLowerCase();
          if (targetSelect && lastSelectAwbRef.current !== targetSelect) {
            const match = res.items.find((c) => c.awb.toLowerCase() === targetSelect);
            if (match) {
              lastSelectAwbRef.current = targetSelect;
              return match.id;
            }
          }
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
    [filters, selectAwb],
  );

  useEffect(() => {
    const target = selectAwb.trim().toLowerCase();
    if (!target) {
      lastSelectAwbRef.current = null;
      return;
    }
    const existing = queueItems.find((c) => c.awb.toLowerCase() === target);
    if (existing && lastSelectAwbRef.current !== target) {
      lastSelectAwbRef.current = target;
      setSelectedId(existing.id);
      onSelectMobile?.();
    }
  }, [selectAwb, queueItems, onSelectMobile]);

  const { refreshNow: refreshQueue } = useSmartPoll(
    loadQueue,
    [
      filters.status,
      filters.owner,
      filters.brand,
      filters.reason_code,
      filters.awb,
      selectAwb,
      includeEval,
    ],
    { intervalMs: 2500, enabled: true },
  );

  const patchFilters = useCallback(
    (patch: Partial<ConversationQueryParams>, replaceAll = false) => {
      const next = replaceAll ? new URLSearchParams() : new URLSearchParams(searchParams);
      next.delete("select");
      const keys: Array<keyof ConversationQueryParams> = [
        "status",
        "owner",
        "brand",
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

  const clearFilters = useCallback(() => {
    setAwbInput("");
    setSearchParams(new URLSearchParams());
  }, [setSearchParams]);

  return {
    brands,
    filters,
    queueItems,
    setQueueItems,
    queueTotal,
    queueLoading,
    selectedId,
    setSelectedId,
    awbInput,
    setAwbInput,
    patchFilters,
    clearFilters,
    refreshQueue,
  };
}
