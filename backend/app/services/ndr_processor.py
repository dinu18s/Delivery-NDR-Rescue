from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.db.models import (
    Brand,
    Conversation,
    CustomerPreference,
    Message,
    NDREvent,
    ReminderJob,
    Shipment,
    ShipmentTimelineEvent,
    utcnow,
)
from app.schemas.schemas import NDRWebhookPayload
from app.services.ai_agent import NDRRecoveryAgent
from app.services.pii_masker import hash_phone, mask_phone
from app.services.tms_client import TMSClient

logger = logging.getLogger("dellivery.processor")


class LiveUpdateManager:
    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, event: str, data: Dict[str, Any]) -> None:
        if not self._connections:
            return
        payload = {"event": event, "data": data, "ts": utcnow().isoformat()}
        dead: List[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)


ws_manager = LiveUpdateManager()


def _reminder_text(lang: str, brand: str, awb: str) -> str:
    bank = {
        "en": f"Gentle reminder from Dellivery regarding your {brand} order ({awb}). Please let us know your preferred delivery option so we can assist you.",
        "hi": f"Dellivery की ओर से आपके {brand} ऑर्डर ({awb}) के लिए अनुस्मारक। कृपया अपना पसंदीदा डिलीवरी विकल्प बताएं।",
        "hinglish": f"Dellivery ki taraf se aapke {brand} order ({awb}) ke liye reminder. Please apna preferred delivery option bata dijiye taaki hum madad kar sakein.",
        "ta": f"உங்கள் {brand} ஆர்டர் ({awb}) குறித்த நினைவூட்டல். நாங்கள் உதவ, உங்கள் விருப்பமான டெலிவரி விவரத்தைத் தெரிவிக்கவும்.",
    }
    return bank.get(lang, bank["en"])


def _upsert_shipment_from_ndr(
    db: Session,
    *,
    ndr_id: str,
    awb: str,
    brand_name: str,
    reason_code: str,
    courier_remark: str,
    attempt_no: int,
    attempted_at: datetime,
    payment_mode: str,
    cod_amount: float,
    customer_name: str,
    customer_phone: str,
    preferred_language: Optional[str],
    address_line1: str,
    address_landmark: Optional[str],
    city: str,
    state: Optional[str],
    pincode: str,
    items: List[Dict[str, Any]],
    source: str,
    raw_payload: Dict[str, Any],
) -> tuple[Shipment, NDREvent, bool]:
    """
    Idempotently stores an NDR event and updates/creates its shipment.
    Returns (shipment, ndr_event, is_new_event).
    """
    existing_ev = db.query(NDREvent).filter(NDREvent.ndr_id == ndr_id).first()
    if existing_ev:
        ship = db.query(Shipment).filter(Shipment.id == existing_ev.shipment_id).first()
        return ship, existing_ev, False

    brand = db.query(Brand).filter(Brand.name == brand_name).first()
    if not brand:
        brand = Brand(name=brand_name, slug=brand_name.lower().replace(" ", "-"))
        db.add(brand)
        db.flush()

    ship = db.query(Shipment).filter(Shipment.awb == awb).first()
    phone_masked = mask_phone(customer_phone)
    phone_hash = hash_phone(customer_phone)
    if not ship:
        ship = Shipment(
            awb=awb,
            brand_id=brand.id,
            brand_name=brand_name,
            customer_name=customer_name,
            customer_phone_masked=phone_masked,
            customer_phone_hash=phone_hash,
            preferred_language=preferred_language,
            address_line1=address_line1,
            address_landmark=address_landmark,
            city=city,
            state=state,
            pincode=pincode,
            payment_mode=payment_mode,
            cod_amount=cod_amount,
            items=items,
            status="ndr_open",
            attempt_count=attempt_no,
            ai_resolution_status="pending",
            last_reason_code=reason_code,
            last_courier_remark=courier_remark,
            last_ndr_at=attempted_at,
            tms_source=source,
        )
        db.add(ship)
        db.flush()
    else:
        ship.last_reason_code = reason_code
        ship.last_courier_remark = courier_remark
        ship.last_ndr_at = attempted_at
        ship.attempt_count = max(ship.attempt_count, attempt_no)

    ev = NDREvent(
        ndr_id=ndr_id,
        shipment_id=ship.id,
        awb=awb,
        brand_name=brand_name,
        reason_code=reason_code,
        courier_remark=courier_remark,
        attempt_no=attempt_no,
        attempted_at=attempted_at,
        status="open",
        source=source,
        raw_payload=raw_payload,
    )
    db.add(ev)
    db.add(
        ShipmentTimelineEvent(
            awb=awb,
            timestamp=attempted_at,
            event_type="ndr_generated",
            description=f"NDR ingested ({source}): {reason_code} — {courier_remark}",
            source="tms",
            actor=source,
            status="error",
        )
    )
    db.commit()
    db.refresh(ship)
    db.refresh(ev)
    return ship, ev, True


async def ingest_webhook_ndr(
    db: Session,
    payload: NDRWebhookPayload,
    auto_activate_agent: bool = True,
) -> Dict[str, Any]:
    attempted_at = payload.attempted_at or utcnow()
    ship, ev, is_new = _upsert_shipment_from_ndr(
        db,
        ndr_id=payload.ndr_id,
        awb=payload.awb,
        brand_name=payload.brand,
        reason_code=payload.reason_code,
        courier_remark=payload.courier_remark,
        attempt_no=payload.attempt_no,
        attempted_at=attempted_at,
        payment_mode=payload.payment_mode,
        cod_amount=payload.cod_amount,
        customer_name=payload.customer.name,
        customer_phone=payload.customer.phone,
        preferred_language=payload.customer.preferred_language,
        address_line1=payload.address.line1,
        address_landmark=payload.address.landmark,
        city=payload.address.city,
        state=payload.address.state,
        pincode=payload.address.pincode,
        items=[i.model_dump() for i in payload.items],
        source="webhook",
        raw_payload=payload.model_dump(mode="json"),
    )

    conv_id: Optional[str] = None
    if is_new and auto_activate_agent:
        pref = db.query(CustomerPreference).filter(CustomerPreference.phone_hash == ship.customer_phone_hash).first()
        if not (pref and pref.opted_out):
            agent = NDRRecoveryAgent()
            conv, _ = await agent.start_conversation(
                db,
                shipment=ship,
                reason_code=payload.reason_code,
                ndr_id=payload.ndr_id,
                language=payload.customer.preferred_language,
            )
            conv_id = conv.id

    await ws_manager.broadcast(
        "ndr_ingested",
        {"ndr_id": ev.ndr_id, "awb": ship.awb, "duplicate": not is_new, "conversation_id": conv_id},
    )
    return {"status": "duplicate_ignored" if not is_new else "ingested", "ndr_id": ev.ndr_id, "awb": ship.awb, "conversation_id": conv_id}


async def poll_tms_ndrs(db: Session, tms: Optional[TMSClient] = None) -> Dict[str, Any]:
    client = tms or TMSClient()
    items = await client.fetch_all_open_ndrs(db=db, max_pages=40)
    ingested = 0
    duplicates = 0
    for rec in items:
        cust = rec.get("customer") or {}
        addr = rec.get("address") or {}
        ts_raw = rec.get("attempted_at")
        try:
            attempted_at = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00")) if ts_raw else utcnow()
        except Exception:
            attempted_at = utcnow()
        _, _, is_new = _upsert_shipment_from_ndr(
            db,
            ndr_id=rec["ndr_id"],
            awb=rec["awb"],
            brand_name=rec.get("brand", "Dellivery Brand"),
            reason_code=rec.get("reason_code", "CUSTOMER_NOT_REACHABLE"),
            courier_remark=rec.get("courier_remark", ""),
            attempt_no=int(rec.get("attempt_no", 1)),
            attempted_at=attempted_at,
            payment_mode=rec.get("payment_mode", "COD"),
            cod_amount=float(rec.get("cod_amount", 0.0)),
            customer_name=cust.get("name", "Customer"),
            customer_phone=cust.get("phone", ""),
            preferred_language=cust.get("preferred_language"),
            address_line1=addr.get("line1", ""),
            address_landmark=addr.get("landmark"),
            city=addr.get("city", ""),
            state=addr.get("state"),
            pincode=str(addr.get("pincode", "")),
            items=rec.get("items") or [],
            source=client.source_label,
            raw_payload=rec,
        )
        if is_new:
            ingested += 1
        else:
            duplicates += 1
    return {"fetched": len(items), "ingested": ingested, "duplicates": duplicates, "source": client.source_label}


def process_due_reminders(db: Session, force_conversation_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Sends at most ONE reminder per unanswered conversation.
    Never sends after STOP, resolution, or human takeover.
    If reminder was already sent and still no customer reply, escalates to ops desk.
    """
    now = utcnow()
    q = db.query(ReminderJob)
    if force_conversation_id:
        q = q.filter(ReminderJob.conversation_id == force_conversation_id)
    else:
        q = q.filter(ReminderJob.scheduled_for <= now)

    jobs = q.filter(ReminderJob.status.in_(["scheduled", "sent"])).all()
    sent_count = 0
    escalated_count = 0
    skipped_count = 0

    for job in jobs:
        conv = db.query(Conversation).filter(Conversation.id == job.conversation_id).first()
        if not conv:
            job.status = "cancelled"
            continue
        ship = db.query(Shipment).filter(Shipment.id == conv.shipment_id).first()
        pref = (
            db.query(CustomerPreference).filter(CustomerPreference.phone_hash == ship.customer_phone_hash).first()
            if ship
            else None
        )

        # Safety blocks: STOP, resolved, closed, human takeover
        if (
            conv.status in {"resolved", "rto_confirmed", "opted_out", "closed_abusive", "human_handover", "escalated"}
            or conv.human_takeover
            or (pref and pref.opted_out)
        ):
            job.status = "cancelled"
            skipped_count += 1
            continue

        # Check if customer already replied
        has_cust_reply = any(m.sender == "customer" for m in conv.messages)
        if has_cust_reply:
            job.status = "cancelled"
            skipped_count += 1
            continue

        if job.status == "scheduled" and conv.reminder_sent_at is None:
            txt = _reminder_text(conv.language, conv.brand_name, conv.awb)
            db.add(
                Message(
                    conversation_id=conv.id,
                    sender="ai",
                    text=txt,
                    language=conv.language,
                    intent="reminder",
                    is_reminder=True,
                )
            )
            conv.reminder_sent_at = now
            job.status = "sent"
            job.sent_at = now
            # Next check window for escalation
            job.scheduled_for = now
            db.add(
                ShipmentTimelineEvent(
                    awb=conv.awb,
                    timestamp=now,
                    event_type="reminder_sent",
                    description="Single automated reminder sent (no customer reply yet)",
                    source="ai_agent",
                    actor="ReminderScheduler",
                    status="info",
                )
            )
            sent_count += 1
        elif job.status == "sent":
            # Already sent 1 reminder -> never send a 2nd; hand to ops!
            conv.status = "human_handover"
            conv.workflow_stage = "no_reply_escalated"
            if ship:
                ship.ai_resolution_status = "escalated"
                ship.assigned_agent = "Gurugram NDR Desk"
            job.status = "escalated"
            job.escalated_at = now
            db.add(
                ShipmentTimelineEvent(
                    awb=conv.awb,
                    timestamp=now,
                    event_type="human_intervention",
                    description="No customer reply after single reminder; escalated to operations desk",
                    source="system",
                    actor="ReminderScheduler",
                    status="warning",
                )
            )
            escalated_count += 1

    db.commit()
    return {"reminders_sent": sent_count, "escalated": escalated_count, "skipped": skipped_count}
