export interface OverviewKPIs {
  total_ndr_events: number;
  total_shipments: number;
  customers_contacted: number;
  successfully_resolved: number;
  shipments_rescued: number;
  rto_confirmed: number;
  rescue_success_rate_pct: number;
  avg_resolution_minutes: number;
  estimated_rto_cost_saved_inr: number;
  estimated_cost_per_rescue_inr: number;
  active_conversations_count: number;
  pending_customer_replies_count: number;
  failed_tms_writes_count: number;
}

export interface DashboardOverview {
  kpis: OverviewKPIs;
  charts: {
    by_reason: Array<{ reason: string; count: number }>;
    daily_trend: Array<{ date: string; ndrs: number; rescued: number; rto: number }>;
    outcome_mix: Array<{ name: string; value: number }>;
    by_language: Array<{ language: string; conversations: number; resolved: number; seeded_customers?: number }>;
    by_brand: Array<{ brand: string; total: number; rescued: number; rto: number; open: number }>;
    hourly_response: Array<{ hour: string; ndrs: number; customer_replies: number; response_rate_pct: number }>;
  };
  feeds: {
    recent_ndrs: Array<{
      ndr_id: string;
      awb: string;
      brand: string;
      reason_code: string;
      courier_remark: string;
      attempt_no: number;
      attempted_at: string;
      status: string;
    }>;
    active_conversations: Array<{
      id: string;
      awb: string;
      brand: string;
      language: string;
      reason_code: string;
      status: string;
      human_takeover: boolean;
      updated_at: string;
    }>;
    pending_replies: Array<{
      id: string;
      awb: string;
      brand: string;
      language: string;
      created_at: string;
    }>;
    failed_tms_writes: Array<{
      id: string;
      awb: string;
      operation_type: string;
      status: string;
      source: string;
      error_message?: string;
      updated_at: string;
    }>;
    agent_activity: Array<{
      id: number;
      awb: string;
      event_type: string;
      description: string;
      source: string;
      actor: string;
      status: string;
      timestamp: string;
    }>;
  };
}

export interface ShipmentRow {
  id: number;
  awb: string;
  customer_name_masked: string;
  phone_masked: string;
  brand: string;
  cod_amount: number;
  payment_mode: string;
  reason_code: string;
  courier_remark: string;
  ndr_timestamp: string | null;
  attempt_count: number;
  status: string;
  ai_resolution_status: string;
  assigned_agent: string;
  preferred_language: string | null;
  city: string;
  pincode: string;
  address_masked: string;
  tms_source: string;
  conversation_id: string | null;
  conversation_status: string | null;
}

export interface ChatMessage {
  id: string;
  sender: 'customer' | 'ai' | 'operator' | 'system';
  text: string;
  language?: string;
  intent?: string;
  is_reminder?: boolean;
  metadata?: Record<string, unknown>;
  created_at: string;
}

export interface ConversationDetail {
  id: string;
  awb: string;
  ndr_id?: string;
  brand: string;
  reason_code: string;
  language: string;
  status: string;
  workflow_stage: string;
  current_intent?: string;
  human_takeover: boolean;
  assigned_operator?: string;
  reminder_sent_at?: string | null;
  resolved_at?: string | null;
  created_at: string;
  updated_at: string;
  ai_summary: string;
  last_message?: string;
  message_count?: number;
  shipment?: {
    awb: string;
    customer_name_masked: string;
    phone_masked: string;
    address_masked: string;
    city: string;
    pincode: string;
    payment_mode: string;
    cod_amount: number;
    items: Array<{ sku?: string; name: string; qty: number }>;
    status: string;
    tms_source: string;
  };
  latest_outcome?: {
    awb: string;
    outcome: string;
    language: string;
    preferred_date?: string | null;
    preferred_slot?: string | null;
    corrected_address?: string | null;
    pincode?: string | null;
    landmark?: string | null;
    customer_confirmed: boolean;
    requires_human: boolean;
  } | null;
  tms_operations: Array<{
    id: string;
    operation_type: string;
    status: string;
    source: string;
    reconciled: boolean;
    error_message?: string | null;
    updated_at: string;
  }>;
  messages?: ChatMessage[];
}

export interface BrandConfig {
  id: number;
  name: string;
  slug: string;
  tone: string;
  supported_languages: string[];
  allowed_actions: string[];
  allow_cod_to_prepaid: boolean;
  reminder_delay_minutes: number;
  escalation_rules: Record<string, unknown>;
  templates: Record<string, string>;
}

export interface EvalResultItem {
  id: string;
  run_name: string;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  accuracy_pct: number;
  intent_accuracy_pct: number;
  language_accuracy_pct: number;
  outcome_accuracy_pct: number;
  safety_compliance_pct: number;
  tms_correctness_pct: number;
  estimated_cost_per_rescue_inr: number;
  breakdown: {
    by_language: Record<string, { total: number; passed: number; accuracy_pct: number }>;
    by_reason: Record<string, { total: number; passed: number; accuracy_pct: number }>;
    rescued_shipments: number;
    cost_model_note: string;
  };
  errors: Array<Record<string, unknown>>;
  created_at: string;
}
