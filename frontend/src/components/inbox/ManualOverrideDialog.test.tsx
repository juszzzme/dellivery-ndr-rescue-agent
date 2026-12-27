import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import type { ConversationSummaryOut } from "@/api/types";
import { ManualOverrideDialog } from "@/components/inbox/ManualOverrideDialog";

const BASE_CONV: ConversationSummaryOut = {
  id: "conv-ov-1",
  awb: "DLV200001",
  ndr_id: "NDR-200",
  brand: "Wakefit",
  customer_first_name: "Priya",
  phone_masked: "******9999",
  reason_code: "ADDRESS_ISSUE",
  payment_mode: "cod",
  cod_amount: 2100,
  attempt_no: 1,
  language: "en",
  fsm_state: "ASKING_PREFERENCE",
  status: "open",
  owner: "human",
  outcome_action: null,
  reminder_count: 0,
  is_eval: false,
  ndr_attempted_at: "2026-12-27T10:00:00Z",
  last_customer_at: null,
  created_at: "2026-12-27T10:00:00Z",
  updated_at: "2026-12-27T10:00:00Z",
};

describe("ManualOverrideDialog", () => {
  it("commits a valid reattempt override and closes the dialog", async () => {
    const user = userEvent.setup();
    const updated = { ...BASE_CONV, status: "resolved", outcome_action: "reattempt" };
    const overrideSpy = vi.spyOn(api, "override").mockResolvedValue({
      conversation: updated,
      tms_action: "reattempt",
      status: "COMMITTED",
    });
    const onCommitted = vi.fn();
    const onClose = vi.fn();

    render(
      <ManualOverrideDialog
        conversation={BASE_CONV}
        action="reattempt"
        onClose={onClose}
        onCommitted={onCommitted}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Commit Reattempt" }));

    await waitFor(() => {
      expect(overrideSpy).toHaveBeenCalledWith(
        "conv-ov-1",
        "reattempt",
        expect.objectContaining({ slot: "evening" }),
      );
      expect(onCommitted).toHaveBeenCalledWith(updated);
      expect(onClose).toHaveBeenCalledTimes(1);
    });
  });

  it("blocks invalid pincodes on address override and commits when valid", async () => {
    const user = userEvent.setup();
    const updated = { ...BASE_CONV, status: "resolved", outcome_action: "address_update" };
    const overrideSpy = vi.spyOn(api, "override").mockResolvedValue({
      conversation: updated,
      tms_action: "address",
      status: "COMMITTED",
    });

    render(
      <ManualOverrideDialog
        conversation={BASE_CONV}
        action="address"
        onClose={vi.fn()}
        onCommitted={vi.fn()}
      />,
    );

    const line1Input = screen.getByPlaceholderText(/flat|house|street|road|building|sector/i);
    const pinInput = screen.getByLabelText(/6-digit pincode/i);

    await user.type(line1Input, "Flat 4B, MG Road");
    await user.type(pinInput, "41102");
    await user.click(screen.getByRole("button", { name: "Commit Address Update" }));

    expect(screen.getByRole("alert")).toHaveTextContent(/6-digit Indian pincode/i);
    expect(overrideSpy).not.toHaveBeenCalled();

    await user.clear(pinInput);
    await user.type(pinInput, "560034");
    await user.click(screen.getByRole("button", { name: "Commit Address Update" }));

    await waitFor(() => {
      expect(overrideSpy).toHaveBeenCalledWith(
        "conv-ov-1",
        "address",
        expect.objectContaining({ line1: "Flat 4B, MG Road", pincode: "560034" }),
      );
    });
  });

  it("commits prepaid payment-mode switch", async () => {
    const user = userEvent.setup();
    const overrideSpy = vi.spyOn(api, "override").mockResolvedValue({
      conversation: { ...BASE_CONV, payment_mode: "prepaid" },
      tms_action: "payment-mode",
      status: "COMMITTED",
    });

    render(
      <ManualOverrideDialog
        conversation={BASE_CONV}
        action="payment-mode"
        onClose={vi.fn()}
        onCommitted={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Switch to Prepaid" }));
    await waitFor(() => {
      expect(overrideSpy).toHaveBeenCalledWith("conv-ov-1", "payment-mode", { mode: "prepaid" });
    });
  });

  it("surfaces API errors on RTO override failure without closing", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    vi.spyOn(api, "override").mockRejectedValue(new ApiError(502, "TMS unavailable"));

    render(
      <ManualOverrideDialog
        conversation={BASE_CONV}
        action="rto"
        onClose={onClose}
        onCommitted={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "Confirm RTO in TMS" }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("TMS unavailable");
    });
    expect(onClose).not.toHaveBeenCalled();
  });

  it("shows zero-outbound-messages notice for opted_out conversations", () => {
    render(
      <ManualOverrideDialog
        conversation={{ ...BASE_CONV, status: "opted_out" }}
        action="rto"
        onClose={vi.fn()}
        onCommitted={vi.fn()}
      />,
    );

    expect(screen.getByText(/0 outbound customer messages/i)).toBeInTheDocument();
  });
});
