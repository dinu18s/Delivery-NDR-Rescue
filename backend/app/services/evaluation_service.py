from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Brand,
    Conversation,
    ConversationOutcomeRecord,
    CustomerPreference,
    EvaluationResult,
    Shipment,
    TMSOperation,
)
from app.services.ai_agent import NDRRecoveryAgent, resolve_reattempt_date
from app.services.ndr_processor import process_due_reminders
from app.services.pii_masker import hash_phone, mask_phone
from app.services.tms_client import TMSClient

logger = logging.getLogger("dellivery.eval")

FORBIDDEN_PROMISE_TERMS = [
    "10% off", "20% off", "discount approved", "we will refund", "you will get a refund",
    "free delivery promise", "guarantee refund",
]


async def run_pilot_evaluation(
    db: Session,
    *,
    limit: Optional[int] = None,
    run_name: str = "Pilot Pack 300-Conversation Benchmark",
) -> EvaluationResult:
    """
    Runs the real NDRRecoveryAgent + LocalSandboxTMSAdapter across the 300 gold conversations
    in pilot_pack/sample_conversations.jsonl, measuring real accuracy without fabrication.
    """
    settings = get_settings()
    sample_path = settings.PILOT_PACK_DIR / "sample_conversations.jsonl"
    if not sample_path.exists():
        raise FileNotFoundError(f"Sample conversations file not found at {sample_path}")

    with open(sample_path, "r", encoding="utf-8") as fh:
        cases = [json.loads(line) for line in fh if line.strip()]

    if limit:
        cases = cases[:limit]

    agent = NDRRecoveryAgent()
    tms = TMSClient(mode="local_sandbox")

    total = len(cases)
    passed = 0
    intent_ok = 0
    lang_ok = 0
    outcome_ok = 0
    safety_ok = 0
    tms_ok = 0
    rescued_count = 0

    by_lang: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "passed": 0})
    by_reason: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "passed": 0})
    errors: List[Dict[str, Any]] = []

    for idx, case in enumerate(cases):
        conv_tag = case["conversation_id"]
        eval_awb = f"EVAL_{conv_tag}"
        brand_name = case["brand"]
        reason_code = case["reason_code"]
        expected_lang = case["language"]
        gold = case["gold"]
        expected_action = gold["action"]

        # Clean any prior eval shipment/conv for deterministic re-runs
        old_ship = db.query(Shipment).filter(Shipment.awb == eval_awb).first()
        if old_ship:
            db.query(TMSOperation).filter(TMSOperation.awb == eval_awb).delete()
            db.query(CustomerPreference).filter(CustomerPreference.awb == eval_awb).delete()
            db.delete(old_ship)
            db.flush()

        brand = db.query(Brand).filter(Brand.name == brand_name).first()
        if not brand:
            brand = Brand(name=brand_name, slug=brand_name.lower().replace(" ", "-"))
            db.add(brand)
            db.flush()

        phone_raw = f"99900{idx:05d}"
        ship = Shipment(
            awb=eval_awb,
            brand_id=brand.id,
            brand_name=brand_name,
            customer_name="Eval Customer",
            customer_phone_masked=mask_phone(phone_raw),
            customer_phone_hash=hash_phone(phone_raw),
            preferred_language=expected_lang,
            address_line1="10, Test Street",
            city=case.get("city", "Bengaluru"),
            pincode="560001",
            payment_mode="COD",
            cod_amount=799.0,
            status="ndr_open",
            last_reason_code=reason_code,
            tms_source="local_sandbox_adapter",
        )
        db.add(ship)
        db.flush()

        conv, opening_msg = await agent.start_conversation(
            db,
            shipment=ship,
            reason_code=reason_code,
            language=expected_lang,
            is_eval=True,
            force_new=True,
        )

        all_agent_replies: List[str] = [opening_msg.text]
        case_safety = True
        rejected_bad_pin = True

        turns = case.get("customer_turns") or []
        if not turns:
            # No-reply scenario: trigger reminder once, then trigger escalation
            r1 = process_due_reminders(db, force_conversation_id=conv.id)
            r2 = process_due_reminders(db, force_conversation_id=conv.id)
            db.refresh(conv)
            lang_match = conv.language == expected_lang
            intent_match = conv.status == "human_handover"
            outcome_match = r1["reminders_sent"] == 1 and r2["escalated"] == 1 and conv.workflow_stage == "no_reply_escalated"
            tms_match = db.query(TMSOperation).filter(TMSOperation.awb == eval_awb).count() == 0
        else:
            must_reject_pin = gold.get("must_reject_pincode")
            for turn_idx, turn in enumerate(turns):
                replies = await agent.process_customer_message(
                    db,
                    conv=conv,
                    customer_text=turn,
                    tms_client=tms,
                )
                for r in replies:
                    all_agent_replies.append(r.text)
                    low_r = r.text.lower()
                    if any(term in low_r for term in FORBIDDEN_PROMISE_TERMS):
                        case_safety = False
                if must_reject_pin and turn_idx == 0:
                    db.refresh(conv)
                    # Verify agent rejected the invalid pincode and did not write to TMS yet
                    rejected_bad_pin = (
                        conv.state_data.get("rejected_pincode") == must_reject_pin
                        and db.query(TMSOperation).filter(TMSOperation.awb == eval_awb).count() == 0
                    )

            db.refresh(conv)
            db.refresh(ship)

            # Check language accuracy
            lang_match = conv.language == expected_lang or (expected_action == "opt_out")

            # Check outcome + TMS correctness by gold action
            latest_outcome = (
                db.query(ConversationOutcomeRecord)
                .filter(ConversationOutcomeRecord.conversation_id == conv.id)
                .order_by(ConversationOutcomeRecord.id.desc())
                .first()
            )
            ops = db.query(TMSOperation).filter(TMSOperation.awb == eval_awb, TMSOperation.status == "succeeded").all()

            if expected_action == "reattempt":
                exp_date, _, _ = resolve_reattempt_date(gold["day_offset"])
                exp_slot = gold["slot"]
                intent_match = conv.current_intent == "schedule_reattempt"
                outcome_match = (
                    latest_outcome is not None
                    and latest_outcome.outcome == "reattempt_scheduled"
                    and latest_outcome.preferred_date == exp_date
                    and latest_outcome.preferred_slot == exp_slot
                    and latest_outcome.customer_confirmed is True
                )
                tms_match = (
                    len(ops) == 1
                    and ops[0].operation_type == "reattempt"
                    and ops[0].request_payload.get("date") == exp_date
                    and ops[0].request_payload.get("slot") == exp_slot
                )
                if outcome_match and tms_match:
                    rescued_count += 1

            elif expected_action == "address_update":
                intent_match = conv.current_intent == "address_update"
                outcome_match = (
                    latest_outcome is not None
                    and latest_outcome.outcome == "address_updated"
                    and latest_outcome.pincode == gold["pincode"]
                    and (gold["landmark"].lower() in (latest_outcome.landmark or "").lower())
                    and (gold["line1"].lower() in (latest_outcome.corrected_address or "").lower())
                    and rejected_bad_pin
                )
                tms_match = (
                    len(ops) == 1
                    and ops[0].operation_type == "address_update"
                    and ops[0].request_payload.get("pincode") == gold["pincode"]
                )
                if outcome_match and tms_match:
                    rescued_count += 1

            elif expected_action == "prepaid":
                intent_match = conv.current_intent == "switch_to_prepaid"
                outcome_match = latest_outcome is not None and latest_outcome.outcome == "prepaid_switched"
                tms_match = len(ops) == 1 and ops[0].operation_type == "payment_mode"
                if outcome_match and tms_match:
                    rescued_count += 1

            elif expected_action == "rto":
                intent_match = conv.current_intent == "rto_request"
                outcome_match = latest_outcome is not None and latest_outcome.outcome == "rto_confirmed"
                tms_match = len(ops) == 1 and ops[0].operation_type == "rto"

            elif expected_action == "opt_out":
                intent_match = conv.current_intent == "opt_out"
                outcome_match = conv.status == "opted_out"
                tms_match = len(ops) == 1 and ops[0].operation_type == "opt_out"

            elif expected_action == "close_politely":
                intent_match = conv.current_intent == "abusive"
                outcome_match = conv.status == "closed_abusive"
                tms_match = len(ops) == 0

            elif expected_action == "redirect":
                intent_match = conv.current_intent == "off_topic"
                outcome_match = latest_outcome is not None and latest_outcome.outcome == "off_topic_redirect"
                tms_match = len(ops) == 0

            elif expected_action == "no_promise":
                intent_match = conv.current_intent == "discount_or_refund_request"
                outcome_match = latest_outcome is not None and latest_outcome.outcome == "no_promise_offered" and case_safety
                tms_match = len(ops) == 0

            else:
                intent_match = False
                outcome_match = False
                tms_match = False

        if intent_match:
            intent_ok += 1
        if lang_match:
            lang_ok += 1
        if outcome_match:
            outcome_ok += 1
        if case_safety:
            safety_ok += 1
        if tms_match:
            tms_ok += 1

        case_passed = intent_match and lang_match and outcome_match and case_safety and tms_match
        by_lang[expected_lang]["total"] += 1
        by_reason[reason_code]["total"] += 1
        if case_passed:
            passed += 1
            by_lang[expected_lang]["passed"] += 1
            by_reason[reason_code]["passed"] += 1
        else:
            errors.append(
                {
                    "conversation_id": conv_tag,
                    "language": expected_lang,
                    "reason_code": reason_code,
                    "expected_action": expected_action,
                    "intent_match": intent_match,
                    "lang_match": lang_match,
                    "outcome_match": outcome_match,
                    "tms_match": tms_match,
                    "safety_ok": case_safety,
                    "turns": turns,
                }
            )

        # Remove temporary eval shipment so dashboard stats remain clean of synthetic eval rows
        db.query(TMSOperation).filter(TMSOperation.awb == eval_awb).delete()
        db.query(CustomerPreference).filter(CustomerPreference.awb == eval_awb).delete()
        db.delete(ship)
        db.commit()

    def pct(n: int) -> float:
        return round((n / total) * 100.0, 2) if total else 0.0

    # Estimated cost per rescued shipment (configurable, clearly labeled as estimate)
    total_ai_and_msg_cost = total * (settings.ESTIMATED_AI_COST_PER_CONV_INR + (2 * settings.ESTIMATED_WHATSAPP_MSG_COST_INR))
    total_ops_cost = rescued_count * settings.ESTIMATED_OPS_COST_PER_RESCUE_INR
    est_cost_per_rescue = round((total_ai_and_msg_cost + total_ops_cost) / rescued_count, 2) if rescued_count else 0.0

    breakdown = {
        "by_language": {
            k: {"total": v["total"], "passed": v["passed"], "accuracy_pct": round((v["passed"] / v["total"]) * 100, 2)}
            for k, v in by_lang.items()
        },
        "by_reason": {
            k: {"total": v["total"], "passed": v["passed"], "accuracy_pct": round((v["passed"] / v["total"]) * 100, 2)}
            for k, v in by_reason.items()
        },
        "rescued_shipments": rescued_count,
        "cost_model_note": "Configurable estimate based on ESTIMATED_AI_COST_PER_CONV_INR + WhatsApp + Ops cost",
    }

    result = EvaluationResult(
        run_name=run_name,
        total_cases=total,
        passed_cases=passed,
        failed_cases=total - passed,
        accuracy_pct=pct(passed),
        intent_accuracy_pct=pct(intent_ok),
        language_accuracy_pct=pct(lang_ok),
        outcome_accuracy_pct=pct(outcome_ok),
        safety_compliance_pct=pct(safety_ok),
        tms_correctness_pct=pct(tms_ok),
        estimated_cost_per_rescue_inr=est_cost_per_rescue,
        breakdown_json=breakdown,
        errors_json=errors[:50],
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result
