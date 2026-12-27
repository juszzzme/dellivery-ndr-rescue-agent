import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Plus, Shield } from "lucide-react";
import { api, ApiError, formatIstTime } from "@/api/client";
import type { BrandConfigOut } from "@/api/types";
import { BrandPolicyForm } from "@/components/brands/BrandPolicyForm";
import { Skeleton } from "@/components/ui/skeleton";

export function BrandsPage() {
  const [brands, setBrands] = useState<BrandConfigOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedName, setSelectedName] = useState<string>("default");
  const [adding, setAdding] = useState(false);
  const [newBrandName, setNewBrandName] = useState("");
  const [createErr, setCreateErr] = useState<string | null>(null);

  const loadBrands = useCallback(async (signal?: AbortSignal) => {
    try {
      const list = await api.listBrands(signal);
      setBrands(list);
      setSelectedName((prev) =>
        list.some((b) => b.brand_name === prev) ? prev : (list[0]?.brand_name ?? "default"),
      );
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") return;
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadBrands(controller.signal);
    return () => controller.abort();
  }, [loadBrands]);

  const activeBrand = brands.find((b) => b.brand_name === selectedName) ?? brands[0] ?? null;

  const handleSaved = (updated: BrandConfigOut) => {
    setBrands((prev) => {
      const exists = prev.some((b) => b.brand_name === updated.brand_name);
      return exists
        ? prev.map((b) => (b.brand_name === updated.brand_name ? updated : b))
        : [...prev, updated];
    });
    setSelectedName(updated.brand_name);
  };

  const handleCreateBrand = async (e: FormEvent) => {
    e.preventDefault();
    const clean = newBrandName.trim();
    if (!clean) return;
    setCreateErr(null);
    try {
      const created = await api.updateBrand(clean, {
        tone: "polite and concise",
        allowed_actions: ["reattempt", "address", "prepaid", "rto"],
        supported_languages: ["en", "hinglish", "hi", "ta"],
        max_reminders: 1,
        escalation_phone: "1800-123-4567",
        allow_voice_fallback: false,
      });
      handleSaved(created);
      setNewBrandName("");
      setAdding(false);
    } catch (err: unknown) {
      setCreateErr(err instanceof ApiError ? err.detail : "Could not create brand.");
    }
  };

  return (
    <div className="h-full overflow-y-auto overscroll-contain bg-black p-4 sm:p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[19px] font-semibold tracking-tight text-[var(--ink-primary)]">
              Brand Rules
            </h2>
            <p className="mt-0.5 text-[13px] text-[var(--ink-muted)]">
              Control how the AI speaks, which TMS actions it may automate, and when it hands off to human ops.
            </p>
          </div>

          <button
            type="button"
            onClick={() => setAdding((v) => !v)}
            className="btn-silver inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-[13px] font-medium"
          >
            <Plus className="size-4" aria-hidden="true" />
            <span>Add brand</span>
          </button>
        </div>

        {adding && (
          <form
            onSubmit={(e) => void handleCreateBrand(e)}
            className="silver-rim flex flex-wrap items-center gap-2.5 rounded-xl border border-white/14 bg-[#0b0b0f] p-3.5"
          >
            <input
              type="text"
              aria-label="New brand name"
              autoComplete="off"
              maxLength={80}
              value={newBrandName}
              onChange={(e) => setNewBrandName(e.target.value)}
              placeholder="Brand name (e.g. FabVibe, QuickKart…)"
              className="h-9 min-w-[200px] flex-1 rounded-lg border border-white/12 bg-[#111116] px-3 text-[13px] text-[var(--ink-primary)]"
            />
            <button
              type="submit"
              disabled={!newBrandName.trim()}
              className="btn-silver h-9 cursor-pointer rounded-lg px-4 text-[13px] font-medium disabled:opacity-50"
            >
              Create policy
            </button>
            <button
              type="button"
              onClick={() => setAdding(false)}
              className="h-9 cursor-pointer rounded-lg border border-[var(--border-hairline)] px-3.5 text-[13px] text-[var(--ink-secondary)] hover:text-white"
            >
              Cancel
            </button>
            {createErr && (
              <p className="w-full text-[13px] text-[var(--status-red)]">{createErr}</p>
            )}
          </form>
        )}

        <div className="grid gap-5 lg:grid-cols-[252px_minmax(0,1fr)]">
          {/* Brand Selector Sidebar */}
          <aside className="space-y-1.5 rounded-xl border border-[var(--border-hairline)] bg-[#08080c] p-3">
            <p className="px-2 py-1 text-[11.5px] font-medium uppercase tracking-wider text-[var(--ink-low)]">
              Configured brands ({brands.length})
            </p>
            {loading ? (
              <div className="space-y-2 p-1">
                <Skeleton className="h-12 w-full rounded-lg" />
                <Skeleton className="h-12 w-full rounded-lg" />
              </div>
            ) : (
              <div className="flex gap-2 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible lg:pb-0">
                {brands.map((b) => {
                  const active = b.brand_name === activeBrand?.brand_name;
                  return (
                    <button
                      key={b.brand_name}
                      type="button"
                      onClick={() => setSelectedName(b.brand_name)}
                      className={`flex shrink-0 cursor-pointer flex-col items-start rounded-lg px-3 py-2.5 text-left transition-colors lg:w-full ${
                        active
                          ? "silver-rim bg-white/[0.09] ring-1 ring-white/15"
                          : "hover:bg-white/[0.04]"
                      }`}
                    >
                      <div className="flex w-full items-center justify-between gap-2">
                        <span
                          translate="no"
                          className="truncate text-[13.5px] font-medium text-[var(--ink-primary)]"
                        >
                          {b.brand_name}
                        </span>
                        {b.brand_name === "default" && (
                          <span className="font-tech inline-flex items-center gap-1 rounded-full border border-[var(--border-hairline)] bg-[#111116] px-2 py-0.5 text-[11px] text-[var(--ink-muted)]">
                            <Shield className="size-3" aria-hidden="true" />
                            Fallback
                          </span>
                        )}
                      </div>
                      <span className="mt-1 truncate text-[11.5px] text-[var(--ink-muted)]">
                        {b.allowed_actions.length} actions · {b.supported_languages.length} languages
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </aside>

          {/* Policy Editor */}
          <section className="silver-rim rounded-xl border border-[var(--border-hairline)] bg-[#0a0a0e] p-4 sm:p-6">
            {activeBrand ? (
              <>
                <div className="mb-5 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-hairline)] pb-4">
                  <div>
                    <h3
                      translate="no"
                      className="text-[16px] font-semibold text-[var(--ink-primary)]"
                    >
                      {activeBrand.brand_name}
                    </h3>
                    <p className="font-tech mt-0.5 text-[12px] text-[var(--ink-muted)]">
                      Active immediately on next buyer turn · Updated {formatIstTime(activeBrand.updated_at)} IST
                    </p>
                  </div>
                </div>

                <BrandPolicyForm brand={activeBrand} onSaved={handleSaved} />
              </>
            ) : (
              <p className="text-[13px] text-[var(--ink-muted)]">
                Select a brand to edit its rules.
              </p>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
