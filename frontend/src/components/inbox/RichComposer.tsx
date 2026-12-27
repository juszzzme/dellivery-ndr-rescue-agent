import type { FormEvent, ReactNode } from "react";
import { Loader2, Send } from "lucide-react";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

export interface RichComposerProps {
  name: string;
  ariaLabel: string;
  value: string;
  onChange: (next: string) => void;
  onSubmit: (e: FormEvent) => void;
  placeholder: string;
  submitLabel: string;
  disabled?: boolean;
  submitting?: boolean;
  maxLength?: number;
  accentTone: "simulator" | "human";
  footerLeft?: ReactNode;
}

/**
 * Unified rich message composer shared 1-to-1 by both Customer Simulator and Human Ops Agent.
 * Strictly calibrated to the pitch-black obsidian & brushed-silver design system.
 */
export function RichComposer({
  name,
  ariaLabel,
  value,
  onChange,
  onSubmit,
  placeholder,
  submitLabel,
  disabled = false,
  submitting = false,
  maxLength = 2000,
  accentTone,
  footerLeft,
}: RichComposerProps) {
  const canSend = !disabled && !submitting && Boolean(value.trim());

  return (
    <form
      onSubmit={onSubmit}
      className={cn(
        "rounded-xl border transition-colors",
        accentTone === "simulator"
          ? "silver-rim border-white/[0.16] bg-[#0f1014] focus-within:border-white/30"
          : "border-[var(--bubble-human-border)] bg-[#12100c] focus-within:border-[var(--status-amber)]/55",
        disabled && "opacity-60",
      )}
    >
      <div className="px-3 pt-2.5 pb-1.5">
        <Textarea
          name={name}
          aria-label={ariaLabel}
          rows={2}
          maxLength={maxLength}
          disabled={disabled || submitting}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              if (canSend) onSubmit(e);
            }
          }}
          placeholder={placeholder}
          className="min-h-[46px] max-h-28 w-full resize-none border-0 bg-transparent p-0 text-[13.5px] leading-relaxed text-[var(--ink-primary)] shadow-none placeholder:text-[var(--ink-low)] focus-visible:ring-0"
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] px-3 py-1.5 sm:py-2">
        <div className="hidden min-w-0 items-center gap-2 text-[11.5px] text-[var(--ink-low)] sm:flex">
          {footerLeft ?? <span>Enter to send · Shift+Enter for newline</span>}
        </div>

        <div className="ml-auto flex shrink-0 items-center gap-2.5">
          <span className="font-tech hidden text-[11px] text-[var(--ink-low)] sm:inline">
            {value.length}/{maxLength}
          </span>
          <button
            type="submit"
            disabled={!canSend}
            aria-label={submitLabel}
            className="btn-silver inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-[12.5px] font-medium disabled:cursor-not-allowed disabled:opacity-40"
          >
            {submitting ? (
              <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="size-3.5" aria-hidden="true" />
            )}
            <span>{submitLabel}</span>
          </button>
        </div>
      </div>
    </form>
  );
}
