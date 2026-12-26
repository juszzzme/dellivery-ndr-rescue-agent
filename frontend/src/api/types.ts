/**
 * Strict TypeScript DTOs mirroring `backend/app/api/schemas.py` 1:1.
 * Never includes raw PII (`phone_hash`, `encrypted_eval_key`, raw address `tokens`).
 */

export type AllowedAction = "reattempt" | "address" | "prepaid" | "rto";
export type OverrideAction = "reattempt" | "address" | "payment-mode" | "rto";
export type SupportedLanguage = "en" | "hinglish" | "hi" | "ta";

export interface HealthResponse {
  status: "ok";
  version: string;
  captcha_enabled: boolean;
}

export interface VerifyCaptchaResponse {
  session_token: string;
  expires_in_seconds: number;
  max_turns: number;
  captcha_enabled: boolean;
}

export interface BrandConfigOut {
  brand_name: string;
  tone: string;
  allowed_actions: AllowedAction[];
  supported_languages: SupportedLanguage[];
  max_reminders: number;
  escalation_phone: string;
  allow_voice_fallback: boolean;
  updated_at: string;
}

export interface BrandConfigUpdate {
  tone: string;
  allowed_actions: AllowedAction[];
  supported_languages: SupportedLanguage[];
  max_reminders: number;
  escalation_phone: string;
  allow_voice_fallback: boolean;
}

export interface ConversationSummaryOut {
  id: string;
  awb: string;
  ndr_id: string;
  brand: string;
  reason_code: string;
  payment_mode: string;
  attempt_no: number;
  customer_first_name: string;
  phone_masked: string;
  preferred_language: string | null;
  active_language: string;
  fsm_state: string;
  owner: "bot" | "human" | string;
  status: string;
  outcome_action: string | null;
  reminder_sent_count: number;
  is_eval: boolean;
  version: number;
  ndr_attempted_at: string | null;
  last_customer_at: string | null;
  last_bot_at: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  items: ConversationSummaryOut[];
  total: number;
  limit: number;
  offset: number;
}

export interface MessageOut {
  id: number;
  conversation_id: string;
  sender: "customer" | "bot" | "human_agent" | string;
  text: string;
  detected_language: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ShipmentEventOut {
  id: number;
  awb: string;
  conversation_id: string | null;
  event_type: string;
  actor: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ConversationDetailOut {
  conversation: ConversationSummaryOut;
  pending_action: Record<string, unknown>;
  address_meta: Record<string, unknown>;
  messages: MessageOut[];
  events: ShipmentEventOut[];
}

export interface LLMCreditStatusOut {
  primary_provider: string;
  fallback_provider: string | null;
  active_provider: string;
  primary_credit_exhausted: boolean;
  sim_budget_tripped: boolean;
  eval_budget_tripped: boolean;
  last_alert_reason: string | null;
  last_alert_at_ist: string | null;
}

export interface MetricsOut {
  total_ndrs: number;
  contacted: number;
  resolved: number;
  rescued_count: number;
  rescued_pct: number;
  rto_count: number;
  escalated_count: number;
  opted_out_count: number;
  open_count: number;
  median_ttr_seconds: number | null;
  mean_ttr_seconds: number | null;
  est_llm_cost_inr: number;
  est_blended_cost_per_rescued_inr: number;
  include_eval: boolean;
  llm_credit_status: LLMCreditStatusOut;
}

export interface CreateSandboxNDRRequest {
  awb?: string;
  reason_code: string;
  brand: string;
  payment_mode?: "COD" | "PREPAID";
  customer_name?: string;
  preferred_language?: SupportedLanguage;
}

export interface CreateSandboxNDRResponse {
  conversation_id: string;
  awb: string;
  messages: Array<{ text: string }>;
}

export interface SimulateCustomerResponse {
  conversation_id: string;
  messages: Array<{ text: string }>;
  fsm_state: string;
  status: string;
  outcome_action: string | null;
  tms_actions_committed: string[];
}

export interface SimulateTimeoutResponse {
  conversation_id: string;
  action: string;
  messages: Array<{ text: string }>;
}

export interface OverrideResponse {
  conversation: ConversationSummaryOut;
  idempotency_key: string;
  reconciled: boolean;
  status: string;
}

export interface SyncNowResponse {
  polled: number;
  started: number;
  skipped: number;
}

export interface ConversationQueryParams {
  status?: string;
  reason_code?: string;
  brand?: string;
  language?: string;
  owner?: string;
  awb?: string;
  include_eval?: boolean;
  limit?: number;
  offset?: number;
}
