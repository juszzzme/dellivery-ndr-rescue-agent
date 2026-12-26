import { Link } from "react-router-dom";
import { BrandWordmark } from "@/components/landing/LandingNavbar";

const FOOTER_COLUMNS = [
  {
    title: "Control Tower",
    links: [
      { label: "Dashboard", to: "/overview" },
      { label: "Inbox", to: "/inbox" },
      { label: "Shipments", to: "/ndr" },
      { label: "Brand Rules", to: "/brands" },
    ],
  },
  {
    title: "Overview",
    links: [
      { label: "Problem", href: "#problem" },
      { label: "The Solution", href: "#solution" },
      { label: "How it works", href: "#how" },
      { label: "Engineered", href: "#engineered" },
    ],
  },
] as const;

export function LandingFooter() {
  return (
    <footer className="px-2 pb-4 pt-10 sm:px-8 sm:pb-8 sm:pt-12">
      <div className="relative mx-auto max-w-[1100px] overflow-hidden rounded-[22px] border border-white/12 bg-wash/80 px-5 py-10 sm:rounded-[24px] sm:px-10 sm:py-12">
        {/* Subtle white gradient shine along footer top and bottom edges */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-12 top-0 h-px bg-gradient-to-r from-transparent via-white/38 to-transparent"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-24 bottom-0 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent"
        />
        <div className="grid gap-10 lg:grid-cols-[5fr_7fr]">
          <div>
            <BrandWordmark />
            <p className="mt-4 max-w-[22rem] text-[14.5px] leading-[1.6] text-ink-mid">
              Multilingual COD delivery recovery and crash-safe TMS orchestration for Dellivery
              operations teams.
            </p>
            <p className="mt-5 inline-flex items-center gap-2 rounded-full border border-line bg-card px-3.5 py-1.5 text-[12px] font-medium text-ink-mid">
              <span aria-hidden="true" className="size-2 rounded-full bg-good" />
              Asia/Kolkata (IST) · All systems nominal
            </p>
          </div>

          <div className="grid grid-cols-2 gap-x-8 gap-y-8 sm:justify-items-end">
            {FOOTER_COLUMNS.map((col) => (
              <nav key={col.title} aria-label={col.title}>
                <p className="font-serif text-[1.0625rem] text-ink">{col.title}</p>
                <ul className="mt-3.5 space-y-2.5">
                  {col.links.map((link) => (
                    <li key={link.label}>
                      {"to" in link ? (
                        <Link
                          to={link.to}
                          className="text-[14px] text-ink-mid transition-colors hover:text-ink"
                        >
                          {link.label}
                        </Link>
                      ) : (
                        <a
                          href={link.href}
                          className="text-[14px] text-ink-mid transition-colors hover:text-ink"
                        >
                          {link.label}
                        </a>
                      )}
                    </li>
                  ))}
                </ul>
              </nav>
            ))}
          </div>
        </div>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-5 text-[13px] text-ink-low">
          <p translate="no">&copy; {new Date().getFullYear()} Dellivery NDR Rescue Agent</p>
          <p className="font-tech text-[12px]">EN · Hinglish · हिन्दी · தமிழ்</p>
        </div>
      </div>
    </footer>
  );
}
