import { Link } from "react-router-dom";
import { ArrowUpRight, Check } from "lucide-react";
import { FlameButton, Frame, Reveal, SectionDivider } from "@/components/landing/FourteenKit";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingHowAndEngineered } from "@/components/landing/LandingHowAndEngineered";
import { LandingNavbar } from "@/components/landing/LandingNavbar";
import { LandingProblem } from "@/components/landing/LandingProblem";
import { LandingSolution } from "@/components/landing/LandingSolution";
import { ScrollProgressRail } from "@/components/landing/ScrollProgressRail";

const SIMPLE_NAV_PILLS = [
  { to: "/overview", label: "Dashboard", sub: "Metrics & alerts" },
  { to: "/inbox", label: "Inbox", sub: "Live chats & simulator" },
  { to: "/ndr", label: "Shipments", sub: "Failed delivery queue" },
  { to: "/brands", label: "Brand Rules", sub: "Tone & policies" },
] as const;

export function LandingPage() {
  return (
    <div className="paper-grain min-h-svh text-ink">
      <ScrollProgressRail />

      <a
        href="#landing-main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-xl focus:bg-ink focus:px-5 focus:py-2.5 focus:text-sm focus:text-paper"
      >
        Skip to content
      </a>

      <Frame>
        <LandingNavbar />

        <main id="landing-main">
          {/* Hero — Exact Fourteen typography & terracotta CTA, NO horizontal carousel */}
          <section
            id="top"
            aria-labelledby="hero-title"
            className="relative overflow-hidden pb-14 pt-14 text-center md:pb-20 md:pt-24"
          >
            <div className="relative mx-auto flex max-w-[960px] flex-col items-center px-5 sm:px-6">
              <p className="mb-7 inline-flex items-center gap-2 rounded-full border border-line-strong bg-card px-4 py-1.5 text-[12px] font-medium text-ink-mid">
                <span aria-hidden="true" className="size-1.5 rounded-full bg-good" />
                Gurugram Ops Pilot · 4 Indian Languages
              </p>

              <h1
                id="hero-title"
                className="font-serif text-[clamp(2.5rem,0.9rem+5.2vw,5rem)] leading-[1.18] tracking-tight"
              >
                <span className="silver-headline block pb-1.5 text-balance">
                  Stop losing COD orders
                </span>
                <em className="mt-0.5 block text-balance font-normal italic text-[#c4c8d2]">
                  to silent RTO
                </em>
              </h1>

              <p className="text-pretty mt-6 max-w-[38rem] text-[clamp(1.05rem,1rem+0.3vw,1.2rem)] leading-[1.6] text-ink-mid">
                An AI delivery-rescue engine and operator control for Dellivery.{" "}
                <strong className="font-medium text-ink">
                  Recover failed deliveries and safely write updates to your TMS.
                </strong>
              </p>

              <div className="mt-9 flex w-full flex-col items-center justify-center gap-3 sm:w-auto sm:flex-row">
                <FlameButton to="/inbox" arrow className="w-full sm:w-auto">
                  Open Inbox
                </FlameButton>
              </div>

              <ul className="mt-6 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-[13px] text-ink-mid">
                {["Zero raw PII to LLMs", "IST non-Sunday guard", "Crash-safe idempotent TMS"].map(
                  (item) => (
                    <li key={item} className="flex items-center gap-1.5">
                      <Check className="size-3.5 text-good" strokeWidth={2.8} aria-hidden="true" />
                      {item}
                    </li>
                  ),
                )}
              </ul>

              {/* 4 Simple, Understandable Workspace Links with silver spotlight */}
              <Reveal delayMs={100} className="mt-12 w-full max-w-[840px]">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {SIMPLE_NAV_PILLS.map((item) => (
                    <SpotlightCard
                      key={item.to}
                      className="rounded-2xl border border-line bg-card transition-transform duration-200 hover:-translate-y-0.5"
                    >
                      <Link
                        to={item.to}
                        className="group flex items-center justify-between rounded-2xl px-4 py-3.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <div className="min-w-0">
                          <div className="truncate text-[14px] font-semibold text-ink">
                            {item.label}
                          </div>
                          <div className="truncate text-[13px] text-ink-low">{item.sub}</div>
                        </div>
                        <ArrowUpRight
                          className="size-4 shrink-0 text-ink-low transition-transform duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-ink"
                          aria-hidden="true"
                        />
                      </Link>
                    </SpotlightCard>
                  ))}
                </div>
              </Reveal>
            </div>
          </section>

          <SectionDivider />
          <LandingProblem />
          <SectionDivider delaySec={-2.5} />
          <LandingSolution />
          <SectionDivider delaySec={-5} />
          <LandingHowAndEngineered />
          <SectionDivider delaySec={-1.5} />
        </main>

        <LandingFooter />
      </Frame>
    </div>
  );
}
