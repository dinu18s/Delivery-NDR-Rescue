from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.schemas.schemas import NDRWebhookPayload
from app.services.ndr_processor import ingest_webhook_ndr, poll_tms_ndrs, process_due_reminders
from app.services.tms_client import TMSClient

router = APIRouter(prefix="/api", tags=["webhooks_and_jobs"])


@router.post("/webhooks/ndr")
async def receive_ndr_webhook(
    payload: NDRWebhookPayload,
    auto_activate: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    return await ingest_webhook_ndr(db, payload, auto_activate_agent=auto_activate)


@router.post("/tms/poll")
async def trigger_tms_poll(db: Session = Depends(get_db)):
    client = TMSClient()
    return await poll_tms_ndrs(db, tms=client)


@router.post("/reminders/process")
def run_due_reminders(db: Session = Depends(get_db)):
    return process_due_reminders(db)
