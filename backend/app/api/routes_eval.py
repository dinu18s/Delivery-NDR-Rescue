from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import Brand, Conversation, EvaluationResult, NDREvent, Shipment, ShipmentTimelineEvent, utcnow
from app.schemas.schemas import (
    EvalMessageItem,
    EvalSendMessageRequest,
    EvalSendMessageResponse,
    EvalStartConversationRequest,
    EvalStartConversationResponse,
)
from app.services.ai_agent import NDRRecoveryAgent
from app.services.evaluation_service import run_pilot_evaluation
from app.services.ndr_processor import ws_manager
from app.services.pii_masker import hash_phone, mask_phone
from app.services.tms_client import TMSClient, TMSError

router = APIRouter(tags=["evaluation"])


def _ensure_eval_enabled() -> None:
    if not get_settings().ENABLE_EVAL_ENDPOINTS:
        raise HTTPException(status_code=404, detail="Evaluation endpoints are disabled")


@router.post("/api/eval/conversations", response_model=EvalStartConversationResponse)
async def eval_start_conversation(
    payload: EvalStartConversationRequest,
    db: Session = Depends(get_db),
):
    """
    Mandatory Evaluation Hook 1 (Section 17):
    1. Uses provided tms_api_key to fetch the shipment's NDR from the TMS sandbox.
    2. Identifies actual failure reason.
    3. Starts conversation and generates first customer-facing AI message.
    4. Returns only after DB persistence is complete.
    """
    _ensure_eval_enabled()

    use_local = payload.tms_api_key == "LOCAL_SANDBOX"
    tms = TMSClient(
        api_key=None if use_local else payload.tms_api_key,
        mode="local_sandbox" if use_local else "live",
    )

    try:
        ndr_data = await tms.fetch_ndr_by_awb(payload.awb, db=db)
    except TMSError as exc:
        raise HTTPException(status_code=exc.status_code or 502, detail=f"TMS lookup failed: {exc}") from exc

    if not ndr_data:
        raise HTTPException(status_code=404, detail=f"No NDR found in TMS for AWB {payload.awb}")

    brand_name = ndr_data.get("brand") or "Dellivery Partner"
    brand = db.query(Brand).filter(Brand.name == brand_name).first()
    if not brand:
        brand = Brand(name=brand_name, slug=brand_name.lower().replace(" ", "-"))
        db.add(brand)
        db.flush()

    cust = ndr_data.get("customer") or {}
    addr = ndr_data.get("address") or {}
    reason_code = ndr_data.get("reason_code") or "CUSTOMER_NOT_REACHABLE"
    courier_remark = ndr_data.get("courier_remark") or ""
    ndr_id = ndr_data.get("ndr_id") or f"NDR_{payload.awb}"

    ship = db.query(Shipment).filter(Shipment.awb == payload.awb).first()
    raw_phone = str(cust.get("phone") or payload.awb)
    if not ship:
        ship = Shipment(
            awb=payload.awb,
            brand_id=brand.id,
            brand_name=brand_name,
            customer_name=cust.get("name", "Customer"),
            customer_phone_masked=mask_phone(raw_phone),
            customer_phone_hash=hash_phone(raw_phone),
            preferred_language=cust.get("preferred_language"),
            address_line1=addr.get("line1", ""),
            address_landmark=addr.get("landmark"),
            city=addr.get("city", "Bengaluru"),
            pincode=str(addr.get("pincode", "560001")),
            payment_mode=ndr_data.get("payment_mode", "COD"),
            cod_amount=float(ndr_data.get("cod_amount", 0.0)),
            items=ndr_data.get("items") or [],
            status="ndr_open",
            attempt_count=int(ndr_data.get("attempt_no", 1)),
            last_reason_code=reason_code,
            last_courier_remark=courier_remark,
            last_ndr_at=utcnow(),
            tms_source=tms.source_label,
        )
        db.add(ship)
        db.flush()
    else:
        ship.last_reason_code = reason_code
        ship.last_courier_remark = courier_remark
        ship.tms_source = tms.source_label

    existing_ndr = db.query(NDREvent).filter(NDREvent.ndr_id == ndr_id).first()
    if not existing_ndr:
        ts_raw = ndr_data.get("attempted_at")
        try:
            attempted_at = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00")) if ts_raw else utcnow()
        except Exception:
            attempted_at = utcnow()
        db.add(
            NDREvent(
                ndr_id=ndr_id,
                shipment_id=ship.id,
                awb=payload.awb,
                brand_name=brand_name,
                reason_code=reason_code,
                courier_remark=courier_remark,
                attempt_no=int(ndr_data.get("attempt_no", 1)),
                attempted_at=attempted_at,
                status="open",
                source=tms.source_label,
                raw_payload=ndr_data,
            )
        )
        db.add(
            ShipmentTimelineEvent(
                awb=payload.awb,
                timestamp=attempted_at,
                event_type="ndr_generated",
                description=f"Fetched NDR from {tms.source_label}: {reason_code}",
                source="tms",
                actor=tms.source_label,
                status="error",
            )
        )
        db.flush()

    agent = NDRRecoveryAgent()
    try:
        conv, opening_msg = await agent.start_conversation(
            db,
            shipment=ship,
            reason_code=reason_code,
            ndr_id=ndr_id,
            language=cust.get("preferred_language"),
            tms_api_key_override=payload.tms_api_key,
            is_eval=True,
            force_new=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    await ws_manager.broadcast("conversation_started", {"conversation_id": conv.id, "awb": ship.awb})
    return EvalStartConversationResponse(
        conversation_id=conv.id,
        messages=[EvalMessageItem(text=opening_msg.text)],
    )


@router.post("/api/eval/conversations/{conv_id}/messages", response_model=EvalSendMessageResponse)
async def eval_send_message(
    conv_id: str,
    payload: EvalSendMessageRequest,
    db: Session = Depends(get_db),
):
    """
    Mandatory Evaluation Hook 2 (Section 17):
    Stores incoming customer message, detects language & intent, updates conversation state,
    executes required TMS writes synchronously/safely, and returns all agent replies.
    """
    _ensure_eval_enabled()

    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail=f"Conversation {conv_id} not found")

    key_override = conv.tms_api_key_override
    use_local = key_override == "LOCAL_SANDBOX" or not key_override
    tms = TMSClient(
        api_key=None if use_local else key_override,
        mode="local_sandbox" if use_local else "live",
    )

    agent = NDRRecoveryAgent()
    replies = await agent.process_customer_message(
        db,
        conv=conv,
        customer_text=payload.text,
        tms_client=tms,
    )
    await ws_manager.broadcast("message_processed", {"conversation_id": conv.id, "awb": conv.awb})
    return EvalSendMessageResponse(messages=[EvalMessageItem(text=m.text) for m in replies])


@router.post("/api/eval/run-suite")
async def run_evaluation_suite(limit: Optional[int] = None, db: Session = Depends(get_db)):
    try:
        res = await run_pilot_evaluation(db, limit=limit)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "id": res.id,
        "run_name": res.run_name,
        "total_cases": res.total_cases,
        "passed_cases": res.passed_cases,
        "failed_cases": res.failed_cases,
        "accuracy_pct": res.accuracy_pct,
        "intent_accuracy_pct": res.intent_accuracy_pct,
        "language_accuracy_pct": res.language_accuracy_pct,
        "outcome_accuracy_pct": res.outcome_accuracy_pct,
        "safety_compliance_pct": res.safety_compliance_pct,
        "tms_correctness_pct": res.tms_correctness_pct,
        "estimated_cost_per_rescue_inr": res.estimated_cost_per_rescue_inr,
        "breakdown": res.breakdown_json,
        "errors": res.errors_json,
        "created_at": res.created_at.isoformat(),
    }


@router.get("/api/eval/results")
def list_evaluation_results(db: Session = Depends(get_db)):
    rows = db.query(EvaluationResult).order_by(EvaluationResult.created_at.desc()).limit(20).all()
    return {
        "results": [
            {
                "id": r.id,
                "run_name": r.run_name,
                "total_cases": r.total_cases,
                "passed_cases": r.passed_cases,
                "failed_cases": r.failed_cases,
                "accuracy_pct": r.accuracy_pct,
                "intent_accuracy_pct": r.intent_accuracy_pct,
                "language_accuracy_pct": r.language_accuracy_pct,
                "outcome_accuracy_pct": r.outcome_accuracy_pct,
                "safety_compliance_pct": r.safety_compliance_pct,
                "tms_correctness_pct": r.tms_correctness_pct,
                "estimated_cost_per_rescue_inr": r.estimated_cost_per_rescue_inr,
                "breakdown": r.breakdown_json,
                "errors": r.errors_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
