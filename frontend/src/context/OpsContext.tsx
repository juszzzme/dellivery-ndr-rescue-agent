import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { api } from "@/api/client";
import type { HealthResponse, MetricsOut, SyncNowResponse } from "@/api/types";
import { useSmartPoll } from "@/hooks/useSmartPoll";

interface OpsContextValue {
  health: HealthResponse | null;
  wakingBackend: boolean;
  backendError: string | null;
  metrics: MetricsOut | null;
  metricsLoading: boolean;
  includeEval: boolean;
  setIncludeEval: (next: boolean) => void;
  syncing: boolean;
  lastSync: SyncNowResponse | null;
  syncNow: () => Promise<SyncNowResponse | null>;
  refreshMetrics: () => void;
  alertCount: number;
}

const OpsContext = createContext<OpsContextValue | null>(null);

export function OpsProvider({
  children,
  pollingEnabled = true,
}: {
  children: ReactNode;
  pollingEnabled?: boolean;
}) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [wakingBackend, setWakingBackend] = useState(false);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [metrics, setMetrics] = useState<MetricsOut | null>(null);
  const [metricsLoading, setMetricsLoading] = useState(true);
  const [includeEval, setIncludeEval] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [lastSync, setLastSync] = useState<SyncNowResponse | null>(null);
  const consecutiveErrorsRef = useRef(0);

  const isAbortLike = (err: unknown, signal?: AbortSignal) =>
    Boolean(signal?.aborted) ||
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError");

  // DB-free /healthz boot check with >1.5s Render Free cold-start notice
  useEffect(() => {
    if (!pollingEnabled) return;
    const controller = new AbortController();
    const slowTimer = window.setTimeout(() => setWakingBackend(true), 1500);

    api
      .healthz(controller.signal)
      .then((res) => {
        consecutiveErrorsRef.current = 0;
        setHealth(res);
        setBackendError(null);
      })
      .catch((err: unknown) => {
        if (isAbortLike(err, controller.signal)) return;
        consecutiveErrorsRef.current += 1;
        if (consecutiveErrorsRef.current >= 2) {
          setBackendError(
            err instanceof Error ? err.message : "Backend temporarily unreachable.",
          );
        }
      })
      .finally(() => {
        window.clearTimeout(slowTimer);
        setWakingBackend(false);
      });

    return () => {
      window.clearTimeout(slowTimer);
      controller.abort();
    };
  }, [pollingEnabled]);

  const fetchMetrics = useCallback(
    async (signal: AbortSignal) => {
      try {
        const data = await api.getMetrics(includeEval, signal);
        consecutiveErrorsRef.current = 0;
        setMetrics(data);
        setBackendError(null);
        if (!health) {
          void api
            .healthz(signal)
            .then((res) => setHealth(res))
            .catch(() => {});
        }
      } catch (err: unknown) {
        if (isAbortLike(err, signal)) return;
        consecutiveErrorsRef.current += 1;
        if (consecutiveErrorsRef.current >= 2) {
          setBackendError(
            err instanceof Error ? err.message : "Unable to reach backend API.",
          );
        }
      } finally {
        setMetricsLoading(false);
      }
    },
    [includeEval, health],
  );

  const { refreshNow } = useSmartPoll(fetchMetrics, [includeEval], {
    intervalMs: 2500,
    enabled: pollingEnabled,
  });

  const syncNow = useCallback(async () => {
    setSyncing(true);
    try {
      const res = await api.syncNow();
      setLastSync(res);
      refreshNow();
      return res;
    } catch {
      return null;
    } finally {
      setSyncing(false);
    }
  }, [refreshNow]);

  const alertCount = useMemo(() => {
    if (!metrics) return 0;
    const cs = metrics.llm_credit_status;
    let count = 0;
    if (cs.primary_credit_exhausted) count += 1;
    if (cs.sim_budget_tripped) count += 1;
    if (cs.eval_budget_tripped) count += 1;
    if (metrics.escalated_count > 0) count += metrics.escalated_count;
    return count;
  }, [metrics]);

  const value = useMemo<OpsContextValue>(
    () => ({
      health,
      wakingBackend,
      backendError,
      metrics,
      metricsLoading,
      includeEval,
      setIncludeEval,
      syncing,
      lastSync,
      syncNow,
      refreshMetrics: refreshNow,
      alertCount,
    }),
    [
      health,
      wakingBackend,
      backendError,
      metrics,
      metricsLoading,
      includeEval,
      syncing,
      lastSync,
      syncNow,
      refreshNow,
      alertCount,
    ],
  );

  return <OpsContext.Provider value={value}>{children}</OpsContext.Provider>;
}

export function useOps(): OpsContextValue {
  const ctx = useContext(OpsContext);
  if (!ctx) throw new Error("useOps must be used inside <OpsProvider>");
  return ctx;
}
