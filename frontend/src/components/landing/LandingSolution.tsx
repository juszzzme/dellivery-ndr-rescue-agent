import {
  CalendarCheck2,
  Cpu,
  Languages,
  MapPinCheck,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { Container, FlameButton, Reveal, SectionHead } from "@/components/landing/FourteenKit";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { cn } from "@/lib/utils";

const SOLUTION_CARDS = [
  {
    icon: Languages,
    label: "Multilingual rescue",
    before: "Speaks how India",
    accent: "actually texts.",
    text: "Understands English, Hinglish, Devanagari Hindi, and Tamil—then echoes the exact slot, address, or prepaid switch for explicit confirmation before committing.",
    wide: true,
  },
  {
    icon: CalendarCheck2,
    label: "IST date guard",
    before: "Never books",
    accent: "a Sunday.",
    text: "Computes valid delivery windows strictly in Asia/Kolkata (today to +3 days) and skips Sundays automatically.",
    wide: false,
  },
  {
    icon: MapPinCheck,
    label: "Pincode & privacy",
    before: "Verified pins,",
    accent: "zero raw PII.",
    text: "Checks 6-digit serviceability via TMS and tokenizes flat or unit numbers before any LLM sees the text.",
    wide: false,
  },
  {
    icon: ShieldCheck,
    label: "Idempotent outbox",
    before: "Crash-safe writes",
    accent: "to your TMS.",
    text: "Persists a deterministic Idempotency-Key intent before HTTP POST and reconciles live shipment state on timeouts or 409 conflicts.",
    wide: true,
  },
  {
    icon: UserCheck,
    label: "Human control",
    before: "Atomic",
    accent: "takeover.",
    text: "Claim any live thread in one click with Postgres row locking while STOP opt-outs stay enforced ahead of takeover.",
    wide: false,
  },
  {
    icon: Cpu,
    label: "Cost shield",
    before: "Built-in failover",
    accent: "and spend caps.",
    text: "Routes primary Sarvam 105B with automatic Gemini failover on 402/5xx errors and isolated daily budgets.",
    wide: true,
  },
] as const;

export function LandingSolution() {
  return (
    <section id="solution" className="scroll-mt-24 py-20 sm:py-28">
      <Container>
        <Reveal>
          <SectionHead
            align="left"
            pill="The solution"
            before="Automated rescue built for"
            accent="real logistics"
            description="Every conversation follows strict confirmation gates, brand policies, and crash-safe TMS write-backs—so ops teams step in only when it matters."
          />
        </Reveal>

        <div className="mt-14 grid gap-5 md:grid-cols-3">
          {SOLUTION_CARDS.map((card, index) => {
            const Icon = card.icon;
            return (
              <Reveal
                key={card.label}
                delayMs={(index % 3) * 70}
                className={cn(card.wide && "md:col-span-2")}
              >
                <SpotlightCard
                  className={cn(
                    "h-full rounded-[22px] border border-line",
                    card.wide ? "bg-card" : "bg-wash/75",
                  )}
                >
                  <article className="flex h-full flex-col justify-between p-6 sm:p-7">
                    <div>
                      <div className="flex items-center gap-3">
                        <span className="silver-rim grid size-9 shrink-0 place-items-center rounded-xl border border-line bg-wash text-[#d4d7de]">
                          <Icon className="size-4" aria-hidden="true" />
                        </span>
                        <p className="text-[12px] font-medium text-ink-low">{card.label}</p>
                      </div>
                      <h3 className="mt-5 font-serif text-[1.5rem] leading-[1.18] text-ink">
                        {card.before}
                        <em className="italic text-[#b8bcc6]"> {card.accent}</em>
                      </h3>
                      <p className="text-pretty mt-2.5 max-w-[44ch] text-[14.5px] leading-[1.65] text-ink-mid">
                        {card.text}
                      </p>
                    </div>
                  </article>
                </SpotlightCard>
              </Reveal>
            );
          })}
        </div>

        <Reveal delayMs={120}>
          <div className="mt-12 flex justify-center">
            <FlameButton to="/inbox" arrow>
              Open Live Inbox
            </FlameButton>
          </div>
        </Reveal>
      </Container>
    </section>
  );
}
