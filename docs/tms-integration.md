# TMS Integration & Idempotency Design

## Supported Dellivery TMS Endpoints
Configured via `TMS_BASE_URL` (default `https://d2fx6o52qv8n2b.cloudfront.net`) and `Authorization: Bearer <key>`:
- `GET /v1/ndr?status=open|closed&page=1&per_page=50` (and `?awb=...`)
- `GET /v1/shipments/{awb}`
- `POST /v1/shipments/{awb}/reattempt` (`{"date":"YYYY-MM-DD","slot":"morning|afternoon|evening","note":"..."}`)
- `POST /v1/shipments/{awb}/address` (`{"line1","landmark","city","pincode"}`)
- `POST /v1/shipments/{awb}/payment-mode` (`{"mode":"prepaid"}`)
- `POST /v1/shipments/{awb}/rto` (`{"reason":"..."}`)
- `POST /v1/shipments/{awb}/opt-out` (`{}`)
- `GET /v1/pincodes/{pincode}`
- `POST /v1/webhooks` (`{"url":"..."}`)
- `POST /v1/sandbox/tenants` (`{"name":"..."}`)
- `POST /v1/sandbox/ndr` (`{"reason_code","language","customer_name"}`)

## Reliability & Lost-Response Reconciliation
1. **Rate Limiting**: Per-key sliding-window rate limiter strictly capped at 30 requests/minute, plus automatic handling of HTTP `429` + `Retry-After`.
2. **Exponential Backoff with Jitter**: Retries HTTP `5xx`, timeouts, and transport failures.
3. **Write-Ahead Ledger**: Before any `POST` write, a `TMSOperation` row is persisted as `pending` with a deterministic `idempotency_key` (e.g., `reattempt:{awb}:{date}:{slot}`).
4. **Duplicate Prevention**: If `tms_operations` already has a `succeeded` record for that `idempotency_key`—or any `succeeded` `reattempt` on that AWB—the write is skipped safely.
5. **Uncertain Write Reconciliation**: If a `POST` fails with timeout/5xx after retries, status is recorded as `uncertain` and `TMSClient.reconcile_operation()` calls `GET /v1/shipments/{awb}` to verify whether the TMS actually applied the change before ever allowing another write.
6. **Sandbox Adapter Transparency**: When no live TMS API key is configured (e.g., during local development if `/v1/sandbox/tenants` returns 500), `LocalSandboxTMSAdapter` executes against local DB tables and tags every operation `source="local_sandbox_adapter"`. Live API keys always hit `TMS_BASE_URL` and tag `source="live_tms_api"`.
