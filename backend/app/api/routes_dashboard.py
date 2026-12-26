from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import (
    Conversation,
    ConversationOutcomeRecord,
    Message,
    NDREvent,
    Shipment,
    ShipmentTimelineEvent,
    TMSOperation,
)

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def get_dashboard_overview(
    brand: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    ship_q = db.query(Shipment)
    ndr_q = db.query(NDREvent)
    conv_q = db.query(Conversation)

    if brand and brand != "All Brands":
        ship_q = ship_q.filter(Shipment.brand_name == brand)
        ndr_q = ndr_q.filter(NDREvent.brand_name == brand)
        conv_q = conv_q.filter(Conversation.brand_name == brand)

    total_ndrs = ndr_q.count()
    total_shipments = ship_q.count()

    # Conversations stats
    all_convs = conv_q.all()
    customers_contacted = len({c.awb for c in all_convs})
    resolved_convs = [c for c in all_convs if c.status in {"resolved", "rto_confirmed"}]
    rescued_shipments = ship_q.filter(
        Shipment.status.in_(["reattempt_scheduled", "address_updated", "prepaid_switched"])
    ).count()
    rto_confirmed = ship_q.filter(Shipment.status == "rto_confirmed").count()

    active_conversations = [c for c in all_convs if c.status in {"active", "awaiting_confirmation", "human_handover"}]
    pending_replies = [
        c for c in all_convs
        if c.status == "active" and not any(m.sender == "customer" for m in c.messages)
    ]

    decided_total = rescued_shipments + rto_confirmed
    rescue_rate_pct = round((rescued_shipments / decided_total) * 100.0, 1) if decided_total else 0.0

    # Average resolution time in minutes from real resolved conversations
    durations: List[float] = []
    for c in resolved_convs:
        if c.resolved_at and c.created_at:
            diff_min = max(0.1, (c.resolved_at - c.created_at).total_seconds() / 60.0)
            durations.append(diff_min)
    avg_resolution_min = round(sum(durations) / len(durations), 1) if durations else 0.0

    estimated_rto_saved_inr = round(rescued_shipments * settings.ESTIMATED_RTO_SAVINGS_PER_SHIPMENT_INR, 2)
    total_ai_ops_cost = (
        len(all_convs) * (settings.ESTIMATED_AI_COST_PER_CONV_INR + 2 * settings.ESTIMATED_WHATSAPP_MSG_COST_INR)
        + rescued_shipments * settings.ESTIMATED_OPS_COST_PER_RESCUE_INR
    )
    cost_per_rescue = round(total_ai_ops_cost / rescued_shipments, 2) if rescued_shipments else 0.0

    # Chart 1: NDR events by failure reason
    reason_rows = (
        ndr_q.with_entities(NDREvent.reason_code, func.count(NDREvent.id))
        .group_by(NDREvent.reason_code)
        .all()
    )
    by_reason = [{"reason": r, "count": cnt} for r, cnt in reason_rows]

    # Chart 2: Daily recovery trend (by NDR attempted_at date)
    daily_map: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"date": "", "ndrs": 0, "rescued": 0, "rto": 0})
    for ev in ndr_q.order_by(NDREvent.attempted_at.asc()).all():
        d = ev.attempted_at.strftime("%Y-%m-%d")
        daily_map[d]["date"] = d
        daily_map[d]["ndrs"] += 1
    for s in ship_q.all():
        if s.last_ndr_at:
            d = s.last_ndr_at.strftime("%Y-%m-%d")
            daily_map[d]["date"] = d
            if s.status in {"reattempt_scheduled", "address_updated", "prepaid_switched"}:
                daily_map[d]["rescued"] += 1
            elif s.status == "rto_confirmed":
                daily_map[d]["rto"] += 1
    daily_trend = [daily_map[k] for k in sorted(daily_map.keys())]

    # Chart 3: Rescheduled vs Address Corrected vs Prepaid vs RTO
    outcome_mix = [
        {"name": "Re-attempt Scheduled", "value": ship_q.filter(Shipment.status == "reattempt_scheduled").count()},
        {"name": "Address Corrected", "value": ship_q.filter(Shipment.status == "address_updated").count()},
        {"name": "Prepaid Switched", "value": ship_q.filter(Shipment.status == "prepaid_switched").count()},
        {"name": "RTO Confirmed", "value": rto_confirmed},
    ]

    # Chart 4: Language-wise conversation statistics
    lang_map: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"language": "", "conversations": 0, "resolved": 0})
    for c in all_convs:
        lang_map[c.language]["language"] = c.language
        lang_map[c.language]["conversations"] += 1
        if c.status in {"resolved", "rto_confirmed"}:
            lang_map[c.language]["resolved"] += 1
    if not lang_map:
        # Include preferred_language distribution from seeded shipments when conversations haven't started yet
        pref_rows = (
            ship_q.with_entities(Shipment.preferred_language, func.count(Shipment.id))
            .group_by(Shipment.preferred_language)
            .all()
        )
        for lang_val, cnt in pref_rows:
            lbl = lang_val or "unknown"
            lang_map[lbl] = {"language": lbl, "conversations": 0, "seeded_customers": cnt, "resolved": 0}
    by_language = list(lang_map.values())

    # Chart 5: Brand-wise rescue performance
    brand_rows = (
        ship_q.with_entities(Shipment.brand_name, Shipment.status, func.count(Shipment.id))
        .group_by(Shipment.brand_name, Shipment.status)
        .all()
    )
    brand_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"brand": "", "total": 0, "rescued": 0, "rto": 0, "open": 0})
    for b_name, st, cnt in brand_rows:
        brand_stats[b_name]["brand"] = b_name
        brand_stats[b_name]["total"] += cnt
        if st in {"reattempt_scheduled", "address_updated", "prepaid_switched"}:
            brand_stats[b_name]["rescued"] += cnt
        elif st == "rto_confirmed":
            brand_stats[b_name]["rto"] += cnt
        else:
            brand_stats[b_name]["open"] += cnt
    by_brand = sorted(brand_stats.values(), key=lambda x: x["total"], reverse=True)

    # Chart 6: Hourly customer response rate (from actual messages + NDR timestamps)
    hour_buckets: Dict[int, Dict[str, Any]] = {
        h: {"hour": f"{h:02d}:00", "ndrs": 0, "customer_replies": 0, "response_rate_pct": 0.0}
        for h in range(24)
    }
    for ev in ndr_q.all():
        h = ev.attempted_at.hour
        hour_buckets[h]["ndrs"] += 1
    conv_ids = [c.id for c in all_convs]
    if conv_ids:
        cust_msgs = db.query(Message).filter(Message.conversation_id.in_(conv_ids), Message.sender == "customer").all()
        for m in cust_msgs:
            h = m.created_at.hour
            hour_buckets[h]["customer_replies"] += 1
    for h in range(24):
        n = hour_buckets[h]["ndrs"]
        r = hour_buckets[h]["customer_replies"]
        hour_buckets[h]["response_rate_pct"] = round(min(100.0, (r / n) * 100.0), 1) if n else 0.0
    hourly_response = [hour_buckets[h] for h in range(24)]

    # Feeds
    recent_ndrs = (
        ndr_q.order_by(NDREvent.attempted_at.desc())
        .limit(8)
        .all()
    )
    failed_tms_ops = (
        db.query(TMSOperation)
        .filter(TMSOperation.status.in_(["failed", "uncertain"]))
        .order_by(TMSOperation.updated_at.desc())
        .limit(10)
        .all()
    )
    recent_activity = (
        db.query(ShipmentTimelineEvent)
        .order_by(ShipmentTimelineEvent.timestamp.desc(), ShipmentTimelineEvent.id.desc())
        .limit(12)
        .all()
    )

    return {
        "kpis": {
            "total_ndr_events": total_ndrs,
            "total_shipments": total_shipments,
            "customers_contacted": customers_contacted,
            "successfully_resolved": len(resolved_convs),
            "shipments_rescued": rescued_shipments,
            "rto_confirmed": rto_confirmed,
            "rescue_success_rate_pct": rescue_rate_pct,
            "avg_resolution_minutes": avg_resolution_min,
            "estimated_rto_cost_saved_inr": estimated_rto_saved_inr,
            "estimated_cost_per_rescue_inr": cost_per_rescue,
            "active_conversations_count": len(active_conversations),
            "pending_customer_replies_count": len(pending_replies),
            "failed_tms_writes_count": len(failed_tms_ops),
        },
        "charts": {
            "by_reason": by_reason,
            "daily_trend": daily_trend,
            "outcome_mix": outcome_mix,
            "by_language": by_language,
            "by_brand": by_brand,
            "hourly_response": hourly_response,
        },
        "feeds": {
            "recent_ndrs": [
                {
                    "ndr_id": e.ndr_id,
                    "awb": e.awb,
                    "brand": e.brand_name,
                    "reason_code": e.reason_code,
                    "courier_remark": e.courier_remark,
                    "attempt_no": e.attempt_no,
                    "attempted_at": e.attempted_at.isoformat(),
                    "status": e.status,
                }
                for e in recent_ndrs
            ],
            "active_conversations": [
                {
                    "id": c.id,
                    "awb": c.awb,
                    "brand": c.brand_name,
                    "language": c.language,
                    "reason_code": c.reason_code,
                    "status": c.status,
                    "human_takeover": c.human_takeover,
                    "updated_at": c.updated_at.isoformat(),
                }
                for c in sorted(active_conversations, key=lambda x: x.updated_at, reverse=True)[:8]
            ],
            "pending_replies": [
                {
                    "id": c.id,
                    "awb": c.awb,
                    "brand": c.brand_name,
                    "language": c.language,
                    "created_at": c.created_at.isoformat(),
                }
                for c in pending_replies[:8]
            ],
            "failed_tms_writes": [
                {
                    "id": op.id,
                    "awb": op.awb,
                    "operation_type": op.operation_type,
                    "status": op.status,
                    "source": op.source,
                    "error_message": op.error_message,
                    "updated_at": op.updated_at.isoformat(),
                }
                for op in failed_tms_ops
            ],
            "agent_activity": [
                {
                    "id": ev.id,
                    "awb": ev.awb,
                    "event_type": ev.event_type,
                    "description": ev.description,
                    "source": ev.source,
                    "actor": ev.actor,
                    "status": ev.status,
                    "timestamp": ev.timestamp.isoformat(),
                }
                for ev in recent_activity
            ],
        },
    }
