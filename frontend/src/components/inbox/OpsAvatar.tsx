import { useMemo } from "react";
import { Avatar, AvatarImage } from "@/components/ui/avatar";
import {
  getBotAvatarUri,
  getCustomerAvatarUri,
  getOpsAvatarUri,
  OPS_PERSONAS,
  type OpsPersona,
} from "@/lib/avatars";
import { cn } from "@/lib/utils";

interface OpsAvatarProps {
  role: "bot" | "human" | "customer";
  seed?: string;
  persona?: OpsPersona;
  alt?: string;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const SIZE_MAP = {
  sm: "size-7",
  md: "size-8",
  lg: "size-9",
} as const;

const RING_MAP = {
  bot: "ring-1 ring-white/20 bg-[#181922]",
  human: "ring-1 ring-[var(--status-amber)]/45 bg-[#1b1a16]",
  customer: "ring-1 ring-white/12 bg-[#17171d]",
} as const;

export function OpsAvatar({
  role,
  seed,
  persona,
  alt,
  size = "md",
  className,
}: OpsAvatarProps) {
  const src = useMemo(() => {
    if (role === "bot") return getBotAvatarUri();
    if (role === "human") return getOpsAvatarUri(persona ?? OPS_PERSONAS[0]);
    return getCustomerAvatarUri(seed ?? "customer");
  }, [role, seed, persona]);

  const label =
    alt ??
    (role === "bot"
      ? "Dellivery AI Bot"
      : role === "human"
        ? `${(persona ?? OPS_PERSONAS[0]).name} (Ops)`
        : "Customer");

  return (
    <Avatar className={cn("shrink-0 overflow-hidden", SIZE_MAP[size], RING_MAP[role], className)}>
      <AvatarImage src={src} alt={label} className="size-full object-cover" />
    </Avatar>
  );
}
