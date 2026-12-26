# System Architecture

## Overview
Dellivery NDR Rescue follows a decoupled, event-driven architecture with FastAPI + SQLAlchemy on the backend, a React + TypeScript + Tailwind dashboard/simulator on the frontend, WebSocket live updates, and an idempotent `TMSClient` integration layer.

```
[Courier / Dellivery TMS]
   ├── POST /api/webhooks/ndr (real-time NDR push, deduplicated)
   └── GET /v1/ndr?status=open&page=N&per_page=50 (paginated poll fallback)
            │
            ▼
   [FastAPI Backend + Background Worker]
   ├── PII Masker (masks phone/address before logs & external LLM calls)
   ├── Multilingual AI Agent (EN / HI / Hinglish / TA state machine + optional LLM)
   ├── Safety Guardrails (STOP opt-out, abuse close, no discount/refund, off-topic redirect)
   ├── Reminder Scheduler (max 1 reminder, then escalate to ops)
   └── Idempotent TMSClient (30 req/min limiter, jittered backoff, write ledger, GET reconciliation)
            │
            ├──► [PostgreSQL / SQLite (13 Normalized Tables)]
            └──► [WebSocket /ws/updates + REST API] ──► [React Operations Console & WhatsApp Simulator]
```

## Database Schema (13 Normalized Tables)
1. `brands`: Per-brand tone, supported languages, allowed resolution actions, reminder delay, escalation rules.
2. `shipments`: Canonical shipment record per AWB with masked customer phone, phone hash, masked/stored address, status, and AI resolution status.
3. `ndr_events`: Deduplicated NDR occurrences (`UNIQUE(ndr_id)`).
4. `conversations`: Multi-turn state machine (`status`, `workflow_stage`, `state_data`, `human_takeover`, `assigned_operator`).
5. `messages`: Full chat transcript (`customer`, `ai`, `operator`) with deduplication hash.
6. `conversation_outcomes`: Pydantic-validated structured JSON outcome snapshots.
7. `tms_operations`: Persistent write-operation ledger (`idempotency_key` unique constraint, `status`, `source`, `reconciled`).
8. `shipment_timeline`: Immutable chronological audit trail of shipment, AI, customer, operator, and TMS events.
9. `customer_preferences`: Global opt-out (`STOP`) registry keyed by SHA-256 phone hash.
10. `reminder_jobs`: Single-reminder scheduling and escalation tracker (`UNIQUE(conversation_id)`).
11. `human_interventions`: Operator takeover, manual reply, AI resume, and manual resolution audit records.
12. `evaluation_results`: Stored evaluation suite runs with breakdown by language and failure reason.
13. `agent_metrics`: Daily aggregated operational and cost metrics.
