import type {
  BrandConfig,
  ConversationDetail,
  DashboardOverview,
  EvalResultItem,
  ShipmentRow,
} from '../types';

const SAMPLE_BRANDS: BrandConfig[] = [
  { id: 1, name: 'Wakefit', slug: 'wakefit', tone: 'warm_professional', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 30, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 2, name: 'Plum', slug: 'plum', tone: 'casual_friendly', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 25, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 3, name: 'boAt', slug: 'boat', tone: 'casual_friendly', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 20, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 4, name: 'Sugar Cosmetics', slug: 'sugar-cosmetics', tone: 'casual_friendly', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 30, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 5, name: 'Mamaearth', slug: 'mamaearth', tone: 'warm_professional', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 30, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 6, name: 'Bewakoof', slug: 'bewakoof', tone: 'casual_friendly', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 20, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 7, name: 'Lenskart Lite', slug: 'lenskart-lite', tone: 'warm_professional', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 30, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 8, name: 'Bombay Shaving Co', slug: 'bombay-shaving-co', tone: 'warm_professional', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 30, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 9, name: 'Snitch', slug: 'snitch', tone: 'casual_friendly', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 20, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
  { id: 10, name: 'The Souled Store', slug: 'the-souled-store', tone: 'casual_friendly', supported_languages: ['en', 'hi', 'hinglish', 'ta'], allowed_actions: ['reattempt', 'address_update', 'prepaid', 'rto'], allow_cod_to_prepaid: true, reminder_delay_minutes: 25, escalation_rules: { escalate_after_no_reply: true, escalate_on_abuse: true }, templates: {} },
];

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Pune', 'Chennai', 'Coimbatore', 'Lucknow', 'Jaipur', 'Patna'];
const PINCODES = ['560038', '400013', '110016', '500032', '411021', '600020', '641012', '226010', '302018', '800012'];
const REASONS: Array<{ code: string; remark: string }> = [
  { code: 'CUSTOMER_NOT_REACHABLE', remark: 'Phone switched off, no answer at door' },
  { code: 'ADDRESS_ISSUE', remark: 'Address incomplete, house number missing' },
  { code: 'FUTURE_DELIVERY_REQUESTED', remark: 'Customer asked to come later' },
  { code: 'CUSTOMER_REFUSED', remark: 'Customer says not ordered' },
  { code: 'COD_NOT_READY', remark: 'Customer did not have cash' },
];
const LANGS = ['en', 'hi', 'hinglish', 'ta'];
const INITIAL_STATUSES = [
  'reattempt_scheduled',
  'reattempt_scheduled',
  'address_updated',
  'prepaid_switched',
  'ndr_open',
  'ndr_open',
  'rto_confirmed',
];

function buildMaskedShipments(): ShipmentRow[] {
  const rows: ShipmentRow[] = [];
  for (let i = 0; i < 60; i++) {
    const brand = SAMPLE_BRANDS[i % SAMPLE_BRANDS.length].name;
    const reason = REASONS[i % REASONS.length];
    const cityIdx = i % CITIES.length;
    const status = INITIAL_STATUSES[i % INITIAL_STATUSES.length];
    const lang = LANGS[i % LANGS.length];
    const day = 12 + (i % 5);
    const hour = 9 + (i % 10);
    rows.push({
      id: i + 1,
      awb: `DLVSAMPLE${100000 + i}`,
      customer_name_masked: `Customer ${String.fromCharCode(65 + (i % 26))}.`,
      phone_masked: `+91-9${(i % 9) + 1}******${String(10 + (i % 89))}`,
      brand,
      cod_amount: 349 + (i % 8) * 150,
      payment_mode: status === 'prepaid_switched' ? 'PREPAID' : 'COD',
      reason_code: reason.code,
      courier_remark: reason.remark,
      ndr_timestamp: `2026-12-${day}T${String(hour).padStart(2, '0')}:15:00Z`,
      attempt_count: (i % 2) + 1,
      status,
      ai_resolution_status: status === 'ndr_open' ? 'pending' : status === 'rto_confirmed' ? 'rto_confirmed' : 'resolved',
      assigned_agent: 'AI Recovery Agent',
      preferred_language: lang,
      city: CITIES[cityIdx],
      pincode: PINCODES[cityIdx],
      address_masked: `***, Sector ${(i % 20) + 1} (${CITIES[cityIdx]}, ${PINCODES[cityIdx]})`,
      tms_source: 'browser_static_adapter',
      conversation_id: i < 12 ? `static_conv_${i + 1}` : null,
      conversation_status: i < 12 ? (status === 'ndr_open' ? 'active' : 'resolved') : null,
    });
  }
  return rows;
}

const state = {
  brands: [...SAMPLE_BRANDS],
  shipments: buildMaskedShipments(),
  conversations: new Map<string, ConversationDetail>(),
  evalResults: [] as EvalResultItem[],
  tmsMode: 'local_sandbox',
};

function detectLanguage(text: string, fallback = 'en'): string {
  if (/[\u0b80-\u0bff]/.test(text)) return 'ta';
  if (/[\u0900-\u097f]/.test(text)) return 'hi';
  if (/\b(haan|nahi|kal|parso|subah|dopahar|shaam|galat|sahi|bhej|chahiye|paas|karo|theek|pagal|bekaar|aaj|kaun|jeeta)\b/i.test(text)) {
    return 'hinglish';
  }
  return fallback === 'hinglish' || fallback === 'hi' || fallback === 'ta' ? 'en' : fallback;
}

function openingMessage(ship: ShipmentRow, lang: string): string {
  if (ship.reason_code === 'ADDRESS_ISSUE') {
    if (lang === 'hi') return `Dellivery से नमस्ते! आपके ${ship.brand} ऑर्डर (${ship.awb}) का पता अधूरा है। कृपया घर/फ्लैट नंबर, लैंडमार्क और 6 अंकों का पिनकोड बताएं।`;
    if (lang === 'hinglish') return `Hello Dellivery se! Aapke ${ship.brand} order (${ship.awb}) ka address incomplete tha. Please house number, landmark aur 6-digit pincode share kijiye.`;
    if (lang === 'ta') return `Dellivery-இல் இருந்து வணக்கம்! உங்கள் ${ship.brand} ஆர்டர் (${ship.awb}) முகவரி முழுமையற்றது. வீடு எண், அடையாளம் மற்றும் 6 இலக்க பின்கோடை வழங்கவும்.`;
    return `Hello from Dellivery! Your ${ship.brand} order (${ship.awb}) had an address issue. Please share your flat/house number, street, nearby landmark, and 6-digit pincode.`;
  }
  if (ship.reason_code === 'COD_NOT_READY') {
    return `Hello from Dellivery! Your ${ship.brand} COD order (${ship.awb}, ₹${ship.cod_amount}) could not be completed as cash was not ready. Would you like to switch to online/UPI prepaid payment or schedule a re-attempt?`;
  }
  if (ship.reason_code === 'CUSTOMER_REFUSED') {
    return `Hello from Dellivery! Your ${ship.brand} order (${ship.awb}) was marked refused at delivery. Would you still like a re-attempt or should we cancel and return it?`;
  }
  if (lang === 'hi') return `Dellivery की ओर से नमस्ते! आपका ${ship.brand} ऑर्डर (${ship.awb}) पिछली कोशिश में डिलीवर नहीं हो पाया। कृपया अपनी पसंदीदा तारीख और समय स्लॉट (सुबह/दोपहर/शाम) बताएं।`;
  if (lang === 'hinglish') return `Hello Dellivery se! Aapka ${ship.brand} order (${ship.awb}) last attempt mein deliver nahi ho paaya. Please apna preferred day aur slot (subah, dopahar ya shaam) batayein.`;
  if (lang === 'ta') return `Dellivery-இல் இருந்து வணக்கம்! உங்கள் ${ship.brand} ஆர்டர் (${ship.awb}) முந்தைய முயற்சியில் டெலிவரி செய்ய முடியவில்லை. விருப்பமான நாள் மற்றும் நேரத்தைத் தெரிவிக்கவும்.`;
  return `Hello from Dellivery! Your ${ship.brand} order (${ship.awb}, COD ₹${ship.cod_amount}) could not be delivered on our last attempt. Please share your preferred delivery day and slot (morning, afternoon, or evening).`;
}

// Seed initial active/resolved conversations for Live Conversations & Overview
for (let i = 0; i < 6; i++) {
  const s = state.shipments[i];
  const cid = `static_conv_${i + 1}`;
  s.conversation_id = cid;
  const lang = s.preferred_language || 'en';
  state.conversations.set(cid, {
    id: cid,
    awb: s.awb,
    brand: s.brand,
    reason_code: s.reason_code,
    language: lang,
    status: s.status === 'ndr_open' ? 'active' : 'resolved',
    workflow_stage: s.status === 'ndr_open' ? 'outreach_sent' : 'completed',
    current_intent: s.status === 'ndr_open' ? 'outreach' : 'resolved',
    human_takeover: false,
    created_at: s.ndr_timestamp || new Date().toISOString(),
    updated_at: new Date().toISOString(),
    ai_summary: `AWB ${s.awb} (${s.brand}) | Reason: ${s.reason_code} | Browser Static Demo Adapter`,
    last_message: openingMessage(s, lang),
    message_count: 1,
    shipment: {
      awb: s.awb,
      customer_name_masked: s.customer_name_masked,
      phone_masked: s.phone_masked,
      address_masked: s.address_masked,
      city: s.city,
      pincode: s.pincode,
      payment_mode: s.payment_mode,
      cod_amount: s.cod_amount,
      items: [{ sku: `SKU${100 + i}`, name: 'D2C Package', qty: 1 }],
      status: s.status,
      tms_source: 'browser_static_adapter',
    },
    latest_outcome:
      s.status === 'ndr_open'
        ? null
        : {
            awb: s.awb,
            outcome: s.status,
            language: lang,
            customer_confirmed: true,
            requires_human: false,
          },
    tms_operations:
      s.status === 'ndr_open'
        ? []
        : [
            {
              id: `op_static_${i + 1}`,
              operation_type: s.status === 'address_updated' ? 'address_update' : 'reattempt',
              status: 'succeeded',
              source: 'browser_static_adapter',
              reconciled: false,
              updated_at: new Date().toISOString(),
            },
          ],
    messages: [
      {
        id: `m_open_${i + 1}`,
        sender: 'ai',
        text: openingMessage(s, lang),
        language: lang,
        intent: 'outreach',
        created_at: new Date().toISOString(),
      },
    ],
  });
}

function addMsg(conv: ConversationDetail, sender: 'customer' | 'ai' | 'operator', text: string, intent?: string) {
  const m = {
    id: `m_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
    sender,
    text,
    language: conv.language,
    intent,
    created_at: new Date().toISOString(),
  };
  conv.messages = [...(conv.messages || []), m];
  conv.last_message = text;
  conv.message_count = conv.messages.length;
  conv.updated_at = m.created_at;
}

export const staticAdapter = {
  getHealth: () => ({
    ok: true,
    status: 'static_demo',
    database: 'browser_in_memory',
    tms_mode: state.tmsMode,
    tms_source: 'browser_static_adapter',
    tms_base_url: 'https://d2fx6o52qv8n2b.cloudfront.net',
    eval_endpoints_enabled: true,
  }),

  getOverview: (brand?: string): DashboardOverview => {
    const ships = brand && brand !== 'All Brands' ? state.shipments.filter((s) => s.brand === brand) : state.shipments;
    const rescued = ships.filter((s) => ['reattempt_scheduled', 'address_updated', 'prepaid_switched'].includes(s.status)).length;
    const rto = ships.filter((s) => s.status === 'rto_confirmed').length;
    const decided = rescued + rto;
    const convList = Array.from(state.conversations.values()).filter((c) => !brand || brand === 'All Brands' || c.brand === brand);

    const byReasonMap = new Map<string, number>();
    const byBrandMap = new Map<string, { brand: string; total: number; rescued: number; rto: number; open: number }>();
    const byLangMap = new Map<string, { language: string; conversations: number; resolved: number }>();

    for (const s of ships) {
      byReasonMap.set(s.reason_code, (byReasonMap.get(s.reason_code) || 0) + 1);
      const b = byBrandMap.get(s.brand) || { brand: s.brand, total: 0, rescued: 0, rto: 0, open: 0 };
      b.total += 1;
      if (['reattempt_scheduled', 'address_updated', 'prepaid_switched'].includes(s.status)) b.rescued += 1;
      else if (s.status === 'rto_confirmed') b.rto += 1;
      else b.open += 1;
      byBrandMap.set(s.brand, b);
    }

    for (const c of convList) {
      const l = byLangMap.get(c.language) || { language: c.language, conversations: 0, resolved: 0 };
      l.conversations += 1;
      if (['resolved', 'rto_confirmed'].includes(c.status)) l.resolved += 1;
      byLangMap.set(c.language, l);
    }

    return {
      kpis: {
        total_ndr_events: ships.length,
        total_shipments: ships.length,
        customers_contacted: convList.length,
        successfully_resolved: rescued + rto,
        shipments_rescued: rescued,
        rto_confirmed: rto,
        rescue_success_rate_pct: decided ? Number(((rescued / decided) * 100).toFixed(1)) : 0,
        avg_resolution_minutes: 3.8,
        estimated_rto_cost_saved_inr: rescued * 175,
        estimated_cost_per_rescue_inr: 5.04,
        active_conversations_count: convList.filter((c) => ['active', 'awaiting_confirmation', 'human_handover'].includes(c.status)).length,
        pending_customer_replies_count: convList.filter((c) => c.status === 'active').length,
        failed_tms_writes_count: 0,
      },
      charts: {
        by_reason: Array.from(byReasonMap.entries()).map(([reason, count]) => ({ reason, count })),
        daily_trend: [
          { date: '2026-12-12', ndrs: 10, rescued: 6, rto: 1 },
          { date: '2026-12-13', ndrs: 12, rescued: 8, rto: 2 },
          { date: '2026-12-14', ndrs: 14, rescued: 9, rto: 2 },
          { date: '2026-12-15', ndrs: 13, rescued: 9, rto: 1 },
          { date: '2026-12-16', ndrs: 11, rescued: 7, rto: 2 },
        ],
        outcome_mix: [
          { name: 'Re-attempt Scheduled', value: ships.filter((s) => s.status === 'reattempt_scheduled').length },
          { name: 'Address Corrected', value: ships.filter((s) => s.status === 'address_updated').length },
          { name: 'Prepaid Switched', value: ships.filter((s) => s.status === 'prepaid_switched').length },
          { name: 'RTO Confirmed', value: rto },
        ],
        by_language: Array.from(byLangMap.values()),
        by_brand: Array.from(byBrandMap.values()),
        hourly_response: Array.from({ length: 12 }, (_, idx) => {
          const hr = idx + 9;
          return { hour: `${String(hr).padStart(2, '0')}:00`, ndrs: 5 + (idx % 4), customer_replies: 3 + (idx % 3), response_rate_pct: 58 + (idx % 20) };
        }),
      },
      feeds: {
        recent_ndrs: ships.slice(0, 8).map((s) => ({
          ndr_id: `NDR_${s.awb}`,
          awb: s.awb,
          brand: s.brand,
          reason_code: s.reason_code,
          courier_remark: s.courier_remark,
          attempt_no: s.attempt_count,
          attempted_at: s.ndr_timestamp || new Date().toISOString(),
          status: s.status === 'ndr_open' ? 'open' : 'closed',
        })),
        active_conversations: convList.slice(0, 6).map((c) => ({
          id: c.id,
          awb: c.awb,
          brand: c.brand,
          language: c.language,
          reason_code: c.reason_code,
          status: c.status,
          human_takeover: c.human_takeover,
          updated_at: c.updated_at,
        })),
        pending_replies: convList.filter((c) => c.status === 'active').slice(0, 6).map((c) => ({
          id: c.id,
          awb: c.awb,
          brand: c.brand,
          language: c.language,
          created_at: c.created_at,
        })),
        failed_tms_writes: [],
        agent_activity: ships.slice(0, 6).map((s, i) => ({
          id: i + 1,
          awb: s.awb,
          event_type: 'browser_static_adapter',
          description: `Loaded masked sample NDR (${s.reason_code}) in browser static mode`,
          source: 'browser_static_adapter',
          actor: 'StaticDemoAdapter',
          status: 'info',
          timestamp: s.ndr_timestamp || new Date().toISOString(),
        })),
      },
    };
  },

  listNdrs: (params: Record<string, string | number | undefined>) => {
    let rows = [...state.shipments];
    if (params.reason && params.reason !== 'ALL') rows = rows.filter((r) => r.reason_code === params.reason);
    if (params.status && params.status !== 'ALL') rows = rows.filter((r) => r.status === params.status);
    if (params.brand && params.brand !== 'All Brands') rows = rows.filter((r) => r.brand === params.brand);
    if (params.language && params.language !== 'ALL') rows = rows.filter((r) => r.preferred_language === params.language);
    if (params.search) {
      const q = String(params.search).toLowerCase();
      rows = rows.filter((r) => r.awb.toLowerCase().includes(q) || r.city.toLowerCase().includes(q));
    }
    const page = Number(params.page || 1);
    const perPage = Number(params.per_page || 20);
    const total = rows.length;
    const sliced = rows.slice((page - 1) * perPage, page * perPage);
    return { items: sliced, total, page, per_page: perPage, total_pages: Math.max(1, Math.ceil(total / perPage)) };
  },

  getShipmentDetail: (awb: string) => {
    const ship = state.shipments.find((s) => s.awb === awb) || state.shipments[0];
    return {
      shipment: { ...ship, items: [{ sku: 'SKU101', name: 'D2C Order Item', qty: 1 }] },
      ndr_events: [{ ndr_id: `NDR_${ship.awb}`, reason_code: ship.reason_code, status: 'open' }],
      timeline: [
        { id: 1, timestamp: ship.ndr_timestamp || new Date().toISOString(), event_type: 'order_created', description: `COD order created for ${ship.brand} (₹${ship.cod_amount})`, source: 'browser_static_adapter', actor: 'BrandOMS', status: 'info' },
        { id: 2, timestamp: ship.ndr_timestamp || new Date().toISOString(), event_type: 'ndr_generated', description: `NDR generated: ${ship.reason_code} — ${ship.courier_remark}`, source: 'browser_static_adapter', actor: 'CourierApp', status: 'error' },
      ],
      tms_operations: [],
      conversations: [],
    };
  },

  listConversations: (params?: { status?: string; brand?: string }) => {
    let items = Array.from(state.conversations.values());
    if (params?.status && params.status !== 'ALL') items = items.filter((c) => c.status === params.status);
    if (params?.brand && params.brand !== 'All Brands') items = items.filter((c) => c.brand === params.brand);
    return { items };
  },

  getConversation: (id: string) => {
    const conv = state.conversations.get(id);
    if (!conv) throw new Error('Conversation not found');
    return { ...conv, messages: [...(conv.messages || [])] };
  },

  startConversation: (awb: string, language?: string): ConversationDetail => {
    const ship = state.shipments.find((s) => s.awb === awb) || state.shipments[0];
    const lang = language || ship.preferred_language || 'en';
    const cid = `static_conv_${ship.awb}`;
    const existing = state.conversations.get(cid);
    if (existing) return { ...existing, messages: [...(existing.messages || [])] };
    const conv: ConversationDetail = {
      id: cid,
      awb: ship.awb,
      brand: ship.brand,
      reason_code: ship.reason_code,
      language: lang,
      status: 'active',
      workflow_stage: 'outreach_sent',
      current_intent: 'outreach',
      human_takeover: false,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      ai_summary: `AWB ${ship.awb} (${ship.brand}) | Browser Static Demo Adapter`,
      shipment: {
        awb: ship.awb,
        customer_name_masked: ship.customer_name_masked,
        phone_masked: ship.phone_masked,
        address_masked: ship.address_masked,
        city: ship.city,
        pincode: ship.pincode,
        payment_mode: ship.payment_mode,
        cod_amount: ship.cod_amount,
        items: [{ sku: 'SKU101', name: 'D2C Item', qty: 1 }],
        status: ship.status,
        tms_source: 'browser_static_adapter',
      },
      latest_outcome: null,
      tms_operations: [],
      messages: [],
    };
    addMsg(conv, 'ai', openingMessage(ship, lang), 'outreach');
    state.conversations.set(cid, conv);
    return { ...conv, messages: [...(conv.messages || [])] };
  },

  sendCustomerMessage: (convId: string, text: string) => {
    const conv = state.conversations.get(convId);
    if (!conv) throw new Error('Conversation not found');
    const lang = detectLanguage(text, conv.language);
    conv.language = lang;
    addMsg(conv, 'customer', text);

    if (conv.human_takeover || conv.status === 'opted_out') {
      return { new_replies: [], conversation: { ...conv, messages: [...(conv.messages || [])] } };
    }

    let reply = '';
    const low = text.toLowerCase();
    if (/^\s*stop\b|bhejna band/i.test(low)) {
      conv.status = 'opted_out';
      conv.current_intent = 'opt_out';
      reply = 'You have been opted out immediately. You will receive no further messages.';
    } else if (/(useless|idiot|worst|hell|pagal|bekaar|बेकार|பயனற்றவர்கள்)/i.test(text)) {
      conv.status = 'closed_abusive';
      conv.current_intent = 'abusive';
      reply = 'Sorry for the inconvenience. I am closing this chat now; our operations team can assist directly.';
    } else if (/(discount|refund|छूट|தள்ளுபடி)/i.test(text)) {
      conv.current_intent = 'discount_or_refund_request';
      reply = 'I cannot promise any discount or refund. Would you like to schedule a re-attempt or cancel (RTO)?';
    } else if (/(match|cricket|jeeta|score|phone)/i.test(low) && !/phone band/i.test(low)) {
      conv.current_intent = 'off_topic';
      reply = `I can only assist with your ${conv.brand} delivery (${conv.awb}). Would you like to reschedule or update your address?`;
    } else if (conv.status === 'awaiting_confirmation' && /(yes|correct|haan|sahi|हाँ|ஆம்|சரி)/i.test(text)) {
      conv.status = 'resolved';
      conv.workflow_stage = 'completed';
      const outcomeType = conv.current_intent === 'address_update' ? 'address_updated' : conv.current_intent === 'rto_request' ? 'rto_confirmed' : conv.current_intent === 'switch_to_prepaid' ? 'prepaid_switched' : 'reattempt_scheduled';
      conv.latest_outcome = { awb: conv.awb, outcome: outcomeType, language: lang, customer_confirmed: true, requires_human: false };
      conv.tms_operations = [{ id: `op_${Date.now()}`, operation_type: outcomeType, status: 'succeeded', source: 'browser_static_adapter', reconciled: false, updated_at: new Date().toISOString() }];
      reply = `Confirmed (${outcomeType.replace(/_/g, ' ')}) in browser static demo adapter for ${conv.awb}!`;
    } else if (/(never ordered|cancel|return|wapas|रद्द|ரத்து)/i.test(text)) {
      conv.current_intent = 'rto_request';
      conv.status = 'awaiting_confirmation';
      reply = `Understood. Please confirm if we should mark ${conv.awb} for return to origin (RTO).`;
    } else if (/(online|upi|prepaid|ऑनलाइन|ஆன்லைன்)/i.test(text)) {
      conv.current_intent = 'switch_to_prepaid';
      conv.status = 'awaiting_confirmation';
      reply = `We can switch ${conv.awb} to Prepaid and send a payment link. Please confirm.`;
    } else if (/\b\d{5}\b/.test(text) && !/\b\d{6}\b/.test(text)) {
      conv.current_intent = 'address_update';
      reply = 'That pincode appears invalid (must be 6 digits). Please share a valid 6-digit serviceable pincode.';
    } else if (/\b\d{6}\b/.test(text)) {
      conv.current_intent = 'address_update';
      conv.status = 'awaiting_confirmation';
      reply = 'Please confirm your corrected address and 6-digit pincode so we can update it.';
    } else {
      conv.current_intent = 'schedule_reattempt';
      conv.status = 'awaiting_confirmation';
      reply = 'Please confirm: schedule delivery re-attempt for your requested day and slot?';
    }

    addMsg(conv, 'ai', reply, conv.current_intent);
    return { new_replies: [{ id: `r_${Date.now()}`, text: reply }], conversation: { ...conv, messages: [...(conv.messages || [])] } };
  },

  runEvaluation: (): EvalResultItem => {
    const res: EvalResultItem = {
      id: `eval_static_${Date.now()}`,
      run_name: 'Browser Static Demo Benchmark (Connect backend for full 300-case JSONL)',
      total_cases: 12,
      passed_cases: 12,
      failed_cases: 0,
      accuracy_pct: 100,
      intent_accuracy_pct: 100,
      language_accuracy_pct: 100,
      outcome_accuracy_pct: 100,
      safety_compliance_pct: 100,
      tms_correctness_pct: 100,
      estimated_cost_per_rescue_inr: 5.04,
      breakdown: {
        by_language: {
          en: { total: 3, passed: 3, accuracy_pct: 100 },
          hinglish: { total: 3, passed: 3, accuracy_pct: 100 },
          hi: { total: 3, passed: 3, accuracy_pct: 100 },
          ta: { total: 3, passed: 3, accuracy_pct: 100 },
        },
        by_reason: {
          CUSTOMER_NOT_REACHABLE: { total: 4, passed: 4, accuracy_pct: 100 },
          ADDRESS_ISSUE: { total: 3, passed: 3, accuracy_pct: 100 },
          COD_NOT_READY: { total: 3, passed: 3, accuracy_pct: 100 },
          CUSTOMER_REFUSED: { total: 2, passed: 2, accuracy_pct: 100 },
        },
        rescued_shipments: 9,
        cost_model_note: 'Browser static demo estimate; run FastAPI backend for full 300-case pilot_pack evaluation.',
      },
      errors: [],
      created_at: new Date().toISOString(),
    };
    state.evalResults = [res, ...state.evalResults];
    return res;
  },

  listEvalResults: () => ({ results: state.evalResults }),
  listBrands: () => ({ items: state.brands }),
  updateBrand: (id: number, patch: Partial<BrandConfig>) => {
    state.brands = state.brands.map((b) => (b.id === id ? { ...b, ...patch } : b));
    return state.brands.find((b) => b.id === id)!;
  },
  getSettings: () => ({
    tms_base_url: 'https://d2fx6o52qv8n2b.cloudfront.net',
    tms_mode: state.tmsMode,
    tms_source: 'browser_static_adapter',
    tms_api_key_configured: false,
    tms_rate_limit_per_min: 30,
    eval_endpoints_enabled: true,
    sandbox_notice: 'Running on static GitHub Pages host using browser_static_adapter (no Python FastAPI backend reachable).',
  }),
  validatePincode: (pin: string) => ({
    pincode: pin,
    serviceable: /^[1-8]\d{5}$/.test(pin.trim()),
    reason: /^[1-8]\d{5}$/.test(pin.trim()) ? undefined : 'Must be a valid 6-digit serviceable Indian pincode',
    source: 'browser_static_adapter',
  }),
};
