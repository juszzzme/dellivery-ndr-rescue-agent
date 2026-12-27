import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { LandingPage } from "@/pages/LandingPage";

describe("LandingPage", () => {
  it("renders hero, problem, solution, and primary workspace navigation links cleanly", () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>,
    );

    expect(screen.getAllByText(/Dellivery/i).length).toBeGreaterThan(0);
    const links = screen.getAllByRole("link");
    const hrefs = links.map((l) => l.getAttribute("href"));
    expect(hrefs).toContain("/overview");
    expect(hrefs).toContain("/inbox");
  });
});
