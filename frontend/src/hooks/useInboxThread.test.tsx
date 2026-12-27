import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import type { ConversationDetailOut, ConversationSummaryOut } from "@/api/types";
import { useInboxThread } from "@/hooks/useInboxThread";

function makeSummary(id: string, awb: string): ConversationSummaryOut {
  return {
    id,
    awb,
    ndr_id: `NDR-${awb}`,
    brand: "Wakefit",
    customer_first_name: "Aarav",
    phone_masked: "******1111",
    reason_code: "COD_NOT_READY",
    payment_mode: "cod",
    cod_amount: 1200,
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
}

describe("useInboxThread", () => {
  it("deduplicates overlapping messages by id and advances since_id", async () => {
    const firstBatch: ConversationDetailOut = {
      conversation: makeSummary("c1", "DLV-1"),
      pending_action: {},
      address_meta: {},
      messages: [
        { id: 1, sender: "bot", text: "Hi Aarav", language: "hinglish", created_at: "2026-12-27T10:00:00Z" },
        { id: 2, sender: "customer", text: "kal shaam", language: "hinglish", created_at: "2026-12-27T10:01:00Z" },
      ],
      events: [],
    };
    const overlappingBatch: ConversationDetailOut = {
      ...firstBatch,
      messages: [
        { id: 2, sender: "customer", text: "kal shaam", language: "hinglish", created_at: "2026-12-27T10:01:00Z" },
        { id: 3, sender: "bot", text: "Confirm?", language: "hinglish", created_at: "2026-12-27T10:02:00Z" },
      ],
    };

    const getSpy = vi
      .spyOn(api, "getConversation")
      .mockResolvedValueOnce(firstBatch)
      .mockResolvedValueOnce(overlappingBatch);

    const { result } = renderHook(() => useInboxThread("c1"));

    await waitFor(() => expect(result.current.messages).toHaveLength(2));
    expect(getSpy).toHaveBeenCalledWith("c1", 0, expect.any(AbortSignal));

    result.current.refreshNow();
    await waitFor(() => expect(result.current.messages).toHaveLength(3));
    expect(getSpy).toHaveBeenLastCalledWith("c1", 2, expect.any(AbortSignal));
    expect(result.current.messages.map((m) => m.id)).toEqual([1, 2, 3]);
  });

  it("resets messages cleanly when switching to a different conversation id", async () => {
    vi.spyOn(api, "getConversation").mockImplementation(async (id: string) => ({
      conversation: makeSummary(id, id === "c1" ? "DLV-1" : "DLV-2"),
      pending_action: {},
      address_meta: {},
      messages: [
        {
          id: id === "c1" ? 10 : 20,
          sender: "bot",
          text: `Hello from ${id}`,
          language: "en",
          created_at: "2026-12-27T10:00:00Z",
        },
      ],
      events: [],
    }));

    const { result, rerender } = renderHook(({ id }) => useInboxThread(id), {
      initialProps: { id: "c1" as string | null },
    });

    await waitFor(() => expect(result.current.messages[0]?.text).toBe("Hello from c1"));

    rerender({ id: "c2" });
    await waitFor(() => expect(result.current.messages[0]?.text).toBe("Hello from c2"));
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.conversation?.awb).toBe("DLV-2");
  });
});
