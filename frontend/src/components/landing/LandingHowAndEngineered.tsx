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

const ENGINEERED_ITEMS = [
  {
    title: "Pre-Takeover STOP Compliance",
    text: "Multilingual opt-out runs ahead of human takeover, writes TMS /opt-out immediately, sends one confirmation, and enforces permanent silence.",
  },
  {
    title: "Strict Abuse Escalation",
    text: "Profanity or abuse escalates calmly with the brand's support phone and triggers strictly zero TMS mutations.",
  },
  {
    title: "Verified Prepaid Links Only",
    text: "Surfaces payment URLs returned verbatim by TMS on COD-to-prepaid switches—never fabricates or guesses a link.",
  },
  {
    title: "Neon-Safe Smart Polling",
    text: "Ops views poll every 2.5s only while visible, pausing immediately on document.hidden so idle tabs burn zero database quota.",
  },
  {
    title: "Per-Brand Policy Studio",
    text: "Edit tone, allowed rescue actions, languages, and reminder limits live in Postgres without restarting the backend.",
  },
  {
    title: "Unified Eval & Ops Path",
    text: "Automated evaluations and live operators run the exact same orchestrator while keeping eval KPIs isolated and threads read-only.",
  },
] as const;

export function LandingHowAndEngineered() {
  return (
    <>
      {/* Cream 3-Step Panel (Exact Fourteen How.tsx) */}
      <section id="how" className="scroll-mt-24 px-2 py-20 sm:px-8 sm:py-28">
        <div className="mx-auto max-w-[1100px] rounded-[24px] bg-cream px-3 py-14 sm:rounded-[28px] sm:px-10 sm:py-20">
          <Reveal>
            <header className="mx-auto max-w-[44rem] px-2 text-center">
              <h2 className="text-balance font-serif text-[clamp(2.15rem,1.2rem+3.4vw,3.65rem)] italic leading-[1.1] tracking-tight text-ink">
                From failed attempt to rescued delivery in three steps
              </h2>
              <p className="text-pretty mx-auto mt-4 max-w-[34rem] text-[1.03rem] leading-[1.6] text-ink-mid">
                Every message, pincode check, and TMS commit stays deterministic and auditable.
              </p>
            </header>
          </Reveal>

          <ol className="mt-14 grid gap-5 lg:grid-cols-3">
            {HOW_STEPS.map((step, index) => (
              <li key={step.chip}>
                <Reveal delayMs={index * 90} className="h-full">
                  <Ring className="h-full" innerClassName="flex flex-col p-4 sm:p-5">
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
            <p aria-hidden="true" className="text-center font-serif text-5xl leading-none text-line-strong">
              &rdquo;
            </p>
            <p className="text-pretty -mt-2 border-t border-line pt-7 text-center font-serif text-[clamp(1.25rem,1rem+1.2vw,1.8rem)] leading-[1.45] text-ink">
              Zero silent mutations. Every parcel action is{" "}
              <em className="italic">confirmed by the buyer and proven in TMS.</em>
            </p>
          </Container>
        </div>
      </section>

      {/* Engineered For — 2-Column Numbered Ring Cards */}
      <SectionDivider delaySec={-3.8} />
      <section id="engineered" className="scroll-mt-24 py-20 sm:py-28">
        <Container>
          <Reveal>
            <SectionHead
              pill="Engineered for production"
              before="Built for dispatch-grade"
              accent="reliability"
              description="Hard safety invariants enforced in code, database locks, and automated chaos tests."
            />
          </Reveal>

          <ul className="mt-14 grid grid-cols-1 gap-5 md:grid-cols-2">
            {ENGINEERED_ITEMS.map((item, index) => (
              <li key={item.title}>
                <Reveal delayMs={(index % 2) * 80} className="h-full">
                  <Ring className="h-full" innerClassName="flex flex-col p-2">
                    <div className="flex h-full flex-col rounded-[16px] bg-wash px-5 py-6 sm:px-6">
                      <span className="font-tech inline-flex size-8 items-center justify-center rounded-lg border border-line bg-card text-[12px] font-semibold text-ink-mid">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <h3 className="mt-4 font-serif text-[1.4rem] leading-[1.2] text-ink">
                        {item.title}
                      </h3>
                      <p className="text-pretty mt-2.5 text-[14.5px] leading-[1.65] text-ink-mid">
                        {item.text}
                      </p>
                    </div>
                  </Ring>
                </Reveal>
              </li>
            ))}
          </ul>
        </Container>
      </section>
    </>
  );
}
