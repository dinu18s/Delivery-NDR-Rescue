# AI Agent Workflows & Multilingual Support

## Supported Languages
The agent detects and responds naturally in:
- **English (`en`)**
- **Hindi (`hi`, Devanagari script)**
- **Hinglish (`hinglish`, Roman script Hindi-English)**
- **Tamil (`ta`, Tamil script)**

## Failure-Specific Workflows
1. **Customer Unreachable / Future Delivery (`CUSTOMER_NOT_REACHABLE`, `FUTURE_DELIVERY_REQUESTED`)**:
   - Collects preferred date (`today` to `+3 days` IST; automatically skips Sundays to Monday) and slot (`morning`, `afternoon`, `evening`).
   - Requires explicit customer confirmation before calling `POST /v1/shipments/{awb}/reattempt`.
2. **Wrong / Incomplete Address (`ADDRESS_ISSUE`)**:
   - Extracts house/flat/plot (`line1`), nearby `landmark`, and `pincode`.
   - Validates 6-digit pincode via `GET /v1/pincodes/{pincode}` and rejects invalid/unserviceable pincodes (e.g., 5-digit `41102`) without losing previously collected `line1` and `landmark`.
   - Requires customer confirmation before calling `POST /v1/shipments/{awb}/address`.
3. **COD Cash Not Ready (`COD_NOT_READY`)**:
   - Checks brand permission (`allow_cod_to_prepaid`).
   - On customer request + confirmation, calls `POST /v1/shipments/{awb}/payment-mode` (`{"mode": "prepaid"}`) so TMS issues the payment link.
4. **Customer Refused / Did Not Order (`CUSTOMER_REFUSED`)**:
   - Politely verifies whether the customer wants to reschedule or return/cancel without pressuring.
   - Requires confirmation before calling `POST /v1/shipments/{awb}/rto`.
5. **No Reply**:
   - Sends at most one reminder in the customer's language; if still unanswered, escalates to `human_handover` (Gurugram NDR desk).

## Structured Outcome Model
Every resolved or escalated interaction produces a Pydantic-validated `ConversationOutcome` JSON record (`awb`, `outcome`, `language`, `preferred_date`, `preferred_slot`, `corrected_address`, `pincode`, `landmark`, `customer_confirmed`, `requires_human`).
