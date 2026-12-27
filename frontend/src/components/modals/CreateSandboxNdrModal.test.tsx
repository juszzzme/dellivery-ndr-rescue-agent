import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, getSimSessionToken, setSimSessionToken } from "@/api/client";
import type { HealthResponse } from "@/api/types";
import { CreateSandboxNdrModal } from "@/components/modals/CreateSandboxNdrModal";

const mockUseOps = vi.fn();
const mockNavigate = vi.fn();

vi.mock("@/context/OpsContext", () => ({
  useOps: () => mockUseOps(),
}));

vi.mock("react-router-dom", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router-dom")>();
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

function makeOpsState(overrides: {
  health?: HealthResponse | null;
  simSessionReady?: boolean;
} = {}) {
  const state = {
    health:
      overrides.health !== undefined
        ? overrides.health
        : ({ status: "ok", version: "1.0.0", captcha_enabled: true } as HealthResponse),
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
  };
  return state;
}

describe("CreateSandboxNdrModal", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "0x4AAA_TEST_KEY");
    vi.spyOn(api, "listBrands").mockResolvedValue([]);
  });

  it("gates submission behind shared Turnstile when captcha_enabled=true and unlocks once verified", async () => {
    const user = userEvent.setup();
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: false,
    });
    mockUseOps.mockReturnValue(ops);

    let capturedOpts: Record<string, unknown> | undefined;
    window.turnstile = {
      render: vi.fn((_el: HTMLElement, opts: Record<string, unknown>) => {
        capturedOpts = opts;
        return "modal-widget";
      }) as NonNullable<Window["turnstile"]>["render"],
      remove: vi.fn(),
    };

    vi.spyOn(api, "verifyCaptcha").mockResolvedValue({
      session_token: "sess.9999999999.sig",
      expires_in_seconds: 1800,
      max_turns: 30,
      captcha_enabled: true,
    });
    const createSpy = vi.spyOn(api, "createSandboxNdr").mockResolvedValue({
      conversation_id: "conv-new",
      awb: "DLV999999",
      messages: [],
    });

    const onOpenChange = vi.fn();
    const { rerender } = render(
      <MemoryRouter>
        <CreateSandboxNdrModal open={true} onOpenChange={onOpenChange} />
      </MemoryRouter>,
    );

    const submitBtn = screen.getByRole("button", { name: /create sandbox ndr/i });
    expect(submitBtn).toBeDisabled();
    expect(screen.getByText(/verify once/i)).toBeInTheDocument();

    await act(async () => {
      const cb = capturedOpts?.callback as ((token: string) => void) | undefined;
      expect(cb).toBeTypeOf("function");
      cb?.("cf-modal-token");
    });

    await waitFor(() => {
      expect(ops.markSimSessionReady).toHaveBeenCalledWith("sess.9999999999.sig");
    });

    rerender(
      <MemoryRouter>
        <CreateSandboxNdrModal open={true} onOpenChange={onOpenChange} />
      </MemoryRouter>,
    );

    expect(screen.getByRole("button", { name: /create sandbox ndr/i })).not.toBeDisabled();
    await user.click(screen.getByRole("button", { name: /create sandbox ndr/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
      expect(mockNavigate).toHaveBeenCalledWith("/inbox?select=DLV999999");
    });
  });

  it("allows immediate submission when captcha_enabled=false", async () => {
    const user = userEvent.setup();
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: false },
      simSessionReady: false,
    });
    mockUseOps.mockReturnValue(ops);

    const createSpy = vi.spyOn(api, "createSandboxNdr").mockResolvedValue({
      conversation_id: "conv-2",
      awb: "DLV888888",
      messages: [],
    });

    render(
      <MemoryRouter>
        <CreateSandboxNdrModal open={true} onOpenChange={vi.fn()} />
      </MemoryRouter>,
    );

    const submitBtn = screen.getByRole("button", { name: /create sandbox ndr/i });
    expect(submitBtn).not.toBeDisabled();

    await user.click(submitBtn);
    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
      expect(mockNavigate).toHaveBeenCalledWith("/inbox?select=DLV888888");
    });
  });

  it("shows connecting state and disables submit while /healthz is null", () => {
    mockUseOps.mockReturnValue(makeOpsState({ health: null, simSessionReady: false }));

    render(
      <MemoryRouter>
        <CreateSandboxNdrModal open={true} onOpenChange={vi.fn()} />
      </MemoryRouter>,
    );

    expect(screen.getByText(/connecting to backend/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /create sandbox ndr/i })).toBeDisabled();
  });

  it("resets Turnstile session when createSandboxNdr returns 401", async () => {
    const user = userEvent.setup();
    setSimSessionToken("sess.expired.sig");
    const ops = makeOpsState({
      health: { status: "ok", version: "1.0.0", captcha_enabled: true },
      simSessionReady: true,
    });
    mockUseOps.mockReturnValue(ops);

    vi.spyOn(api, "createSandboxNdr").mockRejectedValue(
      new ApiError(401, "Expired X-Sim-Session token"),
    );

    render(
      <MemoryRouter>
        <CreateSandboxNdrModal open={true} onOpenChange={vi.fn()} />
      </MemoryRouter>,
    );

    await user.click(screen.getByRole("button", { name: /create sandbox ndr/i }));
    await waitFor(() => {
      expect(ops.resetSimSession).toHaveBeenCalledTimes(1);
      expect(screen.getByRole("alert")).toHaveTextContent(/verification/i);
    });
  });
});
