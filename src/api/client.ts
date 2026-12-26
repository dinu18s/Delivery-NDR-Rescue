import type {
  BrandConfig,
  ConversationDetail,
  DashboardOverview,
  EvalResultItem,
  ShipmentRow,
} from '../types';

export const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(options?.headers || {}),
    },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || body.message || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () =>
    request<{
      ok: boolean;
      status: string;
      database: string;
      tms_mode: string;
      tms_source: string;
      tms_base_url: string;
      eval_endpoints_enabled: boolean;
    }>('/health'),

  getOverview: (brand?: string) => {
    const q = brand && brand !== 'All Brands' ? `?brand=${encodeURIComponent(brand)}` : '';
    return request<DashboardOverview>(`/api/dashboard/overview${q}`);
  },

  listNdrs: (params: Record<string, string | number | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== 'ALL' && v !== 'All Brands') {
        sp.set(k, String(v));
      }
    });
    return request<{ items: ShipmentRow[]; total: number; page: number; per_page: number; total_pages: number }>(
      `/api/ndr?${sp.toString()}`,
    );
  },

  getNdrExportUrl: (params: Record<string, string | undefined>) => {
    const sp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v && v !== 'ALL' && v !== 'All Brands') sp.set(k, v);
    });
    return `${API_BASE}/api/ndr/export.csv?${sp.toString()}`;
  },

  getShipmentDetail: (awb: string) =>
    request<{
      shipment: ShipmentRow & { items: Array<{ sku?: string; name: string; qty: number }> };
      ndr_events: Array<Record<string, unknown>>;
      timeline: Array<{
        id: number;
        timestamp: string;
        event_type: string;
        description: string;
        source: string;
        actor: string;
        status: string;
      }>;
      tms_operations: Array<{
        id: string;
        operation_type: string;
        idempotency_key: string;
        correlation_id: string;
        status: string;
        source: string;
        attempt_count: number;
        reconciled: boolean;
        error_message?: string;
        request_payload: Record<string, unknown>;
        updated_at: string;
      }>;
      conversations: Array<{ id: string; status: string; language: string; human_takeover: boolean; created_at: string }>;
    }>(`/api/shipments/${encodeURIComponent(awb)}`),

  listTmsOps: (status?: string) =>
    request<{ items: Array<Record<string, unknown>> }>(
      `/api/tms/operations${status && status !== 'ALL' ? `?status=${encodeURIComponent(status)}` : ''}`,
    ),

  retryTmsOp: (opId: string) =>
    request<{ status: string; operation_id: string; reconciled: boolean }>(`/api/tms/operations/${opId}/retry`, {
      method: 'POST',
    }),

  listConversations: (params?: { status?: string; brand?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.status && params.status !== 'ALL') sp.set('status', params.status);
    if (params?.brand && params.brand !== 'All Brands') sp.set('brand', params.brand);
    if (params?.search) sp.set('search', params.search);
    return request<{ items: ConversationDetail[] }>(`/api/conversations?${sp.toString()}`);
  },

  getConversation: (convId: string) => request<ConversationDetail>(`/api/conversations/${convId}`),

  startConversation: (awb: string, language?: string, force_new = false) =>
    request<ConversationDetail>('/api/conversations/start', {
      method: 'POST',
      body: JSON.stringify({ awb, language: language || null, force_new }),
    }),

  sendCustomerMessage: (convId: string, text: string) =>
    request<{ new_replies: Array<{ id: string; text: string }>; conversation: ConversationDetail }>(
      `/api/conversations/${convId}/messages`,
      {
        method: 'POST',
        body: JSON.stringify({ text }),
      },
    ),

  takeoverConversation: (convId: string, operator_id = 'ops_lead_fatima') =>
    request<ConversationDetail>(`/api/conversations/${convId}/takeover`, {
      method: 'POST',
      body: JSON.stringify({ operator_id }),
    }),

  operatorReply: (convId: string, text: string, operator_id = 'ops_lead_fatima') =>
    request<ConversationDetail>(`/api/conversations/${convId}/operator-reply`, {
      method: 'POST',
      body: JSON.stringify({ operator_id, text }),
    }),

  resumeAi: (convId: string, operator_id = 'ops_lead_fatima') =>
    request<ConversationDetail>(`/api/conversations/${convId}/resume-ai`, {
      method: 'POST',
      body: JSON.stringify({ operator_id }),
    }),

  manualResolve: (
    convId: string,
    body: {
      resolution_action: 'reattempt' | 'address_update' | 'prepaid' | 'rto';
      preferred_date?: string;
      preferred_slot?: 'morning' | 'afternoon' | 'evening';
      corrected_address?: string;
      landmark?: string;
      pincode?: string;
      notes?: string;
    },
  ) =>
    request<ConversationDetail>(`/api/conversations/${convId}/manual-resolve`, {
      method: 'POST',
      body: JSON.stringify({ operator_id: 'ops_lead_fatima', ...body }),
    }),

  triggerReminder: (convId: string) =>
    request<{ reminder_result: Record<string, number>; conversation: ConversationDetail }>(
      `/api/conversations/${convId}/trigger-reminder`,
      { method: 'POST' },
    ),

  triggerVoiceEscalation: (convId: string) =>
    request<{ status: string; adapter_notice: string }>(`/api/conversations/${convId}/voice-escalation`, {
      method: 'POST',
    }),

  listBrands: () => request<{ items: BrandConfig[] }>('/api/brands'),

  updateBrand: (brandId: number, patch: Partial<BrandConfig>) =>
    request<BrandConfig>(`/api/brands/${brandId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),

  getSettings: () => request<Record<string, unknown>>('/api/settings'),

  updateSettings: (patch: Record<string, unknown>) =>
    request<Record<string, unknown>>('/api/settings', {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),

  runEvaluation: (limit?: number) =>
    request<EvalResultItem>(`/api/eval/run-suite${limit ? `?limit=${limit}` : ''}`, {
      method: 'POST',
    }),

  listEvalResults: () => request<{ results: EvalResultItem[] }>('/api/eval/results'),

  validatePincode: (pincode: string) =>
    request<{ pincode: string; serviceable: boolean; reason?: string; source: string }>(
      `/api/pincodes/${encodeURIComponent(pincode)}/validate`,
    ),

  triggerTmsPoll: () => request<Record<string, unknown>>('/api/tms/poll', { method: 'POST' }),
};
