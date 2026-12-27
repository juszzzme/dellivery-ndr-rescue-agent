import { useEffect, useState, type ComponentType } from "react";
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  GitBranch,
  Link2,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { ENGINEERED_ITEMS } from "@/components/landing/engineeredItems";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { cn } from "@/lib/utils";

const ITEM_ICONS: Record<string, ComponentType<{ className?: string; "aria-hidden"?: boolean }>> = {
  "01": ShieldCheck,
  "02": ShieldAlert,
  "03": Link2,
  "04": Activity,
  "05": SlidersHorizontal,
  "06": GitBranch,
};

/**
 * Curved orbital-arc showcase with redesigned single-border obsidian cards:
 * 1px hairline border, top-edge silver specular highlight, subtle center radial sheen,
 * and keyboard / dot / arrow navigation.
 */
export function EngineeredOrbitalCarousel() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const total = ENGINEERED_ITEMS.length;

  const step = (delta: number) => {
    setActive((prev) => (prev + delta + total) % total);
  };

  useEffect(() => {
    if (paused) return;
    if (
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }
    const timer = window.setInterval(() => {
      setActive((prev) => (prev + 1) % total);
    }, 5400);
    return () => window.clearInterval(timer);
  }, [paused, total]);

  const relativeOffset = (idx: number) => {
    let diff = idx - active;
    if (diff > total / 2) diff -= total;
    if (diff < -total / 2) diff += total;
    return diff;
  };

  return (
    <div
      role="region"
      aria-roledescription="carousel"
      aria-label="Production engineering guarantees"
      tabIndex={0}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") step(1);
        if (e.key === "ArrowLeft") step(-1);
      }}
      className="space-y-6 rounded-2xl outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {/* Orbital Arc Stage with Soft Obsidian Edge Fades */}
      <div className="relative mx-auto h-[312px] w-full overflow-hidden sm:h-[324px]">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 left-0 z-30 hidden w-20 bg-gradient-to-r from-black to-transparent sm:block"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 z-30 hidden w-20 bg-gradient-to-l from-black to-transparent sm:block"
        />

        {ENGINEERED_ITEMS.map((item, idx) => {
          const offset = relativeOffset(idx);
          const visible = Math.abs(offset) <= 1;
          const isCenter = offset === 0;
          const translateX = offset * 84;
          const translateY = Math.abs(offset) * 24;
          const rotateDeg = offset * 6.5;
          const scale = isCenter ? 1 : 0.88;
          const Icon = ITEM_ICONS[item.num] ?? ShieldCheck;

          return (
            <div
              key={item.num}
              aria-hidden={!isCenter}
              onClick={() => !isCenter && setActive(idx)}
              style={{
                transform: `translate3d(calc(-50% + ${translateX}%), ${translateY}px, 0) rotate(${rotateDeg}deg) scale(${scale})`,
                opacity: visible ? (isCenter ? 1 : 0.42) : 0,
                zIndex: isCenter ? 20 : visible ? 10 : 0,
              }}
              className={cn(
                "absolute top-3 left-1/2 w-[92%] max-w-[448px] transition-[transform,opacity] duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] sm:w-[440px]",
                visible ? "pointer-events-auto" : "pointer-events-none",
                !isCenter && "cursor-pointer hover:opacity-70",
              )}
            >
              <SpotlightCard
                className={cn(
                  "relative overflow-hidden rounded-[20px] border bg-[#0b0b10] transition-[border-color,box-shadow] duration-300",
                  isCenter
                    ? "border-white/22 shadow-[0_24px_56px_rgba(0,0,0,0.78)]"
                    : "border-white/10",
                )}
              >
                {/* Top-edge silver specular hairline (bright center, soft fade to edges) */}
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-6 top-0 h-px"
                  style={{
                    background: isCenter
                      ? "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.5) 50%, rgba(255,255,255,0) 100%)"
                      : "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.18) 50%, rgba(255,255,255,0) 100%)",
                  }}
                />
                {/* Subtle monochrome radial sheen behind active card header */}
                {isCenter && (
                  <div
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-x-0 top-0 h-28"
                    style={{
                      background:
                        "radial-gradient(68% 100% at 50% 0%, rgba(255,255,255,0.065) 0%, rgba(255,255,255,0) 100%)",
                    }}
                  />
                )}

                <article className="relative flex min-h-[258px] flex-col justify-between p-6 sm:p-7">
                  <div>
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2.5">
                        <span className="grid size-9 place-items-center rounded-xl border border-white/12 bg-white/[0.04] text-[#e2e5ec]">
                          <Icon className="size-4" aria-hidden={true} />
                        </span>
                        <span className="font-tech text-[12px] font-medium text-ink-mid">
                          {item.tag}
                        </span>
                      </div>
                      <span className="font-tech rounded-md border border-white/10 bg-white/[0.03] px-2 py-0.5 text-[11px] text-ink-low">
                        {item.num} / 0{total}
                      </span>
                    </div>

                    <h3 className="mt-5 font-serif text-[1.45rem] leading-[1.22] tracking-tight text-ink">
                      {item.title}
                    </h3>
                    <p className="text-pretty mt-3 text-[14.5px] leading-[1.65] text-ink-mid">
                      {item.text}
                    </p>
                  </div>

                  <div className="mt-6 flex items-center justify-between border-t border-white/[0.07] pt-3.5 text-[12px] text-ink-low">
                    <span className="inline-flex items-center gap-1.5">
                      <span aria-hidden="true" className="size-1.5 rounded-full bg-good/80" />
                      <span>Enforced in production</span>
                    </span>
                    <span className="font-tech text-[11px] text-ink-mid">Invariant {item.num}</span>
                  </div>
                </article>
              </SpotlightCard>
            </div>
          );
        })}
      </div>

      {/* Orbital Controls */}
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-1.5" role="tablist" aria-label="Choose orbital slide">
          {ENGINEERED_ITEMS.map((item, idx) => (
            <button
              key={item.num}
              type="button"
              role="tab"
              aria-selected={active === idx}
              aria-label={`Slide ${idx + 1}: ${item.title}`}
              onClick={() => setActive(idx)}
              className={cn(
                "h-1.5 cursor-pointer rounded-full transition-[width,background-color] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                active === idx ? "w-6 bg-white/85" : "w-1.5 bg-white/20 hover:bg-white/40",
              )}
            />
          ))}
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => step(-1)}
            aria-label="Previous guarantee"
            className="silver-rim grid size-9 cursor-pointer place-items-center rounded-full border border-white/14 bg-[#101015] text-white transition-colors hover:bg-white/[0.1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ChevronLeft className="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => step(1)}
            aria-label="Next guarantee"
            className="silver-rim grid size-9 cursor-pointer place-items-center rounded-full border border-white/14 bg-[#101015] text-white transition-colors hover:bg-white/[0.1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ChevronRight className="size-4" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  );
}
