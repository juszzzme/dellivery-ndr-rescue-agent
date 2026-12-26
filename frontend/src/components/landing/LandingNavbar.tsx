import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PackageCheck } from "lucide-react";
import { FlameButton, OutlineButton } from "@/components/landing/FourteenKit";
import { ModernMenuButton } from "@/components/landing/ModernMenuButton";

const NAV_LINKS = [
  { href: "#problem", label: "Problem" },
  { href: "#solution", label: "Solution" },
  { href: "#how", label: "How it works" },
  { href: "#engineered", label: "Engineered" },
] as const;

export function BrandWordmark({ className = "" }: { className?: string }) {
  return (
    <span
      translate="no"
      className={`inline-flex items-center gap-2 font-serif text-[1.5rem] font-semibold leading-none tracking-tight text-ink ${className}`}
    >
      <span
        aria-hidden="true"
        className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground"
      >
        <PackageCheck className="size-4" />
      </span>
      Dellivery
    </span>
  );
}

export function LandingNavbar() {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <header className="sticky top-2 z-50 px-2 pt-2 sm:top-3 sm:px-5 sm:pt-3">
      <div className="relative mx-auto max-w-[1180px] overflow-hidden rounded-2xl border border-white/12 bg-card/98 shadow-[0_1px_0_rgba(255,255,255,0.06)_inset]">
        {/* Subtle white gradient specular shine along header top edge */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-white/40 to-transparent"
        />
        <div className="flex h-15 items-center justify-between gap-4 px-4 sm:h-[66px] sm:px-5">
          <a
            href="#top"
            aria-label="Dellivery home"
            className="rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <BrandWordmark />
          </a>

          <nav aria-label="Primary" className="hidden items-center gap-3 lg:flex">
            {NAV_LINKS.map((link, index) => (
              <span key={link.href} className="flex items-center gap-3">
                {index > 0 && (
                  <span aria-hidden="true" className="size-1 rounded-full bg-line-strong" />
                )}
                <a
                  href={link.href}
                  className="rounded-md px-1 text-[14px] font-medium text-ink-mid transition-colors hover:text-ink"
                >
                  {link.label}
                </a>
              </span>
            ))}
          </nav>

          <div className="hidden items-center gap-3 lg:flex">
            <span className="hidden items-center gap-2 rounded-full border border-line bg-wash px-3 py-1.5 text-[12px] font-medium text-ink-mid xl:flex">
              <span aria-hidden="true" className="size-1.5 rounded-full bg-good" />
              Gurugram Pilot · Live
            </span>
            <Link
              to="/overview"
              className="text-[14px] font-medium text-ink-mid transition-colors hover:text-ink"
            >
              Dashboard
            </Link>
            <OutlineButton to="/inbox">Open Inbox</OutlineButton>
          </div>

          <div className="flex items-center gap-2 lg:hidden">
            <ModernMenuButton
              open={open}
              onClick={() => setOpen((v) => !v)}
              controlsId="landing-mobile-menu"
            />
          </div>
        </div>

        {open && (
          <div id="landing-mobile-menu" className="border-t border-line px-4 pb-5 pt-2 lg:hidden">
            <nav aria-label="Mobile" className="flex flex-col">
              {NAV_LINKS.map((link) => (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={() => setOpen(false)}
                  className="flex h-11 items-center border-b border-line text-[15px] font-medium text-ink"
                >
                  {link.label}
                </a>
              ))}
              <div className="mt-4 grid grid-cols-2 gap-2">
                <OutlineButton to="/overview" className="w-full">
                  Dashboard
                </OutlineButton>
                <OutlineButton to="/ndr" className="w-full">
                  Shipments
                </OutlineButton>
              </div>
              <FlameButton
                to="/inbox"
                arrow
                onClick={() => setOpen(false)}
                className="mt-3 h-12 w-full text-[15px]"
              >
                Open Inbox
              </FlameButton>
            </nav>
          </div>
        )}
      </div>
    </header>
  );
}
