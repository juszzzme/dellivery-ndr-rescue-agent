import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import type { HealthResponse, MetricsOut } from "@/api/types";
import { TopBar } from "@/components/shell/TopBar";

const mockUseOps = vi.fn();

vi.mock("@/context/OpsContext", () => ({
  useOps: () => mockUseOps(),
}));

const BASE_METRICS: MetricsOut = {
  include_eval: false,
  total_ndrs: 10,
  contacted: 10,
  resolved: 7,
  rescued_pct: 70.0,
  rto_confirmed: 1,
  escalated_count: 1,
  opted_out_count: 0,
  open_count: 2,
  median_ttr_seconds: 180,
  est_llm_cost_inr: 0.42,
  est_llm_cost_per_rescued_inr: 0.06,
  est_blended_cost_per_rescued_inr: 0.85,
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
};

function makeOps(overrides: {
  health?: HealthResponse | null;
  metrics?: MetricsOut | null;
  includeEval?: boolean;
  alertCount?: number;
} = {}) {
  return {
    health: overrides.health !== undefined ? overrides.health : { status: "ok", version: "1.0.0", captcha_enabled: true },
    wakingBackend: false,
    backendError: null,
    metrics: overrides.metrics !== undefined ? overrides.metrics : BASE_METRICS,
    metricsLoading: false,
    includeEval: overrides.includeEval ?? false,
    setIncludeEval: vi.fn(),
    syncing: false,
    lastSync: null,
    syncNow: vi.fn(),
    refreshMetrics: vi.fn(),
    alertCount: overrides.alertCount ?? 1,
    simSessionReady: false,
    markSimSessionReady: vi.fn(),
    resetSimSession: vi.fn(),
  };
}

describe("TopBar & CreditBellPopover", () => {
  it("shows Live indicator, triggers Sync TMS and New NDR modal, and toggles Eval switch", async () => {
    const user = userEvent.setup();
    const ops = makeOps();
    mockUseOps.mockReturnValue(ops);
    const onOpenCreateNdr = vi.fn();

    render(
      <MemoryRouter initialEntries={["/overview"]}>
        <TopBar onOpenCreateNdr={onOpenCreateNdr} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Live")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sync TMS now" }));
    expect(ops.syncNow).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: /new ndr/i }));
    expect(onOpenCreateNdr).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("switch", { name: "Show Eval Runs" }));
    expect(ops.setIncludeEval).toHaveBeenCalledWith(true);
  });

  it("shows Connecting badge when /healthz has not resolved and displays LLM Credit Shield alert in popover", async () => {
    const user = userEvent.setup();
    const ops = makeOps({
      health: null,
      alertCount: 2,
      metrics: {
        ...BASE_METRICS,
        llm_credit_status: {
          ...BASE_METRICS.llm_credit_status,
          active_provider: "gemini",
          primary_credit_exhausted: true,
          last_alert_reason: "Primary Sarvam 402 credit exhausted; failed over to Gemini",
          last_alert_at_ist: "27 Dec, 11:30 PM IST",
        },
      },
    });
    mockUseOps.mockReturnValue(ops);

    render(
      <MemoryRouter initialEntries={["/inbox"]}>
        <TopBar onOpenCreateNdr={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Connecting")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /system alerts & llm credit shield/i }));
    expect(screen.getByText("Failover / Cap")).toBeInTheDocument();
    expect(
      screen.getByText(/Primary Sarvam 402 credit exhausted; failed over to Gemini/i),
    ).toBeInTheDocument();
  });
});
