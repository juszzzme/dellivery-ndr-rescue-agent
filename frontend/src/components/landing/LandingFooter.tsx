import { Link } from "react-router-dom";
import { BrandWordmark } from "@/components/landing/LandingNavbar";

const WORKSPACE_LINKS = [
  { label: "Dashboard", to: "/overview" },
  { label: "Inbox", to: "/inbox" },
  { label: "Shipments", to: "/ndr" },
  { label: "Brand Rules", to: "/brands" },
] as const;

const SECTION_LINKS = [
  { label: "Problem", href: "#problem" },
  { label: "The Solution", href: "#solution" },
  { label: "How it works", href: "#how" },
  { label: "Engineered", href: "#engineered" },
] as const;

/**
 * Normal full-width footer (no rounded box) on lifted obsidian-charcoal (#09090d),
 * topped with a permanent static 1px silver hairline (no gliding beam animation).
 */
export function LandingFooter() {
  return (
    <footer className="relative w-full bg-[#09090d]">
      {/* Static 1px silver hairline: bright in the center, fading smoothly to both sides */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-px"
        style={{
          background:
            "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(228,232,240,0.16) 22%, rgba(255,255,255,0.52) 50%, rgba(228,232,240,0.16) 78%, rgba(255,255,255,0) 100%)",
        }}
      />

      <div className="mx-auto max-w-[1100px] px-5 py-14 sm:px-8 sm:py-16">
        <div className="grid gap-10 md:grid-cols-[1.6fr_1fr_1fr]">
          {/* Column 1: Brand & IST Status */}
          <div>
            <BrandWordmark />
            <p className="mt-4 max-w-[24rem] text-[14px] leading-[1.65] text-ink-mid">
              Multilingual COD delivery recovery and crash-safe TMS orchestration for Dellivery
              operations teams.
            </p>
            <p className="mt-5 inline-flex items-center gap-2 rounded-full border border-white/10 bg-[#101016] px-3.5 py-1.5 text-[12px] font-medium text-ink-mid">
              <span aria-hidden="true" className="size-2 rounded-full bg-good" />
              Asia/Kolkata (IST) · All systems nominal
            </p>
          </div>

          {/* Column 2: Workspaces */}
          <nav aria-label="Workspaces" className="md:justify-self-center">
            <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-ink-low">
              Workspaces
            </p>
            <ul className="mt-4 space-y-2.5">
              {WORKSPACE_LINKS.map((link) => (
                <li key={link.label}>
                  <Link
                    to={link.to}
                    className="text-[14px] text-ink-mid transition-colors hover:text-white"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          {/* Column 3: Sections */}
          <nav aria-label="Page sections" className="md:justify-self-end">
            <p className="text-[12px] font-semibold uppercase tracking-[0.12em] text-ink-low">
              Sections
            </p>
            <ul className="mt-4 space-y-2.5">
              {SECTION_LINKS.map((link) => (
                <li key={link.label}>
                  <a
                    href={link.href}
                    className="text-[14px] text-ink-mid transition-colors hover:text-white"
                  >
                    {link.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="mt-12 flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.08] pt-6 text-[13px] text-ink-low">
          <p translate="no">&copy; {new Date().getFullYear()} Dellivery NDR Rescue Agent</p>
          <p className="font-tech text-[12px]">EN · Hinglish · हिन्दी · தமிழ்</p>
        </div>
      </div>
    </footer>
  );
}
