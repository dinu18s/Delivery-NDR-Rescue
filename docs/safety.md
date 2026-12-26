# Safety, Privacy, and Human Control

## PII Protection
- **Phone & Address Masking**: All dashboard/NDR APIs return masked customer names (`Kavya S.`), masked phones (`+91-91******21`), and masked street numbers.
- **LLM Scrubbing**: `sanitize_for_llm()` strips phone numbers and house/flat identifiers before any external LLM prompt is constructed.
- **Log Scrubbing**: `PIIScrubFilter` scrubs phone numbers and `Bearer` tokens from application logs.
- **Credential Hygiene**: All API keys reside strictly in backend environment variables (`.env`), never in frontend bundles or git.

## Customer & Brand Guardrails
- **Immediate STOP Opt-Out**: Any `STOP` / unsubscribe request immediately updates `customer_preferences.opted_out = True` (by phone hash), cancels pending reminders, calls `POST /v1/shipments/{awb}/opt-out`, sends one confirmation, and blocks all future outbound messages.
- **No Unauthorized Promises**: Requests for discounts, refunds, or free delivery are politely declined without promises; only permitted re-attempt or RTO options are offered.
- **Abuse De-escalation**: Hostile or abusive messages close the chat politely without argument, perform zero TMS write-backs, and flag the conversation for human ops review.
- **Off-Topic Redirect**: Unrelated queries (cricket scores, product advice) are politely steered back to the pending shipment.
- **Human Takeover**: Operators can pause the AI at any time, send manual replies without conflicting AI responses, trigger manual TMS resolutions, or resume AI control.
