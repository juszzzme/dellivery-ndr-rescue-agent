import { Check, Lock, ShieldCheck, UserCheck } from "lucide-react";

export type VisualKind =
  | "multilingual"
  | "sunday"
  | "pincode"
  | "outbox"
  | "takeover"
  | "failover"
  | "ingest"
  | "confirm"
  | "commit";

/** Clean domain-native micro-UI illustrations for Solution & How It Works cards (zero images). */
export function LandingVisual({ kind }: { kind: VisualKind }) {
  if (kind === "multilingual" || kind === "confirm") {
    return (
      <div className="flex h-full flex-col justify-center gap-2 rounded-xl border border-line bg-wash/70 p-3 text-left">
        <div className="indic-copy self-start rounded-xl rounded-tl-sm border border-line bg-card px-3 py-1.5 text-[12px] text-ink">
          कल शाम 5 बजे भेज देना
        </div>
        <div className="indic-copy self-end rounded-xl rounded-tr-sm border border-line-strong bg-card px-3 py-1.5 text-[12px] font-medium text-ink">
          Confirm: Mon 28 Dec, Evening? (Haan / Nahi)
        </div>
      </div>
    );
  }

  if (kind === "sunday") {
    const days = [
      { d: "Sat", num: "26", ok: true },
      { d: "Sun", num: "27", ok: false },
      { d: "Mon", num: "28", ok: true, active: true },
      { d: "Tue", num: "29", ok: true },
    ];
    return (
      <div className="flex h-full items-center justify-center rounded-xl border border-line bg-wash/70 p-3">
        <div className="grid w-full grid-cols-4 gap-1.5">
          {days.map((item) => (
            <div
              key={item.d}
              className={`flex flex-col items-center rounded-lg border py-2 text-center ${
                item.active
                  ? "border-primary bg-primary text-primary-foreground"
                  : !item.ok
                    ? "border-line bg-card/50 text-ink-low line-through opacity-55"
                    : "border-line bg-card text-ink"
              }`}
            >
              <span className="text-[12px] font-medium">{item.d}</span>
              <span className="font-tech mt-0.5 text-[12px] font-semibold">{item.num}</span>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (kind === "pincode") {
    return (
      <div className="flex h-full flex-col justify-center gap-2 rounded-xl border border-line bg-wash/70 p-3.5">
        <div className="flex items-center justify-between rounded-lg border border-line bg-card px-3 py-2">
          <span translate="no" className="font-tech text-[12px] font-semibold text-ink">
            122003 · Gurugram
          </span>
          <span className="inline-flex items-center gap-1 rounded-full bg-[var(--status-emerald-bg)] px-2 py-0.5 text-[12px] font-medium text-good">
            <Check className="size-3" aria-hidden="true" />
            Serviceable
          </span>
        </div>
        <p className="font-tech text-[12px] text-ink-low">
          Flat tokenized → [UNIT_1] pre-LLM
        </p>
      </div>
    );
  }

  if (kind === "outbox" || kind === "commit") {
    return (
      <div className="flex h-full flex-col justify-center gap-2 rounded-xl border border-line bg-wash/70 p-3.5">
        <div className="flex items-center justify-between text-[12px]">
          <span className="font-tech font-semibold text-ink">TMS_WRITE_COMMITTED</span>
          <span className="rounded-full bg-[var(--status-emerald-bg)] px-2 py-0.5 font-tech text-[12px] font-semibold text-good">
            200 OK
          </span>
        </div>
        <div className="truncate rounded-lg border border-line bg-card px-2.5 py-1.5 font-tech text-[12px] text-ink-mid">
          Idempotency-Key: dlv-9a4c81e0b772…
        </div>
      </div>
    );
  }

  if (kind === "takeover") {
    return (
      <div className="flex h-full flex-col justify-center gap-2 rounded-xl border border-line bg-wash/70 p-3.5">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-ink">
            <UserCheck className="size-3.5 text-ink" aria-hidden="true" />
            Human Takeover
          </span>
          <span className="rounded-full border border-line bg-card px-2 py-0.5 font-tech text-[12px] font-medium text-ink-mid">
            FOR UPDATE
          </span>
        </div>
        <p className="text-[12px] text-ink-mid">
          Bot halts mid-turn while STOP opt-outs still run first.
        </p>
      </div>
    );
  }

  if (kind === "ingest") {
    return (
      <div className="flex h-full flex-col justify-center gap-2 rounded-xl border border-line bg-wash/70 p-3.5">
        <div className="flex items-center justify-between text-[12px]">
          <span translate="no" className="font-tech font-semibold text-ink">
            DLV9001OPEN
          </span>
          <span className="font-tech text-[12px] text-ink-mid">COD_NOT_READY</span>
        </div>
        <div className="flex items-center gap-1.5 text-[12px] text-ink-mid">
          <Lock className="size-3 text-good" aria-hidden="true" />
          <span className="font-tech">9811****42</span>
          <span>· Masked on ingest</span>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col justify-center gap-2 rounded-xl border border-line bg-wash/70 p-3.5">
      <div className="flex items-center justify-between text-[12px]">
        <span className="inline-flex items-center gap-1.5 font-medium text-ink">
          <ShieldCheck className="size-3.5 text-good" aria-hidden="true" />
          Credit Shield
        </span>
        <span className="font-tech text-[12px] text-ink-mid">sarvam → gemini</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
        <div className="h-full w-3/4 rounded-full bg-primary" />
      </div>
    </div>
  );
}
