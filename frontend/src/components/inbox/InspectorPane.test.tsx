import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ConversationSummaryOut, ShipmentEventOut } from "@/api/types";
import { InspectorPane } from "@/components/inbox/InspectorPane";

const CONV: ConversationSummaryOut = {
  id: "conv-insp-1",
  awb: "DLV400001",
  ndr_id: "NDR-400",
  brand: "Wakefit",
  customer_first_name: "Kiran",
  phone_masked: "******8888",
  reason_code: "COD_NOT_READY",
  payment_mode: "cod",
  cod_amount: 1299,
  attempt_no: 2,
  language: "hinglish",
  fsm_state: "RESOLVED",
  status: "resolved",
  owner: "bot",
  outcome_action: "reattempt",
  reminder_count: 0,
  is_eval: false,
  ndr_attempted_at: "2026-12-27T10:00:00Z",
  last_customer_at: "2026-12-27T10:05:00Z",
  created_at: "2026-12-27T10:00:00Z",
  updated_at: "2026-12-27T10:06:00Z",
};

const EVENTS: ShipmentEventOut[] = [
  {
    id: 1,
    event_type: "TMS_WRITE_COMMITTED",
    actor: "bot",
    details: { action: "reattempt", idempotency_key: "reattempt:DLV400001:2026-12-28:evening" },
    created_at: "2026-12-27T10:06:00Z",
  },
  {
    id: 2,
    event_type: "TMS_WRITE_RECONCILED",
    actor: "outbox",
    details: { action: "reattempt" },
    created_at: "2026-12-27T10:07:00Z",
  },
  {
    id: 3,
    event_type: "OPT_OUT_STOP",
    actor: "customer",
    details: {},
    created_at: "2026-12-27T10:08:00Z",
  },
];

describe("InspectorPane & EventTimeline", () => {
  it("shows empty prompt when no conversation is selected", () => {
    render(
      <InspectorPane
        conversation={null}
        pendingAction={{}}
        events={[]}
        onOverrideCommitted={vi.fn()}
      />,
    );
    expect(screen.getByText(/select a thread to view shipment details/i)).toBeInTheDocument();
  });

  it("renders humanized TMS committed, reconciled, and STOP events in Timeline view", async () => {
    const user = userEvent.setup();
    render(
      <InspectorPane
        conversation={CONV}
        pendingAction={{ action: "reattempt", date: "2026-12-28", slot: "evening" }}
        events={EVENTS}
        onOverrideCommitted={vi.fn()}
      />,
    );

    expect(screen.getByText(/TMS updated: reattempt/i)).toBeInTheDocument();
    expect(screen.getByText(/Verified & reconciled with TMS/i)).toBeInTheDocument();
    expect(screen.getByText(/Buyer opted out \(STOP\)/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /timeline/i }));
    expect(screen.getByText(/TMS updated: reattempt/i)).toBeInTheDocument();
  });
});
