import type {
  BrandConfig,
  ConversationDetail,
  DashboardOverview,
  EvalResultItem,
  ShipmentRow,
} from '../types';
import { staticAdapter } from './staticAdapter';

export const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '';

let staticModeActive = false;
export function isStaticAdapterActive(): boolean {
  return staticModeActive;
}

async function request<T>(path: string, options: RequestInit | undefined, fallback: () => T): Promise<T> {
  if (staticModeActive && !API_BASE) {
    return fallback();
  }
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        ...(options?.headers || {}),
      },
      ...options,
    });
    const contentType = res.headers.get('content-type') || '';
    if (!res.ok || !contentType.includes('application/json')) {
      // On static GitHub Pages host, /api/* returns 404 text/html -> switch cleanly to staticAdapter
      if (!API_BASE && (res.status === 404 || !contentType.includes('application/json'))) {
        staticModeActive = true;
        return fallback();
      }
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        detail = body.detail || body.message || detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    staticModeActive = false;
    return (await res.json()) as T;
  } catch (err) {
    if (!API_BASE && err instanceof TypeError) {
      staticModeActive = true;
      return fallback();
    }
    throw err;
  }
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
    }>('/health', undefined, () => staticAdapter.getHealth()),

  getOverview: (brand?: string) => {
    const q = brand && brand !== 'All Brands' ? `?brand=${encodeURIComponent(brand)}` : '';
    return request<DashboardOverview>(`/api/dashboard/overview${q}`, undefined, () => staticAdapter.getOverview(brand));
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
      undefined,
      () => staticAdapter.listNdrs(params),
    );
  },

  getNdrExportUrl: (params: Record<string, string | undefined>) => {
    if (staticModeActive) {
      const rows = staticAdapter.listNdrs({ ...params, page: 1, per_page: 200 }).items;
      const header = 'AWB,Brand,Customer (Masked),Phone (Masked),City,Pincode,Payment Mode,COD Amount,Failure Reason,Status';
      const lines = rows.map((r) =>
        [r.awb, r.brand, r.customer_name_masked, r.phone_masked, r.city, r.pincode, r.payment_mode, r.cod_amount, r.reason_code, r.status].join(','),
      );
      return `data:text/csv;charset=utf-8,${encodeURIComponent([header, ...lines].join('\n'))}`;
    }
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
    }>(`/api/shipments/${encodeURIComponent(awb)}`, undefined, () => staticAdapter.getShipmentDetail(awb)),

  listTmsOps: (status?: string) =>
    request<{ items: Array<Record<string, unknown>> }>(
      `/api/tms/operations${status && status !== 'ALL' ? `?status=${encodeURIComponent(status)}` : ''}`,
      undefined,
      () => ({ items: [] }),
    ),

  retryTmsOp: (opId: string) =>
    request<{ status: string; operation_id: string; reconciled: boolean }>(
      `/api/tms/operations/${opId}/retry`,
      { method: 'POST' },
      () => ({ status: 'succeeded', operation_id: opId, reconciled: false }),
    ),

  listConversations: (params?: { status?: string; brand?: string; search?: string }) => {
    const sp = new URLSearchParams();
    if (params?.status && params.status !== 'ALL') sp.set('status', params.status);
    if (params?.brand && params.brand !== 'All Brands') sp.set('brand', params.brand);
    if (params?.search) sp.set('search', params.search);
    return request<{ items: ConversationDetail[] }>(
      `/api/conversations?${sp.toString()}`,
      undefined,
      () => staticAdapter.listConversations(params),
    );
  },

  getConversation: (convId: string) =>
    request<ConversationDetail>(`/api/conversations/${convId}`, undefined, () => staticAdapter.getConversation(convId)),

  startConversation: (awb: string, language?: string, force_new = false) =>
    request<ConversationDetail>(
      '/api/conversations/start',
      {
        method: 'POST',
        body: JSON.stringify({ awb, language: language || null, force_new }),
      },
      () => staticAdapter.startConversation(awb, language),
    ),

  sendCustomerMessage: (convId: string, text: string) =>
    request<{ new_replies: Array<{ id: string; text: string }>; conversation: ConversationDetail }>(
      `/api/conversations/${convId}/messages`,
      {
        method: 'POST',
        body: JSON.stringify({ text }),
      },
      () => staticAdapter.sendCustomerMessage(convId, text),
    ),

  takeoverConversation: (convId: string, operator_id = 'ops_lead_fatima') =>
    request<ConversationDetail>(
      `/api/conversations/${convId}/takeover`,
      {
        method: 'POST',
        body: JSON.stringify({ operator_id }),
      },
      () => {
        const c = staticAdapter.getConversation(convId);
        c.human_takeover = true;
        c.status = 'human_handover';
        return c;
      },
    ),

  operatorReply: (convId: string, text: string, operator_id = 'ops_lead_fatima') =>
    request<ConversationDetail>(
      `/api/conversations/${convId}/operator-reply`,
      {
        method: 'POST',
        body: JSON.stringify({ operator_id, text }),
      },
      () => {
        const c = staticAdapter.getConversation(convId);
        c.human_takeover = true;
        c.messages = [
          ...(c.messages || []),
          { id: `op_${Date.now()}`, sender: 'operator', text, created_at: new Date().toISOString() },
        ];
        return c;
      },
    ),

  resumeAi: (convId: string, operator_id = 'ops_lead_fatima') =>
    request<ConversationDetail>(
      `/api/conversations/${convId}/resume-ai`,
      {
        method: 'POST',
        body: JSON.stringify({ operator_id }),
      },
      () => {
        const c = staticAdapter.getConversation(convId);
        c.human_takeover = false;
        c.status = 'active';
        return c;
      },
    ),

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
    request<ConversationDetail>(
      `/api/conversations/${convId}/manual-resolve`,
      {
        method: 'POST',
        body: JSON.stringify({ operator_id: 'ops_lead_fatima', ...body }),
      },
      () => {
        const c = staticAdapter.getConversation(convId);
        c.status = body.resolution_action === 'rto' ? 'rto_confirmed' : 'resolved';
        return c;
      },
    ),

  triggerReminder: (convId: string) =>
    request<{ reminder_result: Record<string, number>; conversation: ConversationDetail }>(
      `/api/conversations/${convId}/trigger-reminder`,
      { method: 'POST' },
      () => ({ reminder_result: { reminders_sent: 1, escalated: 0, skipped: 0 }, conversation: staticAdapter.getConversation(convId) }),
    ),

  triggerVoiceEscalation: (convId: string) =>
    request<{ status: string; adapter_notice: string }>(
      `/api/conversations/${convId}/voice-escalation`,
      { method: 'POST' },
      () => ({ status: 'queued_in_sandbox_adapter', adapter_notice: 'Browser static voice escalation adapter (no telephony configured).' }),
    ),

  listBrands: () => request<{ items: BrandConfig[] }>('/api/brands', undefined, () => staticAdapter.listBrands()),

  updateBrand: (brandId: number, patch: Partial<BrandConfig>) =>
    request<BrandConfig>(
      `/api/brands/${brandId}`,
      {
        method: 'PATCH',
        body: JSON.stringify(patch),
      },
      () => staticAdapter.updateBrand(brandId, patch),
    ),

  getSettings: () => request<Record<string, unknown>>('/api/settings', undefined, () => staticAdapter.getSettings()),

  updateSettings: (patch: Record<string, unknown>) =>
    request<Record<string, unknown>>(
      '/api/settings',
      {
        method: 'PATCH',
        body: JSON.stringify(patch),
      },
      () => ({ ...staticAdapter.getSettings(), ...patch }),
    ),

  runEvaluation: (limit?: number) =>
    request<EvalResultItem>(
      `/api/eval/run-suite${limit ? `?limit=${limit}` : ''}`,
      { method: 'POST' },
      () => staticAdapter.runEvaluation(),
    ),

  listEvalResults: () => request<{ results: EvalResultItem[] }>('/api/eval/results', undefined, () => staticAdapter.listEvalResults()),

  validatePincode: (pincode: string) =>
    request<{ pincode: string; serviceable: boolean; reason?: string; source: string }>(
      `/api/pincodes/${encodeURIComponent(pincode)}/validate`,
      undefined,
      () => staticAdapter.validatePincode(pincode),
    ),

  triggerTmsPoll: () =>
    request<Record<string, unknown>>(
      '/api/tms/poll',
      { method: 'POST' },
      () => ({ fetched: 60, ingested: 0, duplicates: 60, source: 'browser_static_adapter' }),
    ),
};
