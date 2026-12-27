import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, getSimSessionToken, setSimSessionToken } from "@/api/client";
import type { ConversationSummaryOut, HealthResponse } from "@/api/types";
import { InboxComposerDeck } from "@/components/inbox/InboxComposerDeck";

const mockUseOps = vi.fn();

vi.mock("@/context/OpsContext", () => ({
  useOps: () => mockUseOps(),
}));

const BASE_CONV: ConversationSummaryOut = {
  id: "conv-1",
  awb: "DLV100001",
  ndr_id: "NDR-1",
  brand: "Wakefit",
  customer_first_name: "Aarav",
  phone_masked: "******3210",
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
};

function makeOpsState(overrides: {
  health?: HealthResponse | null;
  simSessionReady?: boolean;
} = {}) {
  const state = {
    health:
      overrides.health !== undefined
        ? overrides.health
        : ({ status: "ok", version: "1.0.0", captcha_enabled: false } as HealthResponse),
    wakingBackend: false,
    backendError: null,
    metrics: null,
    metricsLoading: false,
    includeEval: false,
    setIncludeEval: vi.fn(),
    syncing: false,
    lastSync: null,
    syncNow: vi.fn(),
    refreshMetrics: vi.fn(),
    alertCount: 0,
    simSessionReady: overrides.simSessionReady ?? Boolean(getSimSessionToken()),
    markSimSessionReady: vi.fn((token: string) => {
      setSimSessionToken(token);
      state.simSessionReady = true;
    }),
    resetSimSession: vi.fn(() => {
      setSimSessionToken(null);
      state.simSessionReady = false;
    }),
    retryHealth: vi.fn(),
  };
  return state;
}

describe("InboxComposerDeck", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "0x4AAA_TEST_KEY");
  });

  it("sends customer simulator message when captcha is disabled", async () => {
    const user = userEvent.setup();
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: false },
    });
    mockUseOps.mockReturnValue(ops);

    const simSpy = vi.spyOn(api, "simulateCustomer").mockResolvedValue({
      conversation_id: "conv-1",
      messages: [{ text: "Sure, tomorrow evening works!" }],
      fsm_state: "AWAITING_CONFIRMATION",
      status: "open",
      outcome_action: null,
      tms_actions_committed: [],
    });
    const onTurnComplete = vi.fn();

    render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={onTurnComplete}
      />,
    );

    const textarea = screen.getByLabelText("Simulate customer reply");
    expect(textarea).not.toBeDisabled();

    await user.type(textarea, "kal shaam bhej do");
    await user.click(screen.getByRole("button", { name: "Send as Customer" }));

    await waitFor(() => {
      expect(simSpy).toHaveBeenCalledWith("conv-1", "kal shaam bhej do");
      expect(onTurnComplete).toHaveBeenCalledTimes(1);
    });
    expect(textarea).toHaveValue("");
  });

  it("shows explicit connecting status with a working Retry button while /healthz is pending", async () => {
    const user = userEvent.setup();
    const ops = makeOpsState({ health: null });
    mockUseOps.mockReturnValue(ops);

    render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Simulate customer reply")).toBeDisabled();
    expect(screen.getByText(/connecting to backend/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /retry/i }));
    expect(ops.retryHealth).toHaveBeenCalledTimes(1);
  });

  it("mounts Turnstile with dark theme + error callbacks even when script tag already exists, and unlocks on verify", async () => {
    // Simulate a pre-existing Turnstile script tag whose load event already fired before window.turnstile settled
    const preExisting = document.createElement("script");
    preExisting.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
    document.head.appendChild(preExisting);

    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: false,
    });
    mockUseOps.mockReturnValue(ops);

    const verifySpy = vi.spyOn(api, "verifyCaptcha").mockResolvedValue({
      session_token: "sess.9999999999.sig",
      expires_in_seconds: 1800,
      max_turns: 30,
      captcha_enabled: true,
    });

    let capturedOpts: Record<string, unknown> | undefined;
    const renderMock = vi.fn((_el: HTMLElement, opts: Record<string, unknown>) => {
      capturedOpts = opts;
      return "widget-1";
    });

    const { rerender } = render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Simulate customer reply")).toBeDisabled();

    // window.turnstile arrives slightly after mount (simulating async Turnstile bootstrap)
    await act(async () => {
      window.turnstile = {
        render: renderMock as NonNullable<Window["turnstile"]>["render"],
        remove: vi.fn(),
      };
      await new Promise((r) => setTimeout(r, 150));
    });

    await waitFor(() => {
      expect(renderMock).toHaveBeenCalledTimes(1);
    });
    expect(capturedOpts?.theme).toBe("dark");
    expect(typeof capturedOpts?.["error-callback"]).toBe("function");
    expect(typeof capturedOpts?.["expired-callback"]).toBe("function");

    // Simulate user completing Turnstile
    await act(async () => {
      const cb = capturedOpts?.callback as ((token: string) => void) | undefined;
      expect(cb).toBeTypeOf("function");
      cb?.("cf-token-ok");
    });

    await waitFor(() => {
      expect(verifySpy).toHaveBeenCalledWith("cf-token-ok");
      expect(ops.markSimSessionReady).toHaveBeenCalledWith("sess.9999999999.sig");
    });

    // Re-render with updated context state -> composer unlocks
    rerender(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );
    expect(screen.getByLabelText("Simulate customer reply")).not.toBeDisabled();
  });

  it("surfaces Turnstile error-callback with Retry button and survives thread switching", async () => {
    const user = userEvent.setup();
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: false,
    });
    mockUseOps.mockReturnValue(ops);

    let capturedOpts: Record<string, unknown> | undefined;
    const renderMock = vi.fn((_el: HTMLElement, opts: Record<string, unknown>) => {
      capturedOpts = opts;
      return "widget-err";
    });
    window.turnstile = {
      render: renderMock as NonNullable<Window["turnstile"]>["render"],
      remove: vi.fn(),
    };

    const { rerender } = render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    await waitFor(() => expect(renderMock).toHaveBeenCalledTimes(1));

    await act(async () => {
      const errCb = capturedOpts?.["error-callback"] as ((code?: string) => void) | undefined;
      expect(errCb).toBeTypeOf("function");
      errCb?.("110200");
    });

    expect(screen.getByRole("alert")).toHaveTextContent(/110200/);

    // Switch conversation -> Turnstile error and Retry button must NOT disappear silently
    rerender(
      <InboxComposerDeck
        conversation={{ ...BASE_CONV, id: "conv-2", awb: "DLV100002" }}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(/110200/);
    const retryBtn = screen.getByRole("button", { name: /retry verification/i });
    await user.click(retryBtn);

    await waitFor(() => expect(renderMock).toHaveBeenCalledTimes(2));
  });

  it("resets Turnstile session on 429 session turn-limit exhaustion", async () => {
    const user = userEvent.setup();
    setSimSessionToken("sess.9999999999.sig");
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: true,
    });
    mockUseOps.mockReturnValue(ops);

    vi.spyOn(api, "simulateCustomer").mockRejectedValue(
      new ApiError(429, "Simulator session turn limit reached; please re-verify captcha"),
    );

    render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    await user.type(screen.getByLabelText("Simulate customer reply"), "haan confirm");
    await user.click(screen.getByRole("button", { name: "Send as Customer" }));

    await waitFor(() => {
      expect(ops.resetSimSession).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByRole("alert")).toHaveTextContent(/verification/i);
  });

  it("supports Human Ops takeover reply and keeps Simulate Timeout usable without captcha", async () => {
    const user = userEvent.setup();
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: false,
    });
    mockUseOps.mockReturnValue(ops);

    const timeoutSpy = vi.spyOn(api, "simulateTimeout").mockResolvedValue({
      conversation_id: "conv-1",
      action: "reminder_sent",
      messages: [{ text: "Reminder sent" }],
    });
    const agentSpy = vi.spyOn(api, "sendAgentMessage").mockResolvedValue({
      id: 2,
      sender: "human_agent",
      text: "Hello from Ops",
      language: "en",
      created_at: "2026-12-27T10:05:00Z",
    });

    const { rerender } = render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    // Simulate Timeout works even before Turnstile verification
    await user.click(screen.getByRole("button", { name: "Simulate Timeout" }));
    await waitFor(() => expect(timeoutSpy).toHaveBeenCalledWith("conv-1"));

    // Human-owned thread switches to Human Ops composer and sends agent message
    rerender(
      <InboxComposerDeck
        conversation={{ ...BASE_CONV, owner: "human" }}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    const opsTextarea = screen.getByLabelText("Send message as Human Ops Agent");
    expect(opsTextarea).not.toBeDisabled();
    await user.type(opsTextarea, "Hello from Ops");
    await user.click(screen.getByRole("button", { name: "Send as Ops" }));

    await waitFor(() => expect(agentSpy).toHaveBeenCalledWith("conv-1", "Hello from Ops"));
  });

  it("quick-chip click sends simulated message and displays committed TMS actions", async () => {
    const user = userEvent.setup();
    mockUseOps.mockReturnValue(
      makeOpsState({
        health: { status: "ok", version: "1.0.0", captcha_enabled: false },
      }),
    );
    const simSpy = vi.spyOn(api, "simulateCustomer").mockResolvedValue({
      conversation_id: "conv-1",
      messages: [{ text: "Confirmed!" }],
      fsm_state: "RESOLVED",
      status: "resolved",
      outcome_action: "reattempt",
      tms_actions_committed: ["reattempt"],
    });

    render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: "haan confirm" }));
    await waitFor(() => {
      expect(simSpy).toHaveBeenCalledWith("conv-1", "haan confirm");
      expect(screen.getByText("Committed TMS: reattempt")).toBeInTheDocument();
    });
  });

  it("locks eval conversations as strictly read-only", () => {
    mockUseOps.mockReturnValue(
      makeOpsState({
        health: { status: "ok", version: "1.0.0", captcha_enabled: false },
      }),
    );

    render(
      <InboxComposerDeck
        conversation={{ ...BASE_CONV, is_eval: true }}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("Simulate customer reply")).toBeDisabled();
    expect(screen.getByRole("button", { name: "STOP" })).toBeDisabled();
  });

  it("resets Turnstile on 401 but preserves valid session on unrelated 500 errors", async () => {
    const user = userEvent.setup();
    setSimSessionToken("sess.9999999999.sig");
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: true,
    });
    mockUseOps.mockReturnValue(ops);

    const simSpy = vi
      .spyOn(api, "simulateCustomer")
      .mockRejectedValueOnce(new ApiError(500, "Temporary LLM hiccup"))
      .mockRejectedValueOnce(new ApiError(401, "Expired X-Sim-Session token"));

    render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    const input = screen.getByLabelText("Simulate customer reply");
    await user.type(input, "kal bhej do");
    await user.click(screen.getByRole("button", { name: "Send as Customer" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Temporary LLM hiccup");
    });
    expect(ops.resetSimSession).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Send as Customer" }));
    await waitFor(() => {
      expect(simSpy).toHaveBeenCalledTimes(2);
      expect(ops.resetSimSession).toHaveBeenCalledTimes(1);
    });
  });

  it("shows explicit configuration alert when VITE_TURNSTILE_SITE_KEY is missing", () => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "");
    mockUseOps.mockReturnValue(
      makeOpsState({
        health: { status: "ok", version: "1.0.0", captcha_enabled: true },
        simSessionReady: false,
      }),
    );

    render(
      <InboxComposerDeck
        conversation={BASE_CONV}
        togglingOwner={false}
        onTakeOver={vi.fn()}
        onTurnComplete={vi.fn()}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(/VITE_TURNSTILE_SITE_KEY/);
  });
});
