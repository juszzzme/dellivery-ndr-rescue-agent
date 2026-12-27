import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { SpotlightCard } from "@/components/ui/spotlight-card";
import { useScrollReveal } from "@/hooks/useScrollReveal";
import { cn } from "@/lib/utils";

/** Clean full-width Landing wrapper with stretched subtle white edge shines on left & right. */
export function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="relative w-full overflow-x-clip">
      {/* Stretched subtle vertical white gradient shine on far left & right edges */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-y-[14vh] left-0 z-10 hidden w-8 sm:block"
        style={{
          background:
            "radial-gradient(100% 50% at 0% 50%, rgba(255, 255, 255, 0.085) 0%, rgba(255, 255, 255, 0.025) 45%, rgba(0, 0, 0, 0) 100%)",
        }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-y-[14vh] right-0 z-10 hidden w-8 sm:block"
        style={{
          background:
            "radial-gradient(100% 50% at 100% 50%, rgba(255, 255, 255, 0.085) 0%, rgba(255, 255, 255, 0.025) 45%, rgba(0, 0, 0, 0) 100%)",
        }}
      />
      <div className="mx-auto w-full max-w-[1180px]">{children}</div>
    </div>
  );
}

/** Thin animated 1px hairline divider separating Landing sections. */
export function SectionDivider({ delaySec = 0 }: { delaySec?: number }) {
  return (
    <div aria-hidden="true" className="mx-auto w-full max-w-[1000px] px-4 sm:px-8">
      <div className="relative h-px w-full overflow-hidden bg-gradient-to-r from-transparent via-white/15 to-transparent">
        <div
          className="section-line-beam"
          style={delaySec ? { animationDelay: `${delaySec}s` } : undefined}
        />
      </div>
    </div>
  );
}

export function Container({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("mx-auto w-full max-w-[1000px] px-4 sm:px-8", className)}>{children}</div>;
}

const primaryBtnBase =
  "btn-silver group inline-flex select-none items-center justify-center gap-2.5 whitespace-nowrap rounded-xl font-medium outline-none " +
  "transition-[background,border-color,transform] duration-150 active:translate-y-px focus-visible:ring-2 focus-visible:ring-white/60 focus-visible:ring-offset-2 focus-visible:ring-offset-black";

/** Classic Resend Pure White primary CTA on pitch-black. */
export function FlameButton({
  to,
  children,
  arrow = false,
  className,
  onClick,
}: {
  to: string;
  children: ReactNode;
  arrow?: boolean;
  className?: string;
  onClick?: () => void;
}) {
  return (
    <Link to={to} onClick={onClick} className={cn(primaryBtnBase, "h-12 px-7 text-[15px]", className)}>
      <span>{children}</span>
      {arrow && (
        <ArrowRight
          className="size-[17px] transition-transform duration-150 group-hover:translate-x-0.5"
          aria-hidden="true"
        />
      )}
    </Link>
  );
}

/** Silver-rimmed dark glass secondary button. */
export function OutlineButton({
  to,
  children,
  className,
}: {
  to: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Link
      to={to}
      className={cn(
        "silver-rim inline-flex h-10 items-center justify-center whitespace-nowrap rounded-xl border border-white/15 bg-white/[0.04] px-4 text-[14px] font-medium text-ink outline-none transition-colors hover:border-white/30 hover:bg-white/[0.08] focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      {children}
    </Link>
  );
}

/** Brushed-silver rimmed pill badge. */
export function Pill({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <p
      className={cn(
        "silver-rim inline-flex items-center rounded-full border border-white/14 bg-white/[0.04] px-3.5 py-1 text-[12px] font-medium text-[#d4d7de]",
        className,
      )}
    >
      {children}
    </p>
  );
}

/** Editorial section heading with refined borderless eyebrow and left or center alignment. */
export function SectionHead({
  pill,
  before,
  accent,
  description,
  align = "center",
  className,
}: {
  pill?: string;
  before: string;
  accent?: string;
  description: string;
  align?: "left" | "center";
  className?: string;
}) {
  const isLeft = align === "left";
  return (
    <header
      className={cn(
        "flex max-w-[44rem] flex-col",
        isLeft ? "items-start text-left" : "mx-auto items-center text-center",
        className,
      )}
    >
      {pill && (
        <p className="mb-3.5 inline-flex items-center gap-2.5 text-[12px] font-medium uppercase tracking-[0.14em] text-[#9ea3b0]">
          <span aria-hidden="true" className="h-px w-5 bg-white/35" />
          <span>{pill}</span>
        </p>
      )}
      <h2 className="silver-headline text-balance pb-1.5 font-serif text-[clamp(2.15rem,1.25rem+3.4vw,3.55rem)] leading-[1.16] tracking-tight">
        <span>{before}</span>
        {accent && <em className="italic"> {accent}</em>}
      </h2>
      <p
        className={cn(
          "text-pretty mt-4 max-w-[36rem] text-[1.03rem] leading-[1.6] text-ink-mid",
          !isLeft && "mx-auto",
        )}
      >
        {description}
      </p>
    </header>
  );
}

/** Double-hairline dark Ring card with cursor-following silver border spotlight. */
export function Ring({
  children,
  className,
  innerClassName,
}: {
  children: ReactNode;
  className?: string;
  innerClassName?: string;
}) {
  return (
    <SpotlightCard
      className={cn(
        "rounded-[24px] border border-line bg-wash/80 p-1.5 transition-transform duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-0.5",
        className,
      )}
    >
      <div className={cn("silver-rim h-full rounded-[18px] border border-line/80 bg-card", innerClassName)}>
        {children}
      </div>
    </SpotlightCard>
  );
}

/** 60fps staggered scroll-reveal wrapper (GPU transform + opacity only). */
export function Reveal({
  children,
  delayMs = 0,
  className,
}: {
  children: ReactNode;
  delayMs?: number;
  className?: string;
}) {
  const { ref, visible } = useScrollReveal<HTMLDivElement>();
  return (
    <div
      ref={ref}
      style={delayMs ? { transitionDelay: `${delayMs}ms` } : undefined}
      className={cn("reveal", visible && "reveal-visible", className)}
    >
      {children}
    </div>
  );
}
