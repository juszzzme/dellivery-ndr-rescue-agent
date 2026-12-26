interface ModernMenuButtonProps {
  open: boolean;
  onClick: () => void;
  controlsId: string;
}

/**
 * Modern minimalist 2-bar staggered hamburger icon that smoothly morphs into a balanced X
 * using pure GPU transforms (replaces generic static Menu icon).
 */
export function ModernMenuButton({ open, onClick, controlsId }: ModernMenuButtonProps) {
  return (
    <button
      type="button"
      aria-expanded={open}
      aria-controls={controlsId}
      aria-label={open ? "Close menu" : "Open menu"}
      onClick={onClick}
      className="relative flex size-10 cursor-pointer items-center justify-center rounded-xl border border-line bg-wash/70 text-ink transition-colors hover:border-line-strong hover:bg-wash focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flame lg:hidden"
    >
      <span className="relative flex h-3.5 w-4.5 flex-col items-end justify-between" aria-hidden="true">
        <span
          className={`block h-[1.75px] rounded-full bg-current transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] ${
            open ? "w-4.5 translate-y-[6px] rotate-45" : "w-4.5"
          }`}
        />
        <span
          className={`block h-[1.75px] rounded-full bg-current transition-[transform,opacity,width] duration-250 ease-[cubic-bezier(0.16,1,0.3,1)] ${
            open ? "w-4.5 opacity-0 scale-x-0" : "w-3 opacity-85"
          }`}
        />
        <span
          className={`block h-[1.75px] rounded-full bg-current transition-[transform,width] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] ${
            open ? "w-4.5 -translate-y-[6px] -rotate-45" : "w-3.5"
          }`}
        />
      </span>
    </button>
  );
}
