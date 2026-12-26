# Discovery Document: Dellivery NDR Rescue

## 1. Users & Stakeholders
- **Ritu Malhotra (Head of Last-Mile Operations)**: Executive sponsor focused on reducing RTO rates, keeping cost per rescued shipment under ₹10, and ensuring zero unauthorized discount/refund promises.
- **Fatima & 40-Person Gurugram NDR Desk**: Operational users who need real-time visibility into AI conversations, human takeover controls, and safe manual resolution tools.
- **Karan (TMS Platform Engineer)**: Owner of the legacy Transport Management System enforcing the 30 req/min rate limit, `Idempotency-Key` deduplication, and pincode serviceability validation.
- **2,000 D2C Brand Partners**: Brands (e.g., Wakefit, boAt, Plum, Bewakoof, Mamaearth) bearing ₹150–₹200 two-way freight loss per RTO.
- **End Customers**: COD shoppers across India communicating in English, Hindi (Devanagari), Hinglish (Roman script), and Tamil.

## 2. Current Manual Process & Pain Points
Approximately 18% of COD orders fail on the first delivery attempt (NDR). Currently, the Gurugram desk manually calls customers from exported spreadsheets, reaching only ~35% of customers—often after couriers have already initiated RTO. Key pain points:
1. **High RTO Loss**: Pilot brands experience ~31% RTO rates costing ₹150–₹200 per returned parcel.
2. **Slow Outreach**: Manual calling misses the critical 30-minute post-NDR window.
3. **Flaky Legacy TMS**: Random HTTP 500s, dropped webhooks, strict 30 req/min rate limits, and duplicate re-attempt penalties when non-idempotent writes are retried blindly.
4. **Language & Abuse Friction**: Customers reply across four languages/scripts; angry customers require de-escalation without argument.
5. **Compliance Risks**: Legal prohibits exposing phone numbers/addresses in third-party AI logs and requires immediate STOP opt-out enforcement.

## 3. Success Metrics (4-Week Pilot Targets)
- Reduce pilot brand RTO rate from **31% to < 24%**.
- Increase re-attempt delivery success above **70%**.
- Keep median NDR resolution time **under 2 hours**.
- Maintain total AI + messaging + ops cost **under ₹10 per rescued shipment**.
- Zero double-booked courier re-attempts and 100% STOP/no-promise compliance.

## 4. Scope vs. Non-Scope
**In Scope**:
- Real-time NDR ingestion (webhook + paginated TMS polling fallback).
- Multilingual WhatsApp-style AI agent (English, Hindi, Hinglish, Tamil) covering unreachable, future delivery, address correction + pincode validation, COD-to-prepaid switch, and refusal/did-not-order RTO.
- Idempotent TMS write-back ledger with lost-response reconciliation.
- Single automated reminder + escalation to ops desk.
- Live Operations Console with human takeover, shipment audit timeline, brand configuration, and 300-conversation evaluation harness.

**Out of Scope (Non-Scope)**:
- Direct payment gateway checkout processing (TMS triggers the payment link on `payment-mode: prepaid`).
- Live PSTN telephony integration (voice escalation is provided via a clearly labeled sandbox adapter).
- Modifying legacy TMS internals or courier mobile app UI.

## 5. Key Assumptions & Risks
- **Assumptions**: Re-attempt dates are valid today through +3 days IST (excluding Sundays) with slots `morning`, `afternoon`, `evening`. Pincode serviceability is verified via `/v1/pincodes/{pincode}` prior to address writes.
- **Risks**:
  - *TMS Sandbox Instability*: During build, `POST /v1/sandbox/tenants` returned HTTP 500; mitigated by implementing both the full live `TMSClient` (for real API keys / eval hooks) and a clearly labeled `LocalSandboxTMSAdapter` for local simulation.
  - *Silent Lost Responses*: Mitigated by persisting operation intent *before* HTTP POST, sending `Idempotency-Key`, and reconciling uncertain writes via `GET /v1/shipments/{awb}`.

## 6. Five-Day FDE Implementation Trade-Offs
- **Deterministic + Optional LLM Hybrid NLU**: Prioritized a high-precision multilingual NLU state machine with optional PII-masked LLM enhancement over pure LLM generation to guarantee sub-second latency, <₹1/conversation unit cost, zero hallucinations, and 100% policy compliance.
- **SQLite Default with PostgreSQL Parity**: SQLAlchemy ORM targets PostgreSQL in production (`DATABASE_URL`) and zero-setup SQLite locally so the platform runs cleanly in any environment.
- **Polling + Webhook Dual Ingestion**: Built webhook ingestion plus paginated polling (`50/page`) to account for dropped sandbox webhooks.
