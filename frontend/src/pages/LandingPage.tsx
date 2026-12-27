import { Link } from "react-router-dom";
import { ArrowUpRight, Check } from "lucide-react";
import { FlameButton, Frame, Reveal, SectionDivider } from "@/components/landing/FourteenKit";
import { HeroAnnotationCue } from "@/components/landing/HeroAnnotationCue";
import { HeroWhatsAppMockup } from "@/components/landing/HeroWhatsAppMockup";
import { LandingFooter } from "@/components/landing/LandingFooter";
import { LandingHowAndEngineered } from "@/components/landing/LandingHowAndEngineered";
import { LandingNavbar } from "@/components/landing/LandingNavbar";
import { LandingProblem } from "@/components/landing/LandingProblem";
import { LandingSolution } from "@/components/landing/LandingSolution";
import { ScrollProgressRail } from "@/components/landing/ScrollProgressRail";
import { SpotlightCard } from "@/components/ui/spotlight-card";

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
          {/* Asymmetric Split Hero: Bigger Left-Aligned Headline + Live English WhatsApp Mockup */}
          <section
            id="top"
            aria-labelledby="hero-title"
            className="relative overflow-hidden pb-14 pt-12 md:pb-20 md:pt-20"
          >
            <div className="mx-auto max-w-[1060px] px-5 sm:px-8">
              <div className="grid items-center gap-12 lg:grid-cols-[1.22fr_0.88fr] lg:gap-10">
                {/* Left Column: Larger Left-Aligned Editorial Headline & CTA */}
                <div className="flex flex-col items-start text-left">
                  <h1
                    id="hero-title"
                    className="font-serif text-[clamp(2.85rem,1.4rem+4.7vw,5.15rem)] leading-[1.1] tracking-tight"
                  >
                    <span className="silver-headline block pb-1 text-balance">
                      Stop losing COD orders
                    </span>
                    <em className="hero-rto-sheen mt-1 block pb-1.5 text-balance font-normal italic">
                      to silent RTO
                    </em>
                  </h1>

                  <p className="text-pretty mt-6 max-w-[34rem] text-[clamp(1.05rem,0.98rem+0.32vw,1.22rem)] leading-[1.6] text-ink-mid">
                    An AI delivery-rescue engine and operator control for Dellivery.{" "}
                    <strong className="font-medium text-ink">
                      Recover failed deliveries and safely write updates to your TMS.
                    </strong>
                  </p>

                  <div className="mt-8 flex w-full flex-wrap items-center gap-4 sm:w-auto">
                    <FlameButton to="/inbox" arrow className="w-full sm:w-auto">
                      Open Inbox
                    </FlameButton>
                    <HeroAnnotationCue />
                  </div>

                  <ul className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-ink-mid">
                    {["Zero raw PII to LLMs", "IST non-Sunday guard", "Crash-safe idempotent TMS"].map(
                      (item) => (
                        <li key={item} className="flex items-center gap-1.5">
                          <Check className="size-3.5 text-good" strokeWidth={2.8} aria-hidden="true" />
                          <span>{item}</span>
                        </li>
                      ),
                    )}
                  </ul>
                </div>

                {/* Right Column: English Mobile WhatsApp NDR Rescue Preview */}
                <Reveal delayMs={80} className="w-full">
                  <HeroWhatsAppMockup />
                </Reveal>
              </div>

              {/* 4 Workspace Links Dock Anchored Intentionally Below Split Hero */}
              <Reveal delayMs={120} className="mt-14 w-full">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
        </main>
      </Frame>

      {/* Normal Full-Width Footer with Static 1px Silver Top Hairline (No Gliding Animation) */}
      <LandingFooter />
    </div>
  );
}
