export interface EngineeredItem {
  num: string;
  tag: string;
  title: string;
  text: string;
}

export const ENGINEERED_ITEMS: readonly EngineeredItem[] = [
  {
    num: "01",
    tag: "Compliance",
    title: "Pre-Takeover STOP Compliance",
    text: "Multilingual opt-out runs ahead of human takeover, writes TMS /opt-out immediately, sends one confirmation, and enforces permanent silence.",
  },
  {
    num: "02",
    tag: "Safety Guard",
    title: "Strict Abuse Escalation",
    text: "Profanity or abuse escalates calmly with the brand's support phone and triggers strictly zero TMS mutations.",
  },
  {
    num: "03",
    tag: "Payments",
    title: "Verified Prepaid Links Only",
    text: "Surfaces payment URLs returned verbatim by TMS on COD-to-prepaid switches—never fabricates or guesses a link.",
  },
  {
    num: "04",
    tag: "Quota Hygiene",
    title: "Neon-Safe Smart Polling",
    text: "Ops views poll every 2.5s only while visible, pausing immediately on document.hidden so idle tabs burn zero database quota.",
  },
  {
    num: "05",
    tag: "Control",
    title: "Per-Brand Policy Studio",
    text: "Edit tone, allowed rescue actions, languages, and reminder limits live in Postgres without restarting the backend.",
  },
  {
    num: "06",
    tag: "Parity",
    title: "Unified Eval & Ops Path",
    text: "Automated evaluations and live operators run the exact same orchestrator while keeping eval KPIs isolated and threads read-only.",
  },
] as const;
