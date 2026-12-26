import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import {
  FlaskConical,
  Home,
  Inbox,
  LayoutDashboard,
  Package,
  Plus,
  RefreshCw,
  SlidersHorizontal,
} from "lucide-react";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from "@/components/ui/command";
import { useOps } from "@/context/OpsContext";

interface CommandMenuProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onOpenCreateNdr: () => void;
  onOpenBrandModal: () => void;
}

export function CommandMenu({
  open,
  onOpenChange,
  onOpenCreateNdr,
  onOpenBrandModal,
}: CommandMenuProps) {
  const navigate = useNavigate();
  const { syncNow, includeEval, setIncludeEval } = useOps();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onOpenChange]);

  const run = (fn: () => void) => {
    onOpenChange(false);
    fn();
  };

  return (
    <CommandDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Ops Command Menu"
      description="Jump to workspaces or execute quick NDR rescue actions."
    >
      <CommandInput placeholder="Type a workspace, action, or shortcut…" />
      <CommandList className="overscroll-contain">
        <CommandEmpty>No matching commands found.</CommandEmpty>

        <CommandGroup heading="Workspaces">
          <CommandItem onSelect={() => run(() => navigate("/overview"))}>
            <LayoutDashboard className="size-4" aria-hidden="true" />
            <span>Dashboard</span>
            <CommandShortcut>G D</CommandShortcut>
          </CommandItem>
          <CommandItem onSelect={() => run(() => navigate("/inbox"))}>
            <Inbox className="size-4" aria-hidden="true" />
            <span>Inbox</span>
            <CommandShortcut>G I</CommandShortcut>
          </CommandItem>
          <CommandItem onSelect={() => run(() => navigate("/ndr"))}>
            <Package className="size-4" aria-hidden="true" />
            <span>Shipments</span>
            <CommandShortcut>G S</CommandShortcut>
          </CommandItem>
          <CommandItem onSelect={() => run(() => navigate("/brands"))}>
            <SlidersHorizontal className="size-4" aria-hidden="true" />
            <span>Brand Rules</span>
            <CommandShortcut>G B</CommandShortcut>
          </CommandItem>
          <CommandItem onSelect={() => run(() => navigate("/"))}>
            <Home className="size-4" aria-hidden="true" />
            <span>Landing Home</span>
          </CommandItem>
        </CommandGroup>

        <CommandSeparator />

        <CommandGroup heading="Quick Actions">
          <CommandItem onSelect={() => run(onOpenCreateNdr)}>
            <Plus className="size-4" aria-hidden="true" />
            <span>Create Sandbox NDR…</span>
          </CommandItem>
          <CommandItem onSelect={() => run(onOpenBrandModal)}>
            <SlidersHorizontal className="size-4" aria-hidden="true" />
            <span>Edit Brand Rules…</span>
          </CommandItem>
          <CommandItem onSelect={() => run(() => void syncNow())}>
            <RefreshCw className="size-4" aria-hidden="true" />
            <span>Sync Open NDRs from TMS Now</span>
          </CommandItem>
          <CommandItem onSelect={() => run(() => setIncludeEval(!includeEval))}>
            <FlaskConical className="size-4" aria-hidden="true" />
            <span>{includeEval ? "Hide" : "Show"} Automated Eval Runs</span>
          </CommandItem>
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}
