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
import { api, getSimSessionToken, setSimSessionToken } from "@/api/client";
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
  simSessionReady: boolean;
  markSimSessionReady: (token: string) => void;
  resetSimSession: () => void;
  retryHealth: () => void;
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
  const [simSessionReady, setSimSessionReady] = useState(() => Boolean(getSimSessionToken()));
  const [healthRetryNonce, setHealthRetryNonce] = useState(0);
  const consecutiveErrorsRef = useRef(0);

  const markSimSessionReady = useCallback((token: string) => {
    setSimSessionToken(token);
    setSimSessionReady(true);
  }, []);

  const resetSimSession = useCallback(() => {
    setSimSessionToken(null);
    setSimSessionReady(false);
  }, []);

  const retryHealth = useCallback(() => {
    setHealthRetryNonce((n) => n + 1);
  }, []);

  const isAbortLike = (err: unknown, signal?: AbortSignal) =>
    Boolean(signal?.aborted) ||
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError");

  // DB-free /healthz boot check with >1.5s Render Free cold-start notice & persistent visibility-aware retry
  useEffect(() => {
    if (!pollingEnabled || health !== null) return;
    let cancelled = false;
    let retryTimer: number | undefined;
    let attempt = 0;
    let activeController: AbortController | null = null;
    const slowTimer = window.setTimeout(() => setWakingBackend(true), 1500);

    const scheduleNext = () => {
      if (cancelled || document.hidden) return;
      const delayMs = attempt <= 2 ? 2000 : attempt <= 5 ? 3000 : 5000;
      if (retryTimer !== undefined) window.clearTimeout(retryTimer);
      retryTimer = window.setTimeout(checkHealth, delayMs);
    };

    const checkHealth = () => {
      if (cancelled || document.hidden) return;
      activeController?.abort();
      const controller = new AbortController();
      activeController = controller;
      api
        .healthz(controller.signal)
        .then((res) => {
          if (cancelled) return;
          consecutiveErrorsRef.current = 0;
          setHealth(res);
          setBackendError(null);
          window.clearTimeout(slowTimer);
          setWakingBackend(false);
        })
        .catch((err: unknown) => {
          if (cancelled || isAbortLike(err, controller.signal)) return;
          consecutiveErrorsRef.current += 1;
          attempt += 1;
          if (consecutiveErrorsRef.current >= 2) {
            setBackendError(
              err instanceof Error ? err.message : "Backend temporarily unreachable.",
            );
          }
          scheduleNext();
        });
    };

    const onVisibility = () => {
      if (document.hidden) {
        if (retryTimer !== undefined) {
          window.clearTimeout(retryTimer);
          retryTimer = undefined;
        }
        activeController?.abort();
      } else {
        checkHealth();
      }
    };

    document.addEventListener("visibilitychange", onVisibility);
    checkHealth();

    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisibility);
      window.clearTimeout(slowTimer);
      if (retryTimer !== undefined) window.clearTimeout(retryTimer);
      activeController?.abort();
    };
  }, [pollingEnabled, health, healthRetryNonce]);

  const fetchMetrics = useCallback(
    async (signal: AbortSignal) => {
      try {
        const data = await api.getMetrics(includeEval, signal);
        consecutiveErrorsRef.current = 0;
        setMetrics(data);
        setBackendError(null);
        setWakingBackend(false);
        // Metrics-alive fallback: if an ad-blocker blocks /healthz + /api/status, never trap UI
        setHealth(
          (prev) =>
            prev ?? {
              status: "ok",
              version: "1.0.0",
              captcha_enabled: Boolean(
                ((import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined) ?? "").trim(),
              ),
            },
        );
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
    [includeEval],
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
      simSessionReady,
      markSimSessionReady,
      resetSimSession,
      retryHealth,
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
      simSessionReady,
      markSimSessionReady,
      resetSimSession,
      retryHealth,
    ],
  );

  return <OpsContext.Provider value={value}>{children}</OpsContext.Provider>;
}

export function useOps(): OpsContextValue {
  const ctx = useContext(OpsContext);
  if (!ctx) throw new Error("useOps must be used inside <OpsProvider>");
  return ctx;
}
