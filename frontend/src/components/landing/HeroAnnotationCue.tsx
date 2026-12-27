/**
 * Isolated subtle hand-drawn curved arrow annotation pointing to the Hero phone mockup.
 * Kept as a standalone zero-dependency component so removing it is a 1-line edit.
 */
export function HeroAnnotationCue() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none hidden select-none items-center gap-1.5 text-[#a9aeb9] lg:flex"
    >
      <span className="font-serif text-[14px] italic tracking-normal">Live NDR rescue</span>
      <svg
        width="54"
        height="26"
        viewBox="0 0 54 26"
        fill="none"
        className="shrink-0 opacity-75"
      >
        <path
          d="M2 18 C16 6, 33 4, 49 12"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeDasharray="2 0"
        />
        <path
          d="M44 7 L50 12.5 L43 15.5"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}
