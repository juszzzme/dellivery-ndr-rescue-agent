import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import type { ConversationSummaryOut, MessageOut } from "@/api/types";
import { ChatPane } from "@/components/inbox/ChatPane";

vi.mock("@/context/OpsContext", () => ({
  useOps: () => ({
    health: { status: "ok", version: "1.0.0", captcha_enabled: false },
    simSessionReady: false,
    markSimSessionReady: vi.fn(),
    resetSimSession: vi.fn(),
  }),
}));

const BASE_CONV: ConversationSummaryOut = {
  id: "conv-chat-1",
  awb: "DLV300001",
  ndr_id: "NDR-300",
  brand: "Wakefit",
  customer_first_name: "Ananya",
  phone_masked: "******7777",
  reason_code: "CUSTOMER_UNAVAILABLE",
  payment_mode: "cod",
  cod_amount: 1850,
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
};

const MESSAGES: MessageOut[] = [
  { id: 1, sender: "bot", text: "Namaste Ananya, kab delivery chahiye?", language: "hinglish", created_at: "2026-12-27T10:00:00Z" },
  { id: 2, sender: "customer", text: "please deliver tomorrow evening", language: "hinglish", created_at: "2026-12-27T10:01:00Z" },
  { id: 3, sender: "human_agent", text: "Hi Ananya, Ops team here.", language: "en", created_at: "2026-12-27T10:02:00Z" },
];

describe("ChatPane & MessageBubbleList", () => {
  it("renders empty placeholder when no conversation is selected", () => {
    render(
      <ChatPane
        conversation={null}
        messages={[]}
        loading={false}
        inspectorOpen={true}
        onToggleInspector={vi.fn()}
        onConversationPatched={vi.fn()}
        onRefreshThread={vi.fn()}
      />,
    );

    expect(screen.getByText("Select a conversation")).toBeInTheDocument();
  });

  it("renders bot, customer, and human_agent bubbles and triggers Take Over / Hand Back", async () => {
    const user = userEvent.setup();
    const humanConv = { ...BASE_CONV, owner: "human" as const };
    const takeoverSpy = vi.spyOn(api, "takeover").mockResolvedValue(humanConv);
    const handbackSpy = vi.spyOn(api, "handback").mockResolvedValue(BASE_CONV);
    const onPatched = vi.fn();
    const onRefresh = vi.fn();

    const { rerender } = render(
      <ChatPane
        conversation={BASE_CONV}
        messages={MESSAGES}
        loading={false}
        inspectorOpen={true}
        onToggleInspector={vi.fn()}
        onConversationPatched={onPatched}
        onRefreshThread={onRefresh}
      />,
    );

    expect(screen.getByText("Namaste Ananya, kab delivery chahiye?")).toBeInTheDocument();
    expect(screen.getByText("please deliver tomorrow evening")).toBeInTheDocument();
    expect(screen.getByText("Hi Ananya, Ops team here.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /take over/i }));
    await waitFor(() => {
      expect(takeoverSpy).toHaveBeenCalledWith("conv-chat-1");
      expect(onPatched).toHaveBeenCalledWith(humanConv);
    });

    rerender(
      <ChatPane
        conversation={humanConv}
        messages={MESSAGES}
        loading={false}
        inspectorOpen={true}
        onToggleInspector={vi.fn()}
        onConversationPatched={onPatched}
        onRefreshThread={onRefresh}
      />,
    );

    await user.click(screen.getByRole("button", { name: /hand back/i }));
    await waitFor(() => {
      expect(handbackSpy).toHaveBeenCalledWith("conv-chat-1");
    });
  });

  it("shows read-only eval badge and hides Take Over on is_eval conversations", () => {
    render(
      <ChatPane
        conversation={{ ...BASE_CONV, is_eval: true }}
        messages={MESSAGES}
        loading={false}
        inspectorOpen={true}
        onToggleInspector={vi.fn()}
        onConversationPatched={vi.fn()}
        onRefreshThread={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: /take over/i })).toBeDisabled();
    expect(screen.getByText(/eval/i)).toBeInTheDocument();
  });
});
