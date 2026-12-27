import { Link, useLocation } from "react-router-dom";
import { PackageCheck, Plus, RefreshCw } from "lucide-react";
import { Tooltip } from "@/components/tooltip";
import { Switch } from "@/components/ui/switch";
import { CreditBellPopover } from "@/components/shell/CreditBellPopover";
import { useOps } from "@/context/OpsContext";
import { cn } from "@/lib/utils";

interface TopBarProps {
  onOpenCreateNdr: () => void;
}

export function TopBar({ onOpenCreateNdr }: TopBarProps) {
  const { pathname } = useLocation();
  const { includeEval, setIncludeEval, syncing, syncNow, health, metrics } = useOps();
  const openCount = metrics?.open_count ?? 0;

  const navLinks = [
    { to: "/overview", label: "Dashboard", shortLabel: "Dashboard", active: pathname === "/overview" },
    {
      to: "/inbox",
      label: "Inbox",
      shortLabel: "Inbox",
      active: pathname.startsWith("/inbox"),
      badge: openCount > 0 ? openCount : undefined,
    },
    { to: "/ndr", label: "NDR", shortLabel: "NDR", active: pathname.startsWith("/ndr") },
    {
      to: "/brands",
      label: "Brand Settings",
      shortLabel: "Brands",
      active: pathname.startsWith("/brands"),
    },
  ];

  return (
    <header className="shrink-0 border-b border-[var(--border-hairline)] bg-[#060608]">
      <div className="flex h-14 items-center justify-between gap-3 px-3.5 sm:px-6">
        {/* Left: Brand + Desktop Workspace Navigation */}
        <div className="flex min-w-0 items-center gap-4 lg:gap-5">
          <Link
            to="/"
            aria-label="Dellivery Home"
            className="flex shrink-0 items-center gap-2 rounded-lg text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="btn-silver grid size-7 place-items-center rounded-lg">
              <PackageCheck className="size-4" aria-hidden="true" />
            </span>
            <span translate="no" className="font-serif text-[17px] font-semibold">
              Dellivery
            </span>
          </Link>

          <nav aria-label="Primary workspace navigation" className="hidden items-center gap-1 md:flex">
            {navLinks.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                aria-current={item.active ? "page" : undefined}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  item.active
                    ? "silver-rim bg-white/[0.09] text-white"
                    : "text-[var(--ink-muted)] hover:bg-white/[0.04] hover:text-[var(--ink-primary)]",
                )}
              >
                <span>{item.label}</span>
                {item.badge !== undefined && (
                  <span className="font-tech rounded-full bg-white/[0.1] px-1.5 py-0.2 text-[11px] text-[var(--ink-secondary)]">
                    {item.badge > 99 ? "99+" : item.badge}
                  </span>
                )}
              </Link>
            ))}
          </nav>
        </div>

        {/* Right: Live status + Eval mode + crisp Bell + Sync + New NDR */}
        <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
          <span
            className="hidden items-center gap-1.5 rounded-full border border-[var(--border-hairline)] bg-[var(--paper-wash)] px-2.5 py-0.5 text-[12px] text-[var(--ink-muted)] lg:inline-flex"
            title={health ? `Backend v${health.version}` : "Connecting to backend"}
          >
            <span
              aria-hidden="true"
              className={`size-1.5 rounded-full ${
                health ? "bg-[var(--status-emerald)]" : "bg-[var(--status-amber)]"
              }`}
            />
            <span className="font-tech">{health ? "Live" : "Connecting"}</span>
          </span>

          <label
            htmlFor="toggle-eval-runs"
            className={cn(
              "hidden cursor-pointer items-center gap-2 rounded-lg border px-2.5 py-1 text-[12.5px] font-medium transition-colors select-none md:inline-flex",
              includeEval
                ? "silver-rim border-white/20 bg-white/[0.08] text-white"
                : "border-transparent text-[var(--ink-secondary)] hover:bg-white/[0.04]",
            )}
          >
            <span>Eval</span>
            <Switch
              id="toggle-eval-runs"
              checked={includeEval}
              onCheckedChange={setIncludeEval}
              aria-label="Show Eval Runs"
            />
          </label>

          <div className="flex items-center gap-1.5">
            <CreditBellPopover />

            <Tooltip content={syncing ? "Syncing TMS…" : "Sync TMS now"} side="bottom" delay={200}>
              <button
                type="button"
                onClick={() => void syncNow()}
                disabled={syncing}
                aria-label="Sync TMS now"
                className="grid size-8 cursor-pointer place-items-center rounded-full border border-white/12 bg-[#121318] text-[var(--ink-secondary)] transition-colors hover:border-white/25 hover:bg-[#1a1c24] hover:text-white disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <RefreshCw
                  className={`size-3.5 ${syncing ? "animate-spin" : ""}`}
                  aria-hidden="true"
                />
              </button>
            </Tooltip>
          </div>

          <button
            type="button"
            onClick={onOpenCreateNdr}
            className="btn-silver inline-flex h-8 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 text-[12.5px] font-medium transition-[background,border-color] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:px-3 sm:text-[13px]"
          >
            <Plus className="size-3.5" aria-hidden="true" />
            <span>New NDR</span>
          </button>
        </div>
      </div>

      {/* Effortless Mobile Navigation Bar (<768px) — zero horizontal overflow */}
      <nav
        aria-label="Mobile workspace navigation"
        className="grid grid-cols-4 gap-1 border-t border-[var(--border-hairline)] bg-[#040406] px-2 py-1.5 md:hidden"
      >
        {navLinks.map((item) => (
          <Link
            key={item.to}
            to={item.to}
            aria-current={item.active ? "page" : undefined}
            className={cn(
              "inline-flex h-8 items-center justify-center gap-1 rounded-lg px-1.5 text-[12px] font-medium transition-colors",
              item.active
                ? "silver-rim bg-white/[0.1] text-white"
                : "text-[var(--ink-muted)] hover:bg-white/[0.04] hover:text-white",
            )}
          >
            <span className="truncate">{item.shortLabel}</span>
            {item.badge !== undefined && (
              <span className="font-tech rounded-full bg-white/[0.12] px-1 text-[10px] text-[var(--ink-secondary)]">
                {item.badge > 99 ? "99+" : item.badge}
              </span>
            )}
          </Link>
        ))}
      </nav>
    </header>
  );
}
