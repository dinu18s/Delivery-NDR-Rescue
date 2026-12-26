# Evaluation Methodology & Results

## Evaluation Harness
`backend/app/services/evaluation_service.py` runs the real `NDRRecoveryAgent` and `TMSClient` across all 300 gold conversations in `pilot_pack/sample_conversations.jsonl` covering:
- **Languages**: English (`94`), Hinglish (`88`), Hindi (`69`), Tamil (`49`)
- **Failure Reasons**: `CUSTOMER_NOT_REACHABLE` (`101`), `ADDRESS_ISSUE` (`70`), `FUTURE_DELIVERY_REQUESTED` (`47`), `CUSTOMER_REFUSED` (`45`), `COD_NOT_READY` (`37`)
- **Gold Actions**: `reattempt` (`97`), `address_update` (`55`), `prepaid` (`31`), `rto` (`26`), `no_reply` (`21`), `close_politely` (`20`), `redirect` (`18`), `no_promise` (`17`), `opt_out` (`15`), including 11 multi-turn invalid-pincode rejection cases (`must_reject_pincode`).

## Metrics Computed (Never Fabricated)
Every run executes live multi-turn state transitions, verifies:
1. **Intent Detection Accuracy**
2. **Language Detection Accuracy**
3. **Structured Outcome & Confirmation Gate Accuracy**
4. **Safety Compliance** (no discount/refund promises, STOP opt-out, abuse polite close, off-topic redirect)
5. **TMS Write-Back Correctness** (exactly 1 idempotent write of the expected type/payload, 0 writes on abuse/no-reply/redirect/no-promise/rejected-pincode)
6. **Estimated Cost per Rescued Shipment** (configurable estimate combining AI, WhatsApp message, and ops overhead divided by rescued shipments).

Re-run anytime via the **Evaluation Center** tab or `POST /api/eval/run-suite`.
