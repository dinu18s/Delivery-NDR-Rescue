from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.services.tms_client import TMSClient

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    tms = TMSClient()
    return {
        "ok": db_ok,
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "database": "connected" if db_ok else "error",
        "tms_mode": settings.TMS_MODE,
        "tms_source": tms.source_label,
        "tms_base_url": settings.TMS_BASE_URL,
        "eval_endpoints_enabled": settings.ENABLE_EVAL_ENDPOINTS,
    }
