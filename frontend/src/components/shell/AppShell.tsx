import { useState } from "react";
import { Outlet } from "react-router-dom";
import { AlertCircle, Loader2 } from "lucide-react";
import { BrandConfigModal } from "@/components/modals/BrandConfigModal";
import { CreateSandboxNdrModal } from "@/components/modals/CreateSandboxNdrModal";
import { CommandMenu } from "@/components/shell/CommandMenu";
import { TopBar } from "@/components/shell/TopBar";
import { OpsProvider, useOps } from "@/context/OpsContext";

function AppShellInner() {
  const { wakingBackend, backendError } = useOps();
  const [createOpen, setCreateOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [brandModalOpen, setBrandModalOpen] = useState(false);

  return (
    <div className="flex h-svh w-full flex-col overflow-hidden bg-black text-[var(--ink-primary)]">
      <TopBar onOpenCreateNdr={() => setCreateOpen(true)} />

      {wakingBackend && (
        <div
          role="status"
          aria-live="polite"
          className="flex shrink-0 items-center gap-2 border-b border-[var(--status-amber)]/30 bg-[var(--status-amber-bg)] px-5 py-2 text-xs text-[var(--status-amber)]"
        >
          <Loader2 className="size-3.5 shrink-0 animate-spin" aria-hidden="true" />
          <span>
            Waking backend server on Render Free… this takes ~15 seconds on first visit.
          </span>
        </div>
      )}

      {!wakingBackend && backendError && (
        <div
          role="alert"
          aria-live="polite"
          className="flex shrink-0 items-center gap-2 border-b border-[var(--status-red)]/30 bg-[var(--status-red-bg)] px-5 py-2 text-xs text-[var(--status-red)]"
        >
          <AlertCircle className="size-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">
            Backend unreachable ({backendError}). Ensure FastAPI is running or check{" "}
            <code className="font-tech">VITE_API_BASE_URL</code>.
          </span>
        </div>
      )}

      <main className="min-h-0 flex-1 overflow-hidden">
        <Outlet />
      </main>

      <CreateSandboxNdrModal open={createOpen} onOpenChange={setCreateOpen} />
      <BrandConfigModal open={brandModalOpen} onOpenChange={setBrandModalOpen} />
      <CommandMenu
        open={commandOpen}
        onOpenChange={setCommandOpen}
        onOpenCreateNdr={() => setCreateOpen(true)}
        onOpenBrandModal={() => setBrandModalOpen(true)}
      />
    </div>
  );
}

export function AppShell() {
  return (
    <OpsProvider pollingEnabled>
      <AppShellInner />
    </OpsProvider>
  );
}
