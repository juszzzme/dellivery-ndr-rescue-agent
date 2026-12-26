import { useEffect, useState } from "react";
import { api } from "@/api/client";
import type { BrandConfigOut } from "@/api/types";
import { BrandPolicyForm } from "@/components/brands/BrandPolicyForm";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface BrandConfigModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function BrandConfigModal({ open, onOpenChange }: BrandConfigModalProps) {
  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [selectedName, setSelectedName] = useState("default");

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    api
      .listBrands(controller.signal)
      .then((list) => {
        setBrands(list);
        setSelectedName((prev) =>
          list.some((b) => b.brand_name === prev) ? prev : (list[0]?.brand_name ?? "default"),
        );
      })
      .catch(() => setBrands([]));
    return () => controller.abort();
  }, [open]);

  const active = brands.find((b) => b.brand_name === selectedName) ?? brands[0] ?? null;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85svh] overflow-y-auto overscroll-contain sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Edit brand rules</DialogTitle>
          <DialogDescription>
            Adjust tone, allowed actions, languages, or reminder caps without leaving your thread.
          </DialogDescription>
        </DialogHeader>

        {brands.length > 0 && (
          <div className="space-y-1.5">
            <label htmlFor="modal-brand-select" className="text-xs font-medium text-[var(--ink-secondary)]">
              Select Brand Policy
            </label>
            <select
              id="modal-brand-select"
              value={selectedName}
              onChange={(e) => setSelectedName(e.target.value)}
              className="h-9 w-full rounded-md border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 text-xs text-[var(--ink-primary)]"
            >
              {brands.map((b) => (
                <option key={b.brand_name} value={b.brand_name}>
                  {b.brand_name}
                </option>
              ))}
            </select>
          </div>
        )}

        {active && (
          <BrandPolicyForm
            brand={active}
            onSaved={(updated) =>
              setBrands((prev) =>
                prev.map((b) => (b.brand_name === updated.brand_name ? updated : b)),
              )
            }
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
