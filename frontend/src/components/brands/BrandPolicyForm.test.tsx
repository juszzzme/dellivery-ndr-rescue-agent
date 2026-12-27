import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import type { BrandConfigOut } from "@/api/types";
import { BrandPolicyForm } from "@/components/brands/BrandPolicyForm";

const BRAND: BrandConfigOut = {
  brand_name: "Wakefit",
  tone: "warm and helpful",
  allowed_actions: ["reattempt", "address", "prepaid"],
  supported_languages: ["en", "hinglish", "hi", "ta"],
  max_reminders: 1,
  escalation_phone: "1800-999-0000",
  allow_voice_fallback: false,
  updated_at: "2026-12-27T11:00:00Z",
};

describe("BrandPolicyForm", () => {
  it("saves updated tone and shows immediate-activation notice", async () => {
    const user = userEvent.setup();
    const saved: BrandConfigOut = { ...BRAND, tone: "friendly and crisp" };
    const updateSpy = vi.spyOn(api, "updateBrand").mockResolvedValue(saved);
    const onSaved = vi.fn();

    render(<BrandPolicyForm brand={BRAND} onSaved={onSaved} />);

    const toneInput = screen.getByDisplayValue("warm and helpful");
    await user.clear(toneInput);
    await user.type(toneInput, "friendly and crisp");
    await user.click(screen.getByRole("button", { name: /save/i }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        "Wakefit",
        expect.objectContaining({ tone: "friendly and crisp" }),
      );
      expect(onSaved).toHaveBeenCalledWith(saved);
      expect(screen.getByText(/Saved — active immediately on next customer turn/i)).toBeInTheDocument();
    });
  });

  it("surfaces API errors cleanly when saving fails", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "updateBrand").mockRejectedValue(new ApiError(500, "DB unavailable"));

    render(<BrandPolicyForm brand={BRAND} onSaved={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: /save/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("DB unavailable");
    });
  });
});
