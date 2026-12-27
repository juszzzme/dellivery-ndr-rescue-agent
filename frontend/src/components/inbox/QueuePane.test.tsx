import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ConversationSummaryOut } from "@/api/types";
import { QueuePane } from "@/components/inbox/QueuePane";

const ITEMS: ConversationSummaryOut[] = [
  {
    id: "q-1",
    awb: "DLV500001",
    ndr_id: "NDR-501",
    brand: "Wakefit",
    customer_first_name: "Vikram",
    phone_masked: "******1010",
    reason_code: "COD_NOT_READY",
    payment_mode: "cod",
    cod_amount: 1499,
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
];

describe("QueuePane", () => {
  it("renders queue threads, selects a thread on click, and handles AWB search + clear filters", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const onAwbChange = vi.fn();
    const onClear = vi.fn();

    render(
      <QueuePane
        items={ITEMS}
        total={1}
        loading={false}
        selectedId={null}
        filters={{ status: "open" }}
        awbInput=""
        onAwbInputChange={onAwbChange}
        onClearFilters={onClear}
        onSelect={onSelect}
      />,
    );

    expect(screen.getByText("All Open")).toBeInTheDocument();
    expect(screen.getByText("Vikram")).toBeInTheDocument();

    await user.click(screen.getByText("Vikram"));
    expect(onSelect).toHaveBeenCalledWith(ITEMS[0]);

    const search = screen.getByLabelText("Filter by AWB");
    await user.type(search, "DLV500");
    expect(onAwbChange).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Reset" }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });
});
