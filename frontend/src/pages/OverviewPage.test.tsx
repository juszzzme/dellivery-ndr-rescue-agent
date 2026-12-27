import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import type { MetricsOut } from "@/api/types";
import { OverviewPage } from "@/pages/OverviewPage";

const mockUseOps = vi.fn();

vi.mock("@/context/OpsContext", () => ({
  useOps: () => mockUseOps(),
}));

const ZERO_METRICS: MetricsOut = {
  include_eval: false,
  total_ndrs: 0,
  contacted: 0,
  resolved: 0,
  rescued_pct: 0,
  rto_confirmed: 0,
  escalated_count: 0,
  opted_out_count: 0,
  open_count: 0,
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
};

describe("OverviewPage", () => {
  it("handles 0 total NDRs cleanly without NaN and shows empty conversations state", async () => {
    mockUseOps.mockReturnValue({
      metrics: ZERO_METRICS,
      metricsLoading: false,
      includeEval: false,
    });
    vi.spyOn(api, "listConversations").mockResolvedValue({ total: 0, items: [] });

    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    expect(screen.getByText("Gurugram NDR Control Tower")).toBeInTheDocument();
    expect(screen.getByText("Contacted NDRs")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("NaN");

    await waitFor(() => {
      expect(screen.getByText("No conversations yet")).toBeInTheDocument();
    });
  });

  it("renders recent conversations linking directly into Inbox with ?select=<awb>", async () => {
    mockUseOps.mockReturnValue({
      metrics: { ...ZERO_METRICS, total_ndrs: 1, contacted: 1, open_count: 1 },
      metricsLoading: false,
      includeEval: false,
    });
    vi.spyOn(api, "listConversations").mockResolvedValue({
      total: 1,
      items: [
        {
          id: "c-ov-1",
          awb: "DLV777001",
          ndr_id: "NDR-777",
          brand: "Wakefit",
          customer_first_name: "Rohan",
          phone_masked: "******4321",
          reason_code: "COD_NOT_READY",
          payment_mode: "cod",
          cod_amount: 999,
          attempt_no: 1,
          language: "hinglish",
          fsm_state: "ASKING_PREFERENCE",
          status: "open",
          owner: "bot",
          outcome_action: null,
          reminder_count: 0,
          is_eval: false,
          ndr_attempted_at: "2026-12-27T10:00:00Z",
          last_customer_at: null,
          created_at: "2026-12-27T10:00:00Z",
          updated_at: "2026-12-27T10:00:00Z",
        },
      ],
    });

    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      const link = screen.getByRole("link", { name: "Rohan" });
      expect(link).toHaveAttribute("href", "/inbox?select=DLV777001");
    });
  });
});
