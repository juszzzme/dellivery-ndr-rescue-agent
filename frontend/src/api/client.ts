import type {
  BrandConfigOut,
  BrandConfigUpdate,
  ConversationDetailOut,
  ConversationListResponse,
  ConversationQueryParams,
  ConversationSummaryOut,
  CreateSandboxNDRRequest,
  CreateSandboxNDRResponse,
  HealthResponse,
  MessageOut,
  MetricsOut,
  OverrideAction,
  OverrideResponse,
  SimulateCustomerResponse,
  SimulateTimeoutResponse,
  SyncNowResponse,
  VerifyCaptchaResponse,
} from "./types";

const RAW_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
export const API_BASE_URL = RAW_BASE.replace(/\/+$/, "");

const SIM_SESSION_KEY = "dlv-sim-session";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getSimSessionToken(): string | null {
  try {
    return sessionStorage.getItem(SIM_SESSION_KEY);
  } catch {
    return null;
  }
}

export function setSimSessionToken(token: string | null): void {
  try {
    if (token) sessionStorage.setItem(SIM_SESSION_KEY, token);
    else sessionStorage.removeItem(SIM_SESSION_KEY);
  } catch {
    // Ignore storage errors in private contexts
  }
}

async function request<T>(
  path: string,
  init: RequestInit & { includeSimHeader?: boolean } = {},
): Promise<T> {
  const { includeSimHeader, headers: extraHeaders, ...rest } = init;
  const headers = new Headers(extraHeaders);
  if (rest.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (includeSimHeader) {
    const token = getSimSessionToken();
    if (token) headers.set("X-Sim-Session", token);
  }

  const res = await fetch(`${API_BASE_URL}${path}`, { ...rest, headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: string; error?: { message?: string } };
      detail = body.detail ?? body.error?.message ?? detail;
    } catch {
      // keep default detail
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  async healthz(signal?: AbortSignal): Promise<HealthResponse> {
    try {
      return await request<HealthResponse>("/healthz", { signal });
    } catch (err: unknown) {
      if (
        signal?.aborted ||
        err instanceof ApiError ||
        (err instanceof DOMException && err.name === "AbortError")
      ) {
        throw err;
      }
      // Fall back to /api/status when browser ad-blockers block /healthz (ERR_BLOCKED_BY_CLIENT)
      return request<HealthResponse>("/api/status", { signal });
    }
  },

  verifyCaptcha(token: string): Promise<VerifyCaptchaResponse> {
    return request<VerifyCaptchaResponse>("/api/simulator/verify-captcha", {
      method: "POST",
      body: JSON.stringify({ token }),
    });
  },

  getMetrics(includeEval = false, signal?: AbortSignal): Promise<MetricsOut> {
    const qs = new URLSearchParams({ include_eval: String(includeEval) });
    return request<MetricsOut>(`/api/metrics?${qs.toString()}`, { signal });
  },

  listConversations(
    params: ConversationQueryParams = {},
    signal?: AbortSignal,
  ): Promise<ConversationListResponse> {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<ConversationListResponse>(`/api/conversations${suffix}`, { signal });
  },

  getConversation(
    id: string,
    sinceId = 0,
    signal?: AbortSignal,
  ): Promise<ConversationDetailOut> {
    return request<ConversationDetailOut>(`/api/conversations/${id}?since_id=${sinceId}`, {
      signal,
    });
  },

  takeover(id: string): Promise<ConversationSummaryOut> {
    return request<ConversationSummaryOut>(`/api/conversations/${id}/takeover`, {
      method: "POST",
    });
  },

  handback(id: string): Promise<ConversationSummaryOut> {
    return request<ConversationSummaryOut>(`/api/conversations/${id}/handback`, {
      method: "POST",
    });
  },

  sendAgentMessage(id: string, text: string): Promise<MessageOut> {
    return request<MessageOut>(`/api/conversations/${id}/agent-message`, {
      method: "POST",
      body: JSON.stringify({ text }),
    });
  },

  override(
    id: string,
    action: OverrideAction,
    payload: Record<string, unknown>,
  ): Promise<OverrideResponse> {
    return request<OverrideResponse>(`/api/conversations/${id}/override`, {
      method: "POST",
      body: JSON.stringify({ action, payload }),
    });
  },

  simulateCustomer(id: string, text: string): Promise<SimulateCustomerResponse> {
    return request<SimulateCustomerResponse>(`/api/conversations/${id}/simulate-customer`, {
      method: "POST",
      includeSimHeader: true,
      body: JSON.stringify({ text }),
    });
  },

  simulateTimeout(id: string): Promise<SimulateTimeoutResponse> {
    return request<SimulateTimeoutResponse>(`/api/conversations/${id}/simulate-timeout`, {
      method: "POST",
    });
  },

  createSandboxNdr(payload: CreateSandboxNDRRequest): Promise<CreateSandboxNDRResponse> {
    return request<CreateSandboxNDRResponse>("/api/sandbox/create-ndr", {
      method: "POST",
      includeSimHeader: true,
      body: JSON.stringify(payload),
    });
  },

  syncNow(): Promise<SyncNowResponse> {
    return request<SyncNowResponse>("/api/sync-now", { method: "POST" });
  },

  listBrands(signal?: AbortSignal): Promise<BrandConfigOut[]> {
    return request<BrandConfigOut[]>("/api/brands", { signal });
  },

  updateBrand(brandName: string, payload: BrandConfigUpdate): Promise<BrandConfigOut> {
    return request<BrandConfigOut>(`/api/brands/${encodeURIComponent(brandName)}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  },
};

export const formatInr = (value: number): string =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number.isFinite(value) ? value : 0);

export const formatDurationShort = (seconds: number | null): string => {
  if (seconds === null || !Number.isFinite(seconds)) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const remSec = Math.round(seconds % 60);
  if (mins < 60) return remSec > 0 ? `${mins}m ${remSec}s` : `${mins}m`;
  const hrs = Math.floor(mins / 60);
  const remMin = mins % 60;
  return `${hrs}h ${remMin}m`;
};

export const formatIstTime = (iso: string | null): string => {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  }).format(dt);
};

export const formatElapsedSince = (iso: string | null): string => {
  if (!iso) return "Just now";
  const ms = Date.now() - new Date(iso).getTime();
  if (!Number.isFinite(ms) || ms < 60_000) return "Just now";
  const mins = Math.floor(ms / 60_000);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  if (hrs < 24) return rem > 0 ? `${hrs}h ${rem}m` : `${hrs}h`;
  return `${Math.floor(hrs / 24)}d ${hrs % 24}h`;
};
