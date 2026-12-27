import { EngineeredOrbitalCarousel } from "@/components/landing/EngineeredOrbitalCarousel";
import {
  Container,
  Pill,
  Reveal,
  Ring,
  SectionDivider,
  SectionHead,
} from "@/components/landing/FourteenKit";
import { LandingVisual, type VisualKind } from "@/components/landing/LandingVisuals";

const HOW_STEPS: Array<{ chip: string; title: string; text: string; visual: VisualKind }> = [
  {
    chip: "Step 01",
    title: "Ingest & mask on arrival",
    text: "Open NDRs pull from Dellivery TMS, phone numbers mask immediately, and per-brand policies select the right Turn-0 outreach.",
    visual: "ingest",
  },
  {
    chip: "Step 02",
    title: "Confirm before mutating",
    text: "Buyers reply in English, Hinglish, Hindi, or Tamil. The engine validates IST non-Sunday slots and echoes every change for explicit yes/no.",
    visual: "confirm",
  },
  {
    chip: "Step 03",
    title: "Commit with an audit trail",
    text: "Confirmed actions write through a deterministic Idempotency-Key outbox, reconcile dropped connections, and log every step to the AWB timeline.",
    visual: "commit",
  },
];

export function LandingHowAndEngineered() {
  return (
    <>
      {/* 3-Step Panel */}
      <section id="how" className="scroll-mt-24 px-3 py-16 sm:px-8 sm:py-28">
        <div className="mx-auto max-w-[1100px] overflow-hidden rounded-[24px] bg-cream px-4 py-12 sm:rounded-[28px] sm:px-10 sm:py-20">
          <Reveal>
            <header className="mx-auto max-w-[44rem] px-1 text-center sm:px-2">
              <h2 className="text-balance font-serif text-[clamp(1.85rem,1.1rem+3.4vw,3.65rem)] italic leading-[1.12] tracking-tight text-ink">
                From failed attempt to rescued delivery in three steps
              </h2>
              <p className="text-pretty mx-auto mt-4 max-w-[34rem] text-[1.03rem] leading-[1.6] text-ink-mid">
                Every message, pincode check, and TMS commit stays deterministic and auditable.
              </p>
            </header>
          </Reveal>

          <ol className="mt-12 grid min-w-0 gap-5 lg:grid-cols-3">
            {HOW_STEPS.map((step, index) => (
              <li key={step.chip} className="min-w-0">
                <Reveal delayMs={index * 90} className="h-full min-w-0">
                  <Ring className="h-full min-w-0" innerClassName="flex min-w-0 flex-col p-4 sm:p-5">
                    <div className="h-36 overflow-hidden rounded-xl">
                      <LandingVisual kind={step.visual} />
                    </div>
                    <div className="mt-5">
                      <Pill>{step.chip}</Pill>
                    </div>
                    <h3 className="mt-3.5 text-[1.15rem] font-medium leading-snug text-ink">
                      {step.title}
                    </h3>
                    <p className="text-pretty mt-2.5 text-[14.5px] leading-[1.65] text-ink-mid">
                      {step.text}
                    </p>
                  </Ring>
                </Reveal>
              </li>
            ))}
          </ol>

          <Container className="mt-14 max-w-[42rem] px-0">
            <p
              aria-hidden="true"
              className="text-center font-serif text-5xl leading-none text-line-strong"
            >
              &rdquo;
            </p>
            <p className="text-pretty -mt-2 border-t border-line pt-7 text-center font-serif text-[clamp(1.25rem,1rem+1.2vw,1.8rem)] leading-[1.45] text-ink">
              Zero silent mutations. Every parcel action is{" "}
              <em className="italic">confirmed by the buyer and proven in TMS.</em>
            </p>
          </Container>
        </div>
      </section>

      {/* Engineered For Production — Orbital Showcase */}
      <SectionDivider delaySec={-3.8} />
      <section id="engineered" className="scroll-mt-24 py-20 sm:py-28">
        <Container>
          <Reveal>
            <SectionHead
              align="left"
              pill="Engineered for production"
              before="Built for dispatch-grade"
              accent="reliability"
              description="Hard safety invariants enforced in code, database locks, and automated chaos tests."
            />
          </Reveal>

          <div className="mt-12">
            <EngineeredOrbitalCarousel />
          </div>
        </Container>
      </section>
    </>
  );
}
