import { Container, Reveal } from "@/components/landing/FourteenKit";

const PROBLEMS = [
  {
    title: "Silent COD failures flip to RTO",
    text: "Buyers miss one call or lack cash at the doorstep. Without fast, localized follow-up, healthy orders quietly return to origin at ₹180+ reverse freight.",
  },
  {
    title: "Indian addresses break rigid forms",
    text: "PG rooms, hostel gates, shop landmarks, and partial pincodes fail strict validators—sending couriers back to the same dead end twice.",
  },
  {
    title: "Manual desks drown & double-write",
    text: "Ops teams juggle spreadsheets while flaky networks cause duplicate TMS mutations, Sunday scheduling rejections, and missed STOP opt-outs.",
  },
] as const;

/** Clean 9-dot graphite mark matching the hairline-fourteen layout rhythm. */
function Dots() {
  return (
    <span aria-hidden="true" className="grid size-7 grid-cols-3 gap-[3px]">
      {Array.from({ length: 9 }, (_, i) => (
        <span key={i} className="size-[6px] rounded-full bg-line-strong" />
      ))}
    </span>
  );
}

export function LandingProblem() {
  return (
    <section id="problem" className="scroll-mt-24 py-20 sm:py-28">
      <Container>
        <Reveal>
          <header className="mx-auto max-w-[46rem] text-center">
            <h2 className="text-balance font-serif text-[clamp(2.25rem,1.2rem+3.8vw,3.9rem)] italic leading-[1.1] tracking-tight text-ink">
              Failed COD deliveries are quietly draining your margins
            </h2>
            <p className="text-pretty mx-auto mt-5 max-w-[34rem] text-[1.05rem] leading-[1.6] text-ink-mid">
              Your couriers are attempting more parcels than ever, yet avoidable RTO stays high.
              Buyers ignore generic blasts and ops desks run out of time.
            </p>
          </header>
        </Reveal>

        <ul className="mt-16 grid gap-12 md:grid-cols-3 md:gap-0">
          {PROBLEMS.map((item, index) => (
            <li
              key={item.title}
              className={`md:px-8 ${index > 0 ? "md:border-l md:border-line" : "md:pl-0"} ${
                index === PROBLEMS.length - 1 ? "md:pr-0" : ""
              }`}
            >
              <Reveal delayMs={index * 80}>
                <Dots />
                <h3 className="mt-7 text-[1.2rem] font-medium text-ink">{item.title}</h3>
                <p className="text-pretty mt-3 text-[15px] leading-[1.7] text-ink-mid">
                  {item.text}
                </p>
              </Reveal>
            </li>
          ))}
        </ul>
      </Container>
    </section>
  );
}
