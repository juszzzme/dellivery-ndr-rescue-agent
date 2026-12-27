import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  api,
  formatDurationShort,
  formatElapsedSince,
  formatInr,
  formatIstTime,
  getSimSessionToken,
  setSimSessionToken,
} from "@/api/client";

describe("api/client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("attaches X-Sim-Session header on simulator & sandbox routes, and omits on ops routes", async () => {
    setSimSessionToken("sess.abc.sig");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ status: "ok" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await api.simulateCustomer("conv-1", "kal bhej do");
    const simHeaders = fetchMock.mock.calls[0]?.[1]?.headers as Headers;
    expect(simHeaders.get("X-Sim-Session")).toBe("sess.abc.sig");
    expect(simHeaders.get("Content-Type")).toBe("application/json");

    await api.createSandboxNdr({ reason_code: "COD_NOT_READY" });
    const sbxHeaders = fetchMock.mock.calls[1]?.[1]?.headers as Headers;
    expect(sbxHeaders.get("X-Sim-Session")).toBe("sess.abc.sig");

    await api.listBrands();
    const opsHeaders = fetchMock.mock.calls[2]?.[1]?.headers as Headers;
    expect(opsHeaders.get("X-Sim-Session")).toBeNull();
  });

  it("parses structured JSON detail into ApiError on non-2xx responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 429,
        json: async () => ({ detail: "Rate limit exceeded" }),
      }),
    );

    await expect(api.healthz()).rejects.toMatchObject({
      name: "ApiError",
      status: 429,
      detail: "Rate limit exceeded",
    });
  });

  it("falls back to /api/status when /healthz is blocked by a client ad-blocker", async () => {
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ status: "ok", version: "1.0.0", captcha_enabled: true }),
      });
    vi.stubGlobal("fetch", fetchMock);

    const res = await api.healthz();
    expect(res).toEqual({ status: "ok", version: "1.0.0", captcha_enabled: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(String(fetchMock.mock.calls[0]?.[0])).toMatch(/\/healthz$/);
    expect(String(fetchMock.mock.calls[1]?.[0])).toMatch(/\/api\/status$/);
  });

  it("persists and clears sim session token in sessionStorage", () => {
    expect(getSimSessionToken()).toBeNull();
    setSimSessionToken("tok-123");
    expect(getSimSessionToken()).toBe("tok-123");
    setSimSessionToken(null);
    expect(getSimSessionToken()).toBeNull();
  });

  it("formats INR currency, short durations, IST timestamps, and elapsed time cleanly", () => {
    expect(formatInr(1499)).toContain("1,499");
    expect(formatInr(Number.NaN)).toContain("0");

    expect(formatDurationShort(null)).toBe("—");
    expect(formatDurationShort(42)).toBe("42s");
    expect(formatDurationShort(125)).toBe("2m 5s");
    expect(formatDurationShort(3660)).toBe("1h 1m");

    expect(formatIstTime(null)).toBe("—");
    expect(formatIstTime("2026-12-27T10:00:00Z")).toMatch(/27 Dec/i);

    expect(formatElapsedSince(null)).toBe("Just now");
    expect(formatElapsedSince(new Date(Date.now() - 3 * 60_000).toISOString())).toBe("3m ago");
    expect(ApiError).toBeDefined();
  });
});
