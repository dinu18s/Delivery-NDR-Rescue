from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import Brand
from app.schemas.schemas import BrandConfigUpdate, SettingsUpdateRequest
from app.services.tms_client import TMSClient

router = APIRouter(prefix="/api", tags=["brands_and_settings"])


@router.get("/brands")
def list_brands(db: Session = Depends(get_db)):
    brands = db.query(Brand).order_by(Brand.name.asc()).all()
    return {
        "items": [
            {
                "id": b.id,
                "name": b.name,
                "slug": b.slug,
                "tone": b.tone,
                "supported_languages": b.supported_languages,
                "allowed_actions": b.allowed_actions,
                "allow_cod_to_prepaid": b.allow_cod_to_prepaid,
                "reminder_delay_minutes": b.reminder_delay_minutes,
                "escalation_rules": b.escalation_rules,
                "templates": b.templates,
            }
            for b in brands
        ]
    }


@router.patch("/brands/{brand_id}")
def update_brand(brand_id: int, payload: BrandConfigUpdate, db: Session = Depends(get_db)):
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    if payload.tone is not None:
        brand.tone = payload.tone
    if payload.supported_languages is not None:
        brand.supported_languages = payload.supported_languages
    if payload.allowed_actions is not None:
        brand.allowed_actions = payload.allowed_actions
    if payload.allow_cod_to_prepaid is not None:
        brand.allow_cod_to_prepaid = payload.allow_cod_to_prepaid
    if payload.reminder_delay_minutes is not None:
        brand.reminder_delay_minutes = payload.reminder_delay_minutes
    if payload.escalation_rules is not None:
        brand.escalation_rules = payload.escalation_rules
    if payload.templates is not None:
        brand.templates = payload.templates
    db.commit()
    db.refresh(brand)
    return {
        "id": brand.id,
        "name": brand.name,
        "tone": brand.tone,
        "supported_languages": brand.supported_languages,
        "allowed_actions": brand.allowed_actions,
        "allow_cod_to_prepaid": brand.allow_cod_to_prepaid,
        "reminder_delay_minutes": brand.reminder_delay_minutes,
        "escalation_rules": brand.escalation_rules,
        "templates": brand.templates,
    }


@router.get("/settings")
def get_runtime_settings():
    settings = get_settings()
    tms = TMSClient()
    return {
        "tms_base_url": settings.TMS_BASE_URL,
        "tms_mode": settings.TMS_MODE,
        "tms_source": tms.source_label,
        "tms_api_key_configured": bool(settings.TMS_API_KEY),
        "tms_rate_limit_per_min": settings.TMS_RATE_LIMIT_PER_MIN,
        "eval_endpoints_enabled": settings.ENABLE_EVAL_ENDPOINTS,
        "reminder_delay_seconds": settings.REMINDER_DELAY_SECONDS,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_configured": bool(settings.LLM_API_KEY),
        "cost_model": {
            "estimated_ai_cost_per_conv_inr": settings.ESTIMATED_AI_COST_PER_CONV_INR,
            "estimated_whatsapp_msg_cost_inr": settings.ESTIMATED_WHATSAPP_MSG_COST_INR,
            "estimated_ops_cost_per_rescue_inr": settings.ESTIMATED_OPS_COST_PER_RESCUE_INR,
            "estimated_rto_savings_per_shipment_inr": settings.ESTIMATED_RTO_SAVINGS_PER_SHIPMENT_INR,
            "note": "Configurable estimates (no live billing provider connected).",
        },
        "sandbox_notice": (
            "Remote /v1/sandbox/tenants returned HTTP 500 during build; "
            "LocalSandboxTMSAdapter is active for local exploration while live TMS API keys "
            "connect directly to TMS_BASE_URL."
            if not settings.TMS_API_KEY
            else "Live TMS API key configured."
        ),
    }


@router.patch("/settings")
def update_runtime_settings(payload: SettingsUpdateRequest):
    settings = get_settings()
    if payload.tms_mode is not None:
        settings.TMS_MODE = payload.tms_mode
    if payload.tms_api_key is not None:
        settings.TMS_API_KEY = payload.tms_api_key.strip()
    if payload.reminder_delay_seconds is not None:
        settings.REMINDER_DELAY_SECONDS = payload.reminder_delay_seconds
    if payload.estimated_ai_cost_per_conv_inr is not None:
        settings.ESTIMATED_AI_COST_PER_CONV_INR = payload.estimated_ai_cost_per_conv_inr
    if payload.estimated_whatsapp_msg_cost_inr is not None:
        settings.ESTIMATED_WHATSAPP_MSG_COST_INR = payload.estimated_whatsapp_msg_cost_inr
    if payload.estimated_ops_cost_per_rescue_inr is not None:
        settings.ESTIMATED_OPS_COST_PER_RESCUE_INR = payload.estimated_ops_cost_per_rescue_inr
    if payload.estimated_rto_savings_per_shipment_inr is not None:
        settings.ESTIMATED_RTO_SAVINGS_PER_SHIPMENT_INR = payload.estimated_rto_savings_per_shipment_inr
    return get_runtime_settings()
