import { Link } from "react-router-dom";
import { RefreshCw, Settings, Sliders } from "lucide-react";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import { useOps } from "@/context/OpsContext";
import { useOpsPersona } from "@/lib/avatars";

/**
 * Bottom-pinned Ops-in-charge profile switcher + Inbox Preferences popover
 * for the collapsible Inbox Views sidebar.
 */
export function InboxSettingsFooter() {
  const { includeEval, setIncludeEval, syncing, syncNow } = useOps();
  const { persona, cyclePersona } = useOpsPersona();

  return (
    <div className="shrink-0 border-t border-[var(--border-hairline)] bg-[#060608] p-2.5">
      <div className="flex items-center justify-between gap-1.5">
        <button
          type="button"
          onClick={cyclePersona}
          title={`Ops-in-charge: ${persona.name} (${persona.role}) — click to switch shift profile`}
          className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 rounded-lg px-1.5 py-1 text-left transition-colors hover:bg-white/[0.05] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <OpsAvatar role="human" persona={persona} size="sm" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12px] font-medium leading-tight text-[var(--ink-primary)]">
              {persona.name}
            </p>
            <p className="truncate text-[11px] leading-tight text-[var(--ink-low)]">
              {persona.role}
            </p>
          </div>
        </button>

        <Popover>
          <PopoverTrigger asChild>
            <button
              type="button"
              aria-label="Inbox settings"
              className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg text-[var(--ink-muted)] transition-colors hover:bg-white/[0.06] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <Settings className="size-4" aria-hidden="true" />
            </button>
          </PopoverTrigger>
          <PopoverContent align="start" side="top" className="w-64 space-y-3 p-3.5">
            <div className="border-b border-[var(--border-hairline)] pb-2">
              <p className="text-[13px] font-semibold text-[var(--ink-primary)]">
                Inbox preferences
              </p>
              <p className="text-[12px] text-[var(--ink-muted)]">
                Quick controls for this shift desk.
              </p>
            </div>

            <label className="flex cursor-pointer items-center justify-between gap-3 text-[13px] text-[var(--ink-secondary)]">
              <span>Show Eval Runs</span>
              <Switch
                checked={includeEval}
                onCheckedChange={setIncludeEval}
                aria-label="Show Eval Runs in Inbox"
              />
            </label>

            <button
              type="button"
              disabled={syncing}
              onClick={() => void syncNow()}
              className="flex w-full cursor-pointer items-center justify-between rounded-lg border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2 text-[13px] font-medium text-[var(--ink-primary)] transition-colors hover:bg-[var(--bg-hover)] disabled:opacity-50"
            >
              <span className="flex items-center gap-2">
                <RefreshCw className={`size-3.5 ${syncing ? "animate-spin" : ""}`} aria-hidden="true" />
                <span>{syncing ? "Syncing TMS…" : "Sync TMS now"}</span>
              </span>
            </button>

            <Link
              to="/brands"
              className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-[13px] text-[var(--ink-secondary)] transition-colors hover:bg-white/[0.05] hover:text-white"
            >
              <Sliders className="size-3.5" aria-hidden="true" />
              <span>Open Brand Rules</span>
            </Link>
          </PopoverContent>
        </Popover>
      </div>
    </div>
  );
}
