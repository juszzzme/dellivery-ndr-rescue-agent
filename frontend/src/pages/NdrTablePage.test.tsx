import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import type { ConversationSummaryOut } from "@/api/types";
import { NdrTablePage } from "@/pages/NdrTablePage";

vi.mock("@/context/OpsContext", () => ({
  useOps: () => ({ includeEval: false }),
}));

function makeConv(
  id: string,
  awb: string,
  customer: string,
  status: ConversationSummaryOut["status"],
): ConversationSummaryOut {
  return {
    id,
    awb,
    ndr_id: `NDR-${awb}`,
    brand: "Wakefit",
    customer_first_name: customer,
    phone_masked: "******1234",
    reason_code: "COD_NOT_READY",
    payment_mode: "cod",
    cod_amount: 1200,
    attempt_no: 1,
    language: "hinglish",
    fsm_state: "ASKING_PREFERENCE",
    status,
    owner: "bot",
    outcome_action: null,
    reminder_count: 0,
    is_eval: false,
    ndr_attempted_at: "2026-12-27T10:00:00Z",
    last_customer_at: null,
    created_at: "2026-12-27T10:00:00Z",
    updated_at: "2026-12-27T10:00:00Z",
  };
}

describe("NdrTablePage", () => {
  it("buckets shipments into Action Required, Reattempt Requested, and Closed stages", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "listBrands").mockResolvedValue([]);
    vi.spyOn(api, "listConversations").mockResolvedValue({
      total: 3,
      items: [
        makeConv("1", "DLV-OPEN-1", "Aarav", "open"),
        makeConv("2", "DLV-RES-2", "Meera", "resolved"),
        makeConv("3", "DLV-RTO-3", "Kabir", "rto_confirmed"),
      ],
    });

    render(
      <MemoryRouter initialEntries={["/ndr"]}>
        <NdrTablePage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getAllByText("Aarav").length).toBeGreaterThan(0);
    });
    expect(screen.queryByText("Meera")).not.toBeInTheDocument();

    // Switch to Rescued (resolved) tab
    await user.click(screen.getByRole("button", { name: /rescued/i }));
    await waitFor(() => {
      expect(screen.getAllByText("Meera").length).toBeGreaterThan(0);
    });
    expect(screen.queryByText("Aarav")).not.toBeInTheDocument();

    // Switch to Closed tab
    await user.click(screen.getByRole("button", { name: /closed/i }));
    await waitFor(() => {
      expect(screen.getAllByText("Kabir").length).toBeGreaterThan(0);
    });
  });

  it("renders empty state cleanly when no shipments match", async () => {
    vi.spyOn(api, "listBrands").mockResolvedValue([]);
    vi.spyOn(api, "listConversations").mockResolvedValue({ total: 0, items: [] });

    render(
      <MemoryRouter initialEntries={["/ndr"]}>
        <NdrTablePage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("0 shown")).toBeInTheDocument();
    });
    expect(screen.getByText(/no shipments in this bucket/i)).toBeInTheDocument();
  });
});
