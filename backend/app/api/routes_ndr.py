from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Conversation, NDREvent, Shipment, ShipmentTimelineEvent, TMSOperation
from app.services.pii_masker import mask_address, mask_customer_name
from app.services.tms_client import TMSClient

router = APIRouter(prefix="/api", tags=["ndr"])


def _apply_ndr_filters(
    q,
    *,
    reason: Optional[str],
    status: Optional[str],
    brand: Optional[str],
    language: Optional[str],
    ai_status: Optional[str],
    search: Optional[str],
    date_from: Optional[str],
    date_to: Optional[str],
):
    if reason and reason != "ALL":
        q = q.filter(Shipment.last_reason_code == reason)
    if status and status != "ALL":
        q = q.filter(Shipment.status == status)
    if brand and brand != "All Brands":
        q = q.filter(Shipment.brand_name == brand)
    if language and language != "ALL":
        if language == "unknown":
            q = q.filter(Shipment.preferred_language.is_(None))
        else:
            q = q.filter(Shipment.preferred_language == language)
    if ai_status and ai_status != "ALL":
        q = q.filter(Shipment.ai_resolution_status == ai_status)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Shipment.awb.ilike(term), Shipment.customer_name.ilike(term), Shipment.city.ilike(term)))
    if date_from:
        try:
            dt = datetime.fromisoformat(date_from)
            q = q.filter(Shipment.last_ndr_at >= dt)
        except ValueError:
            pass
    if date_to:
        try:
            dt = datetime.fromisoformat(date_to)
            q = q.filter(Shipment.last_ndr_at <= dt)
        except ValueError:
            pass
    return q


def _serialize_shipment_row(s: Shipment, latest_conv: Optional[Conversation]) -> dict:
    return {
        "id": s.id,
        "awb": s.awb,
        "customer_name_masked": mask_customer_name(s.customer_name),
        "customer_name": s.customer_name,
        "phone_masked": s.customer_phone_masked,
        "brand": s.brand_name,
        "cod_amount": s.cod_amount,
        "payment_mode": s.payment_mode,
        "reason_code": s.last_reason_code,
        "courier_remark": s.last_courier_remark,
        "ndr_timestamp": s.last_ndr_at.isoformat() if s.last_ndr_at else None,
        "attempt_count": s.attempt_count,
        "status": s.status,
        "ai_resolution_status": s.ai_resolution_status,
        "assigned_agent": s.assigned_agent,
        "preferred_language": s.preferred_language,
        "city": s.city,
        "pincode": s.pincode,
        "address_masked": mask_address(s.address_line1, s.address_landmark, s.city, s.pincode),
        "tms_source": s.tms_source,
        "conversation_id": latest_conv.id if latest_conv else None,
        "conversation_status": latest_conv.status if latest_conv else None,
    }


@router.get("/ndr")
def list_ndr_shipments(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    reason: Optional[str] = None,
    status: Optional[str] = None,
    brand: Optional[str] = None,
    language: Optional[str] = None,
    ai_status: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = _apply_ndr_filters(
        db.query(Shipment),
        reason=reason,
        status=status,
        brand=brand,
        language=language,
        ai_status=ai_status,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )
    total = q.count()
    rows = q.order_by(Shipment.last_ndr_at.desc(), Shipment.id.desc()).offset((page - 1) * per_page).limit(per_page).all()

    awbs = [r.awb for r in rows]
    convs = db.query(Conversation).filter(Conversation.awb.in_(awbs)).order_by(Conversation.created_at.desc()).all() if awbs else []
    conv_by_awb = {}
    for c in convs:
        if c.awb not in conv_by_awb:
            conv_by_awb[c.awb] = c

    return {
        "items": [_serialize_shipment_row(s, conv_by_awb.get(s.awb)) for s in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": max(1, (total + per_page - 1) // per_page),
    }


@router.get("/ndr/export.csv")
def export_ndr_csv(
    reason: Optional[str] = None,
    status: Optional[str] = None,
    brand: Optional[str] = None,
    language: Optional[str] = None,
    ai_status: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = _apply_ndr_filters(
        db.query(Shipment),
        reason=reason,
        status=status,
        brand=brand,
        language=language,
        ai_status=ai_status,
        search=search,
        date_from=None,
        date_to=None,
    )
    rows = q.order_by(Shipment.last_ndr_at.desc()).limit(2000).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "AWB", "Brand", "Customer (Masked)", "Phone (Masked)", "City", "Pincode",
        "Payment Mode", "COD Amount", "Failure Reason", "Attempt Count",
        "Status", "AI Resolution Status", "Language", "NDR Timestamp",
    ])
    for s in rows:
        writer.writerow([
            s.awb,
            s.brand_name,
            mask_customer_name(s.customer_name),
            s.customer_phone_masked,
            s.city,
            s.pincode,
            s.payment_mode,
            s.cod_amount,
            s.last_reason_code,
            s.attempt_count,
            s.status,
            s.ai_resolution_status,
            s.preferred_language or "auto",
            s.last_ndr_at.isoformat() if s.last_ndr_at else "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=dellivery_ndr_report.csv"},
    )


@router.get("/shipments/{awb}")
def get_shipment_detail(awb: str, db: Session = Depends(get_db)):
    ship = db.query(Shipment).filter(Shipment.awb == awb).first()
    if not ship:
        raise HTTPException(status_code=404, detail=f"Shipment {awb} not found")

    timeline = (
        db.query(ShipmentTimelineEvent)
        .filter(ShipmentTimelineEvent.awb == awb)
        .order_by(ShipmentTimelineEvent.timestamp.asc(), ShipmentTimelineEvent.id.asc())
        .all()
    )
    ops = db.query(TMSOperation).filter(TMSOperation.awb == awb).order_by(TMSOperation.created_at.desc()).all()
    convs = db.query(Conversation).filter(Conversation.awb == awb).order_by(Conversation.created_at.desc()).all()
    ndrs = db.query(NDREvent).filter(NDREvent.awb == awb).order_by(NDREvent.attempted_at.desc()).all()

    return {
        "shipment": {
            "awb": ship.awb,
            "brand": ship.brand_name,
            "customer_name_masked": mask_customer_name(ship.customer_name),
            "phone_masked": ship.customer_phone_masked,
            "preferred_language": ship.preferred_language,
            "address_masked": mask_address(ship.address_line1, ship.address_landmark, ship.city, ship.pincode),
            "city": ship.city,
            "pincode": ship.pincode,
            "payment_mode": ship.payment_mode,
            "cod_amount": ship.cod_amount,
            "items": ship.items,
            "status": ship.status,
            "attempt_count": ship.attempt_count,
            "ai_resolution_status": ship.ai_resolution_status,
            "assigned_agent": ship.assigned_agent,
            "last_reason_code": ship.last_reason_code,
            "courier_remark": ship.last_courier_remark,
            "last_courier_remark": ship.last_courier_remark,
            "last_ndr_at": ship.last_ndr_at.isoformat() if ship.last_ndr_at else None,
            "tms_source": ship.tms_source,
        },
        "ndr_events": [
            {
                "ndr_id": e.ndr_id,
                "reason_code": e.reason_code,
                "courier_remark": e.courier_remark,
                "attempt_no": e.attempt_no,
                "attempted_at": e.attempted_at.isoformat(),
                "status": e.status,
                "source": e.source,
            }
            for e in ndrs
        ],
        "timeline": [
            {
                "id": t.id,
                "timestamp": t.timestamp.isoformat(),
                "event_type": t.event_type,
                "description": t.description,
                "source": t.source,
                "actor": t.actor,
                "status": t.status,
                "metadata": t.metadata_json,
            }
            for t in timeline
        ],
        "tms_operations": [
            {
                "id": op.id,
                "operation_type": op.operation_type,
                "idempotency_key": op.idempotency_key,
                "correlation_id": op.correlation_id,
                "status": op.status,
                "source": op.source,
                "attempt_count": op.attempt_count,
                "reconciled": op.reconciled,
                "error_message": op.error_message,
                "request_payload": op.request_payload,
                "response_payload": op.response_payload,
                "updated_at": op.updated_at.isoformat(),
            }
            for op in ops
        ],
        "conversations": [
            {
                "id": c.id,
                "status": c.status,
                "language": c.language,
                "human_takeover": c.human_takeover,
                "created_at": c.created_at.isoformat(),
            }
            for c in convs
        ],
    }


@router.get("/tms/operations")
def list_tms_operations(status: Optional[str] = None, limit: int = 50, db: Session = Depends(get_db)):
    q = db.query(TMSOperation)
    if status and status != "ALL":
        q = q.filter(TMSOperation.status == status)
    ops = q.order_by(TMSOperation.updated_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": op.id,
                "awb": op.awb,
                "conversation_id": op.conversation_id,
                "operation_type": op.operation_type,
                "idempotency_key": op.idempotency_key,
                "correlation_id": op.correlation_id,
                "status": op.status,
                "source": op.source,
                "attempt_count": op.attempt_count,
                "reconciled": op.reconciled,
                "error_message": op.error_message,
                "request_payload": op.request_payload,
                "updated_at": op.updated_at.isoformat(),
            }
            for op in ops
        ]
    }


@router.post("/tms/operations/{op_id}/retry")
async def retry_tms_operation(op_id: str, db: Session = Depends(get_db)):
    op = db.query(TMSOperation).filter(TMSOperation.id == op_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="TMS operation not found")
    if op.status == "succeeded":
        return {"status": "already_succeeded", "operation_id": op.id}

    tms = TMSClient()
    p = op.request_payload or {}
    if op.operation_type == "reattempt":
        res = await tms.schedule_reattempt(
            db,
            awb=op.awb,
            date_str=p.get("date", ""),
            slot=p.get("slot", "morning"),
            note=p.get("note", "Manual retry"),
            conversation_id=op.conversation_id,
            idempotency_key=op.idempotency_key,
        )
    elif op.operation_type == "address_update":
        res = await tms.update_address(
            db,
            awb=op.awb,
            line1=p.get("line1", ""),
            landmark=p.get("landmark", ""),
            city=p.get("city", ""),
            pincode=p.get("pincode", ""),
            conversation_id=op.conversation_id,
            idempotency_key=op.idempotency_key,
        )
    elif op.operation_type == "payment_mode":
        res = await tms.update_payment_mode(
            db,
            awb=op.awb,
            mode=p.get("mode", "prepaid"),
            conversation_id=op.conversation_id,
            idempotency_key=op.idempotency_key,
        )
    elif op.operation_type == "rto":
        res = await tms.confirm_rto(
            db,
            awb=op.awb,
            reason=p.get("reason", "Manual retry RTO"),
            conversation_id=op.conversation_id,
            idempotency_key=op.idempotency_key,
        )
    elif op.operation_type == "opt_out":
        res = await tms.opt_out_customer(
            db,
            awb=op.awb,
            conversation_id=op.conversation_id,
            idempotency_key=op.idempotency_key,
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported operation_type {op.operation_type}")

    return {"status": res.status, "operation_id": res.id, "reconciled": res.reconciled, "source": res.source}


@router.get("/pincodes/{pincode}/validate")
async def validate_pincode(pincode: str):
    tms = TMSClient()
    return await tms.check_pincode(pincode)
