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
    { to: "/overview", label: "Dashboard", active: pathname === "/overview" },
    {
      to: "/inbox",
      label: "Inbox",
      active: pathname.startsWith("/inbox"),
      badge: openCount > 0 ? openCount : undefined,
    },
    { to: "/ndr", label: "NDR", active: pathname.startsWith("/ndr") },
    { to: "/brands", label: "Brand Settings", active: pathname.startsWith("/brands") },
  ];

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[var(--border-hairline)] bg-[#060608] px-4 sm:px-6">
      {/* Left: Brand + Clean Top Navigation (No left rail, No search block) */}
      <div className="flex min-w-0 items-center gap-5">
        <Link
          to="/"
          aria-label="Dellivery Home"
          className="flex shrink-0 items-center gap-2 rounded-lg text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <span className="btn-silver grid size-7 place-items-center rounded-lg">
            <PackageCheck className="size-4" aria-hidden="true" />
          </span>
          <span translate="no" className="hidden font-serif text-[17px] font-semibold sm:inline">
            Dellivery
          </span>
        </Link>

        <nav aria-label="Primary workspace navigation" className="flex items-center gap-1">
          {navLinks.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              aria-current={item.active ? "page" : undefined}
              className={cn(
                "inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-[13px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                item.active
                  ? "silver-rim bg-white/[0.08] text-white"
                  : "text-[var(--ink-muted)] hover:bg-white/[0.04] hover:text-[var(--ink-primary)]",
              )}
            >
              <span>{item.label}</span>
              {item.badge !== undefined && (
                <span className="font-tech rounded-full bg-white/[0.1] px-1.5 py-0.2 text-[12px] text-[var(--ink-secondary)]">
                  {item.badge > 99 ? "99+" : item.badge}
                </span>
              )}
            </Link>
          ))}
        </nav>
      </div>

      {/* Right: Live status + Eval mode + compact utility icons + brushed silver New NDR */}
      <div className="flex shrink-0 items-center gap-2.5">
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
          className="hidden cursor-pointer items-center gap-2 rounded-lg px-1.5 py-1 text-[13px] font-medium text-[var(--ink-secondary)] select-none md:inline-flex"
        >
          <span>Eval</span>
          <Switch
            id="toggle-eval-runs"
            checked={includeEval}
            onCheckedChange={setIncludeEval}
            aria-label="Show Eval Runs"
          />
        </label>

        <div className="flex items-center gap-1">
          <CreditBellPopover />

          <Tooltip content={syncing ? "Syncing TMS…" : "Sync TMS now"} side="bottom" delay={200}>
            <button
              type="button"
              onClick={() => void syncNow()}
              disabled={syncing}
              aria-label="Sync TMS now"
              className="grid size-8 cursor-pointer place-items-center rounded-full text-[var(--ink-muted)] transition-colors hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)] disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <RefreshCw
                className={`size-4 ${syncing ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
            </button>
          </Tooltip>
        </div>

        <button
          type="button"
          onClick={onOpenCreateNdr}
          className="btn-silver inline-flex h-8 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 text-[13px] font-medium transition-[background,border-color] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <Plus className="size-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">New NDR</span>
        </button>
      </div>
    </header>
  );
}
