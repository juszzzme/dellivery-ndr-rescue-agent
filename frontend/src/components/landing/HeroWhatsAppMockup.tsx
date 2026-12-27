import { Check, CheckCheck, ShieldCheck, Signal, Wifi } from "lucide-react";
import { OpsAvatar } from "@/components/inbox/OpsAvatar";

interface DemoMsg {
  id: string;
  from: "ai" | "buyer";
  text: string;
  time: string;
  badge?: string;
}

const ENGLISH_RESCUE_FLOW: readonly DemoMsg[] = [
  {
    id: "m1",
    from: "ai",
    text: "Hi Aarav, we missed delivering your Wakefit order (Memory Foam Pillow · COD ₹1,899). Would you like to pick a new delivery slot or switch to Prepaid?",
    time: "10:14 AM",
  },
  {
    id: "m2",
    from: "buyer",
    text: "Please try tomorrow evening after 6 PM. I'll keep cash ready.",
    time: "10:15 AM",
  },
  {
    id: "m3",
    from: "ai",
    text: "Got it — please reply YES to confirm COD reattempt for tomorrow (Mon, 28 Dec) evening slot.",
    time: "10:15 AM",
  },
  {
    id: "m4",
    from: "buyer",
    text: "Yes, confirmed!",
    time: "10:16 AM",
  },
  {
    id: "m5",
    from: "ai",
    text: "Confirmed! Your reattempt for Mon evening is locked in with our Gurugram hub.",
    time: "10:16 AM",
    badge: "TMS Updated · Reattempt",
  },
];

/**
 * Smartphone chassis + clean single English WhatsApp NDR rescue conversation preview
 * inspired by great-ui-mobile-mockup, calibrated to pitch-black obsidian & silver.
 */
export function HeroWhatsAppMockup() {
  return (
    <div className="relative mx-auto w-full max-w-[336px] select-none">
      {/* Subtle silver ambient rim behind chassis */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -inset-3 rounded-[48px] bg-gradient-to-b from-white/[0.08] via-white/[0.02] to-transparent blur-xl"
      />

      {/* Titanium/Obsidian Smartphone Chassis */}
      <div className="relative rounded-[42px] border border-white/18 bg-[#0b0c10] p-[9px] shadow-[0_28px_80px_rgba(0,0,0,0.85),inset_0_1px_0_rgba(255,255,255,0.22)]">
        {/* Side Hardware Buttons */}
        <span
          aria-hidden="true"
          className="absolute top-24 -left-[2px] h-9 w-[2px] rounded-l bg-white/25"
        />
        <span
          aria-hidden="true"
          className="absolute top-36 -left-[2px] h-9 w-[2px] rounded-l bg-white/25"
        />
        <span
          aria-hidden="true"
          className="absolute top-28 -right-[2px] h-12 w-[2px] rounded-r bg-white/25"
        />

        {/* Inner Display Screen */}
        <div className="overflow-hidden rounded-[34px] border border-white/10 bg-[#08090c]">
          {/* iOS-style Status Bar + Dynamic Island */}
          <div className="flex items-center justify-between bg-[#0d0e13] px-5 pt-2.5 pb-1.5 text-[11px] font-medium text-[#d4d7de]">
            <span className="font-tech">9:41</span>
            <span
              aria-hidden="true"
              className="h-[18px] w-[78px] rounded-full border border-white/10 bg-black"
            />
            <span className="flex items-center gap-1 text-[#c4c8d2]">
              <Signal className="size-3" aria-hidden="true" />
              <Wifi className="size-3" aria-hidden="true" />
              <span className="inline-block h-2.5 w-4 rounded-[3px] border border-white/40 p-[1px]">
                <span className="block h-full w-3/4 rounded-[1px] bg-white/80" />
              </span>
            </span>
          </div>

          {/* WhatsApp-style Business Header */}
          <div className="flex items-center justify-between gap-2 border-b border-white/[0.08] bg-[#101218] px-3.5 py-2.5">
            <div className="flex min-w-0 items-center gap-2.5">
              <OpsAvatar role="bot" size="sm" className="size-8" />
              <div className="min-w-0 text-left">
                <div className="flex items-center gap-1">
                  <span translate="no" className="truncate text-[13px] font-semibold text-white">
                    Dellivery Assist
                  </span>
                  <ShieldCheck
                    className="size-3.5 shrink-0 text-[var(--status-emerald)]"
                    aria-hidden="true"
                  />
                </div>
                <p className="text-[11px] text-[var(--ink-muted)]">Official Rescue Bot · IST</p>
              </div>
            </div>
            <span className="font-tech shrink-0 rounded-full border border-white/10 bg-white/[0.05] px-2 py-0.5 text-[10px] text-[var(--ink-secondary)]">
              DLV-94821
            </span>
          </div>

          {/* Chat Thread */}
          <div className="space-y-2.5 bg-[#07080b] px-3 py-3.5 text-left">
            <div className="flex justify-center">
              <span className="font-tech rounded-full border border-white/[0.07] bg-[#111218] px-2.5 py-0.5 text-[10px] text-[var(--ink-low)]">
                Today · Attempt #1 Failed
              </span>
            </div>

            {ENGLISH_RESCUE_FLOW.map((msg) => {
              const isBuyer = msg.from === "buyer";
              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${isBuyer ? "items-end" : "items-start"}`}
                >
                  <div
                    className={
                      isBuyer
                        ? "max-w-[84%] rounded-2xl rounded-tr-sm border border-[var(--status-emerald)]/25 bg-[#12201b] px-3 py-2 text-[12px] leading-[1.45] text-[#eef6f2]"
                        : "silver-rim max-w-[88%] rounded-2xl rounded-tl-sm border border-white/10 bg-[#121319] px-3 py-2 text-[12px] leading-[1.45] text-[#e4e6ec]"
                    }
                  >
                    <p>{msg.text}</p>
                    {msg.badge && (
                      <div className="mt-1.5 inline-flex items-center gap-1 rounded-md border border-[var(--status-emerald)]/30 bg-[var(--status-emerald-bg)] px-2 py-0.5 text-[10.5px] font-medium text-[var(--status-emerald)]">
                        <Check className="size-3" aria-hidden="true" />
                        <span>{msg.badge}</span>
                      </div>
                    )}
                    <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-white/45">
                      <span className="font-tech">{msg.time}</span>
                      {isBuyer && (
                        <CheckCheck
                          className="size-3 text-[var(--status-emerald)]"
                          aria-hidden="true"
                        />
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Static WhatsApp-style Bottom Bar */}
          <div className="flex items-center gap-2 border-t border-white/[0.07] bg-[#0e1015] px-3 py-2.5">
            <div className="flex-1 rounded-full border border-white/10 bg-[#161820] px-3 py-1.5 text-left text-[11.5px] text-[var(--ink-low)]">
              Reply or send STOP to opt out…
            </div>
            <span
              aria-hidden="true"
              className="grid size-7 shrink-0 place-items-center rounded-full bg-[var(--status-emerald)]/20 text-[var(--status-emerald)]"
            >
              <Check className="size-3.5" />
            </span>
          </div>

          {/* Home Indicator */}
          <div className="flex justify-center bg-[#0e1015] pb-2 pt-0.5">
            <span aria-hidden="true" className="h-1 w-24 rounded-full bg-white/25" />
          </div>
        </div>
      </div>
    </div>
  );
}
