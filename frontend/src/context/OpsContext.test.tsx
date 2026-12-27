import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { api, getSimSessionToken } from "@/api/client";
import { OpsProvider, useOps } from "@/context/OpsContext";

function OpsProbe() {
  const { health, simSessionReady, markSimSessionReady, resetSimSession, retryHealth } = useOps();
  return (
    <div>
      <span data-testid="health-status">{health ? health.status : "null"}</span>
      <span data-testid="sim-ready">{String(simSessionReady)}</span>
      <button type="button" onClick={() => markSimSessionReady("tok.1.sig")}>
        Mark Ready
      </button>
      <button type="button" onClick={() => resetSimSession()}>
        Reset Ready
      </button>
      <button type="button" onClick={() => retryHealth()}>
        Retry Health
      </button>
    </div>
  );
}

describe("OpsProvider", () => {
  it("retries /healthz after an initial cold-start failure and syncs shared sim session state", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getMetrics").mockRejectedValue(new Error("cold start"));
    const healthSpy = vi
      .spyOn(api, "healthz")
      .mockRejectedValueOnce(new Error("502 waking"))
      .mockResolvedValue({ status: "ok", version: "1.0.0", captcha_enabled: true });

    render(
      <OpsProvider pollingEnabled={true}>
        <OpsProbe />
      </OpsProvider>,
    );

    expect(screen.getByTestId("health-status")).toHaveTextContent("null");

    await waitFor(
      () => {
        expect(screen.getByTestId("health-status")).toHaveTextContent("ok");
      },
      { timeout: 4000 },
    );
    expect(healthSpy).toHaveBeenCalledTimes(2);

    expect(screen.getByTestId("sim-ready")).toHaveTextContent("false");
    await user.click(screen.getByRole("button", { name: "Mark Ready" }));
    expect(screen.getByTestId("sim-ready")).toHaveTextContent("true");
    expect(getSimSessionToken()).toBe("tok.1.sig");

    await user.click(screen.getByRole("button", { name: "Reset Ready" }));
    expect(screen.getByTestId("sim-ready")).toHaveTextContent("false");
    expect(getSimSessionToken()).toBeNull();
  });

  it("recovers immediately when retryHealth() is triggered after repeated failures", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getMetrics").mockRejectedValue(new Error("offline"));
    const healthSpy = vi
      .spyOn(api, "healthz")
      .mockRejectedValueOnce(new Error("timeout"))
      .mockResolvedValue({ status: "ok", version: "1.0.0", captcha_enabled: true });

    render(
      <OpsProvider pollingEnabled={true}>
        <OpsProbe />
      </OpsProvider>,
    );

    await waitFor(() => expect(healthSpy).toHaveBeenCalledTimes(1));
    await user.click(screen.getByRole("button", { name: "Retry Health" }));

    await waitFor(() => {
      expect(screen.getByTestId("health-status")).toHaveTextContent("ok");
    });
  });

  it("unlocks health via metrics-alive fallback when /healthz is blocked by an ad-blocker", async () => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "0x4AAA_TEST");
    vi.spyOn(api, "healthz").mockRejectedValue(new TypeError("NetworkError when attempting to fetch resource."));
    vi.spyOn(api, "getMetrics").mockResolvedValue({
      include_eval: false,
      total_ndrs: 1,
      contacted: 1,
      resolved: 0,
      rescued_pct: 0,
      rto_confirmed: 0,
      escalated_count: 0,
      opted_out_count: 0,
      open_count: 1,
      median_ttr_seconds: null,
      est_llm_cost_inr: 0,
      est_llm_cost_per_rescued_inr: 0,
      est_blended_cost_per_rescued_inr: 0,
      by_reason_code: {},
      by_language: {},
      by_action: {},
      llm_credit_status: {
        primary_provider: "sarvam",
        fallback_provider: "gemini",
        active_provider: "sarvam",
        primary_credit_exhausted: false,
        sim_budget_tripped: false,
        eval_budget_tripped: false,
        last_alert_reason: null,
        last_alert_at_ist: null,
      },
    });

    render(
      <OpsProvider pollingEnabled={true}>
        <OpsProbe />
      </OpsProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId("health-status")).toHaveTextContent("ok");
    });
  });
});
