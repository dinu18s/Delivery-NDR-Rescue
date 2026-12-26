from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import (
    Conversation,
    ConversationOutcomeRecord,
    HumanIntervention,
    Message,
    Shipment,
    ShipmentTimelineEvent,
    TMSOperation,
    utcnow,
)
from app.schemas.schemas import (
    CustomerChatMessageRequest,
    OperatorActionRequest,
    StartConversationRequest,
)
from app.services.ai_agent import NDRRecoveryAgent, resolve_reattempt_date
from app.services.ndr_processor import process_due_reminders, ws_manager
from app.services.pii_masker import mask_address, mask_customer_name
from app.services.tms_client import TMSClient

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


def _serialize_conversation(conv: Conversation, db: Session, include_messages: bool = True) -> dict:
    ship = db.query(Shipment).filter(Shipment.id == conv.shipment_id).first()
    latest_outcome = (
        db.query(ConversationOutcomeRecord)
        .filter(ConversationOutcomeRecord.conversation_id == conv.id)
        .order_by(ConversationOutcomeRecord.id.desc())
        .first()
    )
    ops = db.query(TMSOperation).filter(TMSOperation.awb == conv.awb).order_by(TMSOperation.created_at.desc()).all()

    summary_parts = [f"AWB {conv.awb} ({conv.brand_name})", f"Reason: {conv.reason_code}", f"Lang: {conv.language}", f"Status: {conv.status}"]
    if latest_outcome:
        summary_parts.append(f"Outcome: {latest_outcome.outcome}")

    data = {
        "id": conv.id,
        "awb": conv.awb,
        "ndr_id": conv.ndr_id,
        "brand": conv.brand_name,
        "reason_code": conv.reason_code,
        "language": conv.language,
        "status": conv.status,
        "workflow_stage": conv.workflow_stage,
        "current_intent": conv.current_intent,
        "human_takeover": conv.human_takeover,
        "assigned_operator": conv.assigned_operator,
        "reminder_sent_at": conv.reminder_sent_at.isoformat() if conv.reminder_sent_at else None,
        "resolved_at": conv.resolved_at.isoformat() if conv.resolved_at else None,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
        "ai_summary": " | ".join(summary_parts),
        "shipment": {
            "awb": ship.awb,
            "customer_name_masked": mask_customer_name(ship.customer_name),
            "phone_masked": ship.customer_phone_masked,
            "address_masked": mask_address(ship.address_line1, ship.address_landmark, ship.city, ship.pincode),
            "city": ship.city,
            "pincode": ship.pincode,
            "payment_mode": ship.payment_mode,
            "cod_amount": ship.cod_amount,
            "items": ship.items,
            "status": ship.status,
            "tms_source": ship.tms_source,
        }
        if ship
        else None,
        "latest_outcome": latest_outcome.raw_json if latest_outcome else None,
        "tms_operations": [
            {
                "id": op.id,
                "operation_type": op.operation_type,
                "status": op.status,
                "source": op.source,
                "reconciled": op.reconciled,
                "error_message": op.error_message,
                "updated_at": op.updated_at.isoformat(),
            }
            for op in ops
        ],
    }
    if include_messages:
        data["messages"] = [
            {
                "id": m.id,
                "sender": m.sender,
                "text": m.text,
                "language": m.language,
                "intent": m.intent,
                "is_reminder": m.is_reminder,
                "metadata": m.metadata_json,
                "created_at": m.created_at.isoformat(),
            }
            for m in conv.messages
        ]
    else:
        last_msg = conv.messages[-1] if conv.messages else None
        data["last_message"] = last_msg.text if last_msg else ""
        data["message_count"] = len(conv.messages)
    return data


@router.get("")
def list_conversations(
    status: Optional[str] = Query(default=None),
    brand: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Conversation).filter(Conversation.is_eval.is_(False))
    if status and status != "ALL":
        q = q.filter(Conversation.status == status)
    if brand and brand != "All Brands":
        q = q.filter(Conversation.brand_name == brand)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(Conversation.awb.ilike(term))
    convs = q.order_by(Conversation.updated_at.desc()).limit(limit).all()
    return {"items": [_serialize_conversation(c, db, include_messages=False) for c in convs]}


@router.get("/{conv_id}")
def get_conversation(conv_id: str, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return _serialize_conversation(conv, db, include_messages=True)


@router.post("/start")
async def start_or_resume_conversation(payload: StartConversationRequest, db: Session = Depends(get_db)):
    ship = db.query(Shipment).filter(Shipment.awb == payload.awb).first()
    if not ship:
        raise HTTPException(status_code=404, detail=f"Shipment {payload.awb} not found")
    agent = NDRRecoveryAgent()
    try:
        conv, _ = await agent.start_conversation(
            db,
            shipment=ship,
            reason_code=ship.last_reason_code or "CUSTOMER_NOT_REACHABLE",
            language=payload.language,
            force_new=payload.force_new,
        )
    except ValueError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    await ws_manager.broadcast("conversation_started", {"conversation_id": conv.id, "awb": ship.awb})
    return _serialize_conversation(conv, db, include_messages=True)


@router.post("/{conv_id}/messages")
async def send_customer_message(
    conv_id: str,
    payload: CustomerChatMessageRequest,
    db: Session = Depends(get_db),
):
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    agent = NDRRecoveryAgent()
    replies = await agent.process_customer_message(db, conv=conv, customer_text=payload.text)
    await ws_manager.broadcast("message_processed", {"conversation_id": conv.id, "awb": conv.awb})
    db.refresh(conv)
    return {
        "new_replies": [{"id": m.id, "sender": m.sender, "text": m.text, "created_at": m.created_at.isoformat()} for m in replies],
        "conversation": _serialize_conversation(conv, db, include_messages=True),
    }


@router.post("/{conv_id}/takeover")
async def operator_takeover(conv_id: str, payload: OperatorActionRequest, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.human_takeover = True
    conv.assigned_operator = payload.operator_id
    conv.status = "human_handover"
    conv.workflow_stage = "operator_active"
    db.add(
        HumanIntervention(
            conversation_id=conv.id,
            awb=conv.awb,
            operator_id=payload.operator_id,
            action="takeover",
            notes=payload.notes or "Operator paused AI and took over conversation",
        )
    )
    db.add(
        ShipmentTimelineEvent(
            awb=conv.awb,
            timestamp=utcnow(),
            event_type="human_intervention",
            description=f"Human takeover initiated by {payload.operator_id}; AI paused",
            source="operator",
            actor=payload.operator_id,
            status="warning",
        )
    )
    db.commit()
    await ws_manager.broadcast("human_takeover", {"conversation_id": conv.id, "operator": payload.operator_id})
    return _serialize_conversation(conv, db, include_messages=True)


@router.post("/{conv_id}/operator-reply")
async def operator_send_reply(conv_id: str, payload: OperatorActionRequest, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not payload.text or not payload.text.strip():
        raise HTTPException(status_code=400, detail="Reply text is required")

    if not conv.human_takeover:
        conv.human_takeover = True
        conv.assigned_operator = payload.operator_id
        conv.status = "human_handover"

    msg = Message(
        conversation_id=conv.id,
        sender="operator",
        text=payload.text.strip(),
        language=conv.language,
        intent="operator_reply",
        metadata_json={"operator_id": payload.operator_id},
    )
    db.add(msg)
    db.add(
        HumanIntervention(
            conversation_id=conv.id,
            awb=conv.awb,
            operator_id=payload.operator_id,
            action="reply",
            notes=payload.text.strip()[:200],
        )
    )
    db.commit()
    await ws_manager.broadcast("operator_reply", {"conversation_id": conv.id, "awb": conv.awb})
    return _serialize_conversation(conv, db, include_messages=True)


@router.post("/{conv_id}/resume-ai")
async def operator_resume_ai(conv_id: str, payload: OperatorActionRequest, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.human_takeover = False
    if conv.status == "human_handover":
        conv.status = "active"
        conv.workflow_stage = "ai_resumed"
    db.add(
        HumanIntervention(
            conversation_id=conv.id,
            awb=conv.awb,
            operator_id=payload.operator_id,
            action="resume_ai",
            notes="Operator resumed AI agent",
        )
    )
    db.add(
        ShipmentTimelineEvent(
            awb=conv.awb,
            timestamp=utcnow(),
            event_type="agent_activated",
            description=f"AI agent resumed by {payload.operator_id}",
            source="operator",
            actor=payload.operator_id,
            status="info",
        )
    )
    db.commit()
    await ws_manager.broadcast("ai_resumed", {"conversation_id": conv.id})
    return _serialize_conversation(conv, db, include_messages=True)


@router.post("/{conv_id}/manual-resolve")
async def operator_manual_resolve(conv_id: str, payload: OperatorActionRequest, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    ship = db.query(Shipment).filter(Shipment.id == conv.shipment_id).first()
    tms = TMSClient()

    if payload.resolution_action == "reattempt":
        date_str = payload.preferred_date or resolve_reattempt_date(1)[0]
        slot = payload.preferred_slot or "morning"
        op = await tms.schedule_reattempt(
            db,
            awb=conv.awb,
            date_str=date_str,
            slot=slot,
            note=f"Manual resolution by {payload.operator_id}",
            conversation_id=conv.id,
        )
        conv.status = "resolved"
    elif payload.resolution_action == "address_update":
        op = await tms.update_address(
            db,
            awb=conv.awb,
            line1=payload.corrected_address or (ship.address_line1 if ship else ""),
            landmark=payload.landmark or (ship.address_landmark or "Near main road" if ship else ""),
            city=ship.city if ship else "Bengaluru",
            pincode=payload.pincode or (ship.pincode if ship else "560001"),
            conversation_id=conv.id,
        )
        conv.status = "resolved"
    elif payload.resolution_action == "prepaid":
        op = await tms.update_payment_mode(db, awb=conv.awb, mode="prepaid", conversation_id=conv.id)
        conv.status = "resolved"
    elif payload.resolution_action == "rto":
        op = await tms.confirm_rto(db, awb=conv.awb, reason=payload.notes or "Manual RTO by operator", conversation_id=conv.id)
        conv.status = "rto_confirmed"
    else:
        raise HTTPException(status_code=400, detail="resolution_action is required")

    conv.resolved_at = utcnow()
    db.add(
        HumanIntervention(
            conversation_id=conv.id,
            awb=conv.awb,
            operator_id=payload.operator_id,
            action="manual_resolve",
            notes=f"{payload.resolution_action} (TMS op={op.status})",
        )
    )
    db.commit()
    return _serialize_conversation(conv, db, include_messages=True)


@router.post("/{conv_id}/trigger-reminder")
def trigger_single_reminder(conv_id: str, db: Session = Depends(get_db)):
    res = process_due_reminders(db, force_conversation_id=conv_id)
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"reminder_result": res, "conversation": _serialize_conversation(conv, db, include_messages=True)}


@router.post("/{conv_id}/voice-escalation")
def voice_call_escalation(conv_id: str, db: Session = Depends(get_db)):
    """Bonus feature: Clearly labeled Sandbox Voice-Call Escalation Adapter (no live telephony credentials)."""
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.add(
        ShipmentTimelineEvent(
            awb=conv.awb,
            timestamp=utcnow(),
            event_type="voice_escalation_queued",
            description="Sandbox voice-call escalation queued (adapter mode: no live telephony provider configured)",
            source="system",
            actor="VoiceEscalationSandboxAdapter",
            status="info",
        )
    )
    db.commit()
    return {
        "status": "queued_in_sandbox_adapter",
        "adapter_notice": "Simulated voice escalation adapter (no live telephony credentials configured)",
        "awb": conv.awb,
        "conversation_id": conv.id,
    }
