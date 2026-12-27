import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ApiError, api } from "@/api/client";
import type { BrandConfigOut } from "@/api/types";
import { BrandsPage } from "@/pages/BrandsPage";

const BRANDS: BrandConfigOut[] = [
  {
    brand_name: "default",
    tone: "polite and concise",
    allowed_actions: ["reattempt", "address", "prepaid", "rto"],
    supported_languages: ["en", "hinglish", "hi", "ta"],
    max_reminders: 1,
    escalation_phone: "1800-123-4567",
    allow_voice_fallback: false,
    updated_at: "2026-12-27T10:00:00Z",
  },
  {
    brand_name: "Wakefit",
    tone: "warm and helpful",
    allowed_actions: ["reattempt", "address"],
    supported_languages: ["en", "hinglish"],
    max_reminders: 1,
    escalation_phone: "1800-999-0000",
    allow_voice_fallback: false,
    updated_at: "2026-12-27T11:00:00Z",
  },
];

describe("BrandsPage", () => {
  it("loads configured brands and switches policy editor when selecting another brand", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "listBrands").mockResolvedValue(BRANDS);

    render(<BrandsPage />);

    await waitFor(() => {
      expect(screen.getByText("Configured brands (2)")).toBeInTheDocument();
    });
    expect(screen.getByText("Fallback")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Wakefit/i }));
    expect(screen.getByRole("heading", { name: "Wakefit" })).toBeInTheDocument();
  });

  it("creates a new brand policy via Add brand form", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "listBrands").mockResolvedValue(BRANDS);
    const updateSpy = vi.spyOn(api, "updateBrand").mockResolvedValue({
      brand_name: "FabVibe",
      tone: "polite and concise",
      allowed_actions: ["reattempt", "address", "prepaid", "rto"],
      supported_languages: ["en", "hinglish", "hi", "ta"],
      max_reminders: 1,
      escalation_phone: "1800-123-4567",
      allow_voice_fallback: false,
      updated_at: "2026-12-27T12:00:00Z",
    });

    render(<BrandsPage />);
    await waitFor(() => expect(screen.getByText("Configured brands (2)")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /add brand/i }));
    await user.type(screen.getByLabelText("New brand name"), "FabVibe");
    await user.click(screen.getByRole("button", { name: "Create policy" }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith(
        "FabVibe",
        expect.objectContaining({ max_reminders: 1 }),
      );
      expect(screen.getByRole("heading", { name: "FabVibe" })).toBeInTheDocument();
    });
  });

  it("surfaces error when creating a brand fails", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "listBrands").mockResolvedValue(BRANDS);
    vi.spyOn(api, "updateBrand").mockRejectedValue(new ApiError(422, "Invalid brand name"));

    render(<BrandsPage />);
    await waitFor(() => expect(screen.getByText("Configured brands (2)")).toBeInTheDocument());

    await user.click(screen.getByRole("button", { name: /add brand/i }));
    await user.type(screen.getByLabelText("New brand name"), "BadBrand");
    await user.click(screen.getByRole("button", { name: "Create policy" }));

    await waitFor(() => {
      expect(screen.getByText("Invalid brand name")).toBeInTheDocument();
    });
  });
});
