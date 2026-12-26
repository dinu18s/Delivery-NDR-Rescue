from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Brand, NDREvent, Shipment, ShipmentTimelineEvent, utcnow
from app.services.pii_masker import hash_phone, mask_phone

logger = logging.getLogger("dellivery.seed")

DEFAULT_BRANDS: List[Dict[str, Any]] = [
    {"name": "Wakefit", "slug": "wakefit", "tone": "warm_professional", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 30},
    {"name": "Plum", "slug": "plum", "tone": "casual_friendly", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 25},
    {"name": "boAt", "slug": "boat", "tone": "casual_friendly", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 20},
    {"name": "Sugar Cosmetics", "slug": "sugar-cosmetics", "tone": "casual_friendly", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 30},
    {"name": "Mamaearth", "slug": "mamaearth", "tone": "warm_professional", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 30},
    {"name": "Bewakoof", "slug": "bewakoof", "tone": "casual_friendly", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 20},
    {"name": "Lenskart Lite", "slug": "lenskart-lite", "tone": "warm_professional", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 30},
    {"name": "Bombay Shaving Co", "slug": "bombay-shaving-co", "tone": "warm_professional", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 30},
    {"name": "Snitch", "slug": "snitch", "tone": "casual_friendly", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 20},
    {"name": "The Souled Store", "slug": "the-souled-store", "tone": "casual_friendly", "allow_cod_to_prepaid": True, "reminder_delay_minutes": 25},
]


def _parse_iso(ts: str | None) -> datetime:
    if not ts:
        return utcnow()
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return utcnow()


def ensure_brands(db: Session) -> Dict[str, Brand]:
    existing = {b.name: b for b in db.query(Brand).all()}
    for item in DEFAULT_BRANDS:
        if item["name"] not in existing:
            b = Brand(
                name=item["name"],
                slug=item["slug"],
                tone=item["tone"],
                supported_languages=["en", "hi", "hinglish", "ta"],
                allowed_actions=["reattempt", "address_update", "prepaid", "rto"],
                allow_cod_to_prepaid=item["allow_cod_to_prepaid"],
                reminder_delay_minutes=item["reminder_delay_minutes"],
            )
            db.add(b)
            existing[b.name] = b
    db.commit()
    return {b.name: b for b in db.query(Brand).all()}


def seed_pilot_pack_if_empty(db: Session) -> int:
    brands = ensure_brands(db)
    existing_count = db.query(Shipment).count()
    if existing_count > 0:
        return 0

    settings = get_settings()
    ndr_path = settings.PILOT_PACK_DIR / "ndr_events.jsonl"
    if not ndr_path.exists():
        logger.warning("Pilot pack file not found at %s; skipping local JSONL seed.", ndr_path)
        return 0

    logger.info("Seeding 2,000 NDR events from %s...", ndr_path)
    inserted = 0
    batch_shipments: List[Shipment] = []
    batch_events: List[NDREvent] = []
    batch_timeline: List[ShipmentTimelineEvent] = []

    with open(ndr_path, "r", encoding="utf-8") as fh:
        records = [json.loads(line) for line in fh if line.strip()]

    for rec in records:
        awb = rec["awb"]
        brand_name = rec["brand"]
        if brand_name not in brands:
            b = Brand(
                name=brand_name,
                slug=brand_name.lower().replace(" ", "-"),
                tone="warm_professional",
            )
            db.add(b)
            db.flush()
            brands[brand_name] = b

        cust = rec.get("customer") or {}
        addr = rec.get("address") or {}
        attempted_at = _parse_iso(rec.get("attempted_at"))

        ship = Shipment(
            awb=awb,
            brand_id=brands[brand_name].id,
            brand_name=brand_name,
            customer_name=cust.get("name", "Customer"),
            customer_phone_masked=mask_phone(cust.get("phone")),
            customer_phone_hash=hash_phone(cust.get("phone")),
            preferred_language=cust.get("preferred_language"),
            address_line1=addr.get("line1", ""),
            address_landmark=addr.get("landmark"),
            city=addr.get("city", ""),
            state=addr.get("state"),
            pincode=str(addr.get("pincode", "")),
            payment_mode=rec.get("payment_mode", "COD"),
            cod_amount=float(rec.get("cod_amount", 0.0)),
            items=rec.get("items") or [],
            status="ndr_open",
            attempt_count=int(rec.get("attempt_no", 1)),
            ai_resolution_status="pending",
            assigned_agent="AI Recovery Agent",
            last_reason_code=rec.get("reason_code"),
            last_courier_remark=rec.get("courier_remark"),
            last_ndr_at=attempted_at,
            tms_source="local_sandbox_adapter",
        )
        batch_shipments.append(ship)
        inserted += 1

    db.add_all(batch_shipments)
    db.flush()

    ship_id_by_awb = {s.awb: s.id for s in batch_shipments}

    for rec in records:
        awb = rec["awb"]
        attempted_at = _parse_iso(rec.get("attempted_at"))
        created_est = attempted_at - timedelta(hours=28)
        attempt_ts = attempted_at - timedelta(minutes=2)

        batch_events.append(
            NDREvent(
                ndr_id=rec["ndr_id"],
                shipment_id=ship_id_by_awb[awb],
                awb=awb,
                brand_name=rec["brand"],
                reason_code=rec["reason_code"],
                courier_remark=rec.get("courier_remark", ""),
                attempt_no=int(rec.get("attempt_no", 1)),
                attempted_at=attempted_at,
                status="open",
                source="pilot_pack_seed",
                raw_payload=rec,
            )
        )
        batch_timeline.extend(
            [
                ShipmentTimelineEvent(
                    awb=awb,
                    timestamp=created_est,
                    event_type="order_created",
                    description=f"COD order created for {rec['brand']} (₹{rec.get('cod_amount', 0)})",
                    source="tms",
                    actor="BrandOMS",
                    status="info",
                ),
                ShipmentTimelineEvent(
                    awb=awb,
                    timestamp=attempt_ts,
                    event_type="delivery_attempt",
                    description=f"Delivery attempt #{rec.get('attempt_no', 1)} made by courier",
                    source="tms",
                    actor="CourierApp",
                    status="warning",
                ),
                ShipmentTimelineEvent(
                    awb=awb,
                    timestamp=attempted_at,
                    event_type="ndr_generated",
                    description=f"NDR generated: {rec['reason_code']} — {rec.get('courier_remark', '')}",
                    source="tms",
                    actor="DelliveryTMS",
                    status="error",
                ),
            ]
        )

    db.add_all(batch_events)
    db.add_all(batch_timeline)
    db.commit()
    logger.info("Seeded %d shipments and %d NDR events.", inserted, len(batch_events))
    return inserted
