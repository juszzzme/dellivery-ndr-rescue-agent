import { useEffect, useState } from "react";
import { createAvatar } from "@dicebear/core";
import { bottts, micah, pixelArtNeutral } from "@dicebear/collection";

export interface OpsPersona {
  id: string;
  name: string;
  role: string;
  seed: string;
  bg: string;
}

export const OPS_PERSONAS: readonly OpsPersona[] = [
  { id: "priya", name: "Priya Nair", role: "Ops Lead", seed: "ops-priya-nair-desk", bg: "14161e" },
  { id: "rohan", name: "Rohan Kulkarni", role: "Shift Desk", seed: "ops-rohan-kulkarni-desk", bg: "181a24" },
  { id: "ananya", name: "Ananya Menon", role: "NDR Specialist", seed: "ops-ananya-menon-desk", bg: "1c1f2b" },
  { id: "kabir", name: "Kabir Sharma", role: "Escalations", seed: "ops-kabir-sharma-desk", bg: "151821" },
  { id: "meera", name: "Meera Iyer", role: "Dispatch Ops", seed: "ops-meera-iyer-desk", bg: "14161e" },
  { id: "vikram", name: "Vikram Rao", role: "Control Desk", seed: "ops-vikram-rao-desk", bg: "181a24" },
] as const;

const CUSTOMER_BGS = ["14161e", "181a24", "1c1f2b", "151821"] as const;
const SESSION_KEY = "dellivery_ops_persona_idx";
const LAST_IDX_KEY = "dellivery_ops_persona_last_idx";
const PERSONA_EVENT = "dellivery:ops-persona-change";

const avatarCache = new Map<string, string>();

function hashString(input: string): number {
  let h = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

/** Fixed DiceBear `bottts` avatar (#2 from preview) for Dellivery AI Bot (Inbox + Landing Phone). */
export function getBotAvatarUri(): string {
  const cacheKey = "bot:dellivery-ai-bottts-2";
  const cached = avatarCache.get(cacheKey);
  if (cached) return cached;

  const uri = createAvatar(bottts, {
    seed: "AWB-99201-2",
    size: 64,
    radius: 50,
    backgroundColor: ["181a24"],
  }).toDataUri();
  avatarCache.set(cacheKey, uri);
  return uri;
}

/** Deterministic unique DiceBear `pixelArtNeutral` avatar per customer thread. */
export function getCustomerAvatarUri(uniqueSeed: string): string {
  const clean = uniqueSeed.trim() || "buyer-default";
  const cacheKey = `customer-pixelart:${clean}`;
  const cached = avatarCache.get(cacheKey);
  if (cached) return cached;

  const bg = CUSTOMER_BGS[hashString(clean) % CUSTOMER_BGS.length];
  const uri = createAvatar(pixelArtNeutral, {
    seed: `buyer-${clean}`,
    size: 64,
    radius: 50,
    backgroundColor: [bg],
  }).toDataUri();
  avatarCache.set(cacheKey, uri);
  return uri;
}

/** DiceBear `micah` avatar for a Human Ops-in-charge persona. */
export function getOpsAvatarUri(persona: OpsPersona): string {
  const cacheKey = `ops-micah:${persona.id}`;
  const cached = avatarCache.get(cacheKey);
  if (cached) return cached;

  const uri = createAvatar(micah, {
    seed: persona.seed,
    size: 64,
    radius: 50,
    backgroundColor: [persona.bg],
  }).toDataUri();
  avatarCache.set(cacheKey, uri);
  return uri;
}

function resolveSessionPersonaIndex(): number {
  if (typeof window === "undefined") return 0;
  try {
    const existing = window.sessionStorage.getItem(SESSION_KEY);
    if (existing !== null) {
      const parsed = Number.parseInt(existing, 10);
      if (Number.isFinite(parsed) && parsed >= 0 && parsed < OPS_PERSONAS.length) {
        return parsed;
      }
    }
    const prevRaw = window.localStorage.getItem(LAST_IDX_KEY);
    const prev = prevRaw !== null ? Number.parseInt(prevRaw, 10) : -1;
    const next = Number.isFinite(prev) ? (prev + 1) % OPS_PERSONAS.length : 0;
    window.sessionStorage.setItem(SESSION_KEY, String(next));
    window.localStorage.setItem(LAST_IDX_KEY, String(next));
    return next;
  } catch {
    return 0;
  }
}

export function setActiveOpsPersonaIndex(nextIdx: number): void {
  if (typeof window === "undefined") return;
  const normalized = ((nextIdx % OPS_PERSONAS.length) + OPS_PERSONAS.length) % OPS_PERSONAS.length;
  try {
    window.sessionStorage.setItem(SESSION_KEY, String(normalized));
    window.localStorage.setItem(LAST_IDX_KEY, String(normalized));
  } catch {
    // Ignore storage restriction errors
  }
  window.dispatchEvent(new CustomEvent<number>(PERSONA_EVENT, { detail: normalized }));
}

/**
 * Tracks the active Human Ops-in-charge persona:
 * shifts automatically on each new user session, and updates live when switched.
 */
export function useOpsPersona() {
  const [index, setIndex] = useState<number>(() => resolveSessionPersonaIndex());

  useEffect(() => {
    const onChange = (e: Event) => {
      const idx = (e as CustomEvent<number>).detail;
      if (typeof idx === "number") setIndex(idx);
    };
    window.addEventListener(PERSONA_EVENT, onChange);
    return () => window.removeEventListener(PERSONA_EVENT, onChange);
  }, []);

  const persona = OPS_PERSONAS[index] ?? OPS_PERSONAS[0];
  const cyclePersona = () => setActiveOpsPersonaIndex(index + 1);
  return { persona, index, cyclePersona };
}
