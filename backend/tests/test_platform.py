from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import Brand, CustomerPreference, Shipment, TMSOperation
from app.services.ai_agent import NDRRecoveryAgent, resolve_reattempt_date
from app.services.ndr_processor import ingest_webhook_ndr, process_due_reminders
from app.services.pii_masker import hash_phone, mask_address, mask_phone, sanitize_for_llm
from app.services.tms_client import TMSClient, TMSRateLimiter
from app.schemas.schemas import NDRWebhookAddress, NDRWebhookCustomer, NDRWebhookPayload


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db = TestingSession()
    db.add(Brand(name="boAt", slug="boat", tone="casual_friendly", allow_cod_to_prepaid=True))
    db.commit()
    try:
        yield db
    finally:
        db.close()


def _make_shipment(db, awb: str = "DLVTEST001", reason: str = "CUSTOMER_NOT_REACHABLE", lang: str = "en", phone: str = "9876543210") -> Shipment:
    brand = db.query(Brand).filter(Brand.name == "boAt").first()
    ship = Shipment(
        awb=awb,
        brand_id=brand.id,
        brand_name="boAt",
        customer_name="Aarav Sharma",
        customer_phone_masked=mask_phone(phone),
        customer_phone_hash=hash_phone(phone),
        preferred_language=lang,
        address_line1="12 MG Road",
        city="Bengaluru",
        pincode="560001",
        payment_mode="COD",
        cod_amount=999.0,
        status="ndr_open",
        last_reason_code=reason,
    )
    db.add(ship)
    db.commit()
    db.refresh(ship)
    return ship


# ---------------------------------------------------------------------------
# TMS Client Tests: 500 retries, rate limiting, pagination, lost-write reconciliation, dedupe
# ---------------------------------------------------------------------------
def test_tms_retries_500_and_succeeds():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 3:
            return httpx.Response(500, json={"error": {"code": "INTERNAL"}})
        return httpx.Response(200, json={"items": [{"awb": "DLV1"}], "next_page": None})

    transport = httpx.MockTransport(handler)
    client = TMSClient(api_key="test-key", mode="live", transport=transport)
    res = asyncio.run(client.fetch_ndr_events(page=1, per_page=50))
    assert attempts["count"] == 3
    assert res["items"][0]["awb"] == "DLV1"


def test_tms_pagination():
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params.get("page", "1"))
        if page == 1:
            return httpx.Response(200, json={"items": [{"awb": "A1"}], "next_page": 2})
        return httpx.Response(200, json={"items": [{"awb": "A2"}], "next_page": None})

    client = TMSClient(api_key="test-key", mode="live", transport=httpx.MockTransport(handler))
    all_items = asyncio.run(client.fetch_all_open_ndrs())
    assert [i["awb"] for i in all_items] == ["A1", "A2"]


def test_tms_rate_limiter_enforces_cap():
    async def run():
        limiter = TMSRateLimiter(max_per_minute=2)
        t0 = time.monotonic()
        await limiter.acquire("k1")
        await limiter.acquire("k1")
        # 2 acquisitions should be immediate
        assert time.monotonic() - t0 < 0.2

    asyncio.run(run())


def test_tms_lost_write_response_reconciles_and_prevents_duplicate(db_session):
    ship = _make_shipment(db_session, awb="DLVRECON01")
    post_calls = {"count": 0}
    seen_idem_keys = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/reattempt"):
            post_calls["count"] += 1
            seen_idem_keys.append(request.headers.get("Idempotency-Key"))
            # Simulate lost response / 500 after TMS actually processed it
            return httpx.Response(500, json={"error": {"code": "TIMEOUT"}})
        if request.method == "GET" and request.url.path == "/v1/shipments/DLVRECON01":
            return httpx.Response(
                200,
                json={
                    "awb": "DLVRECON01",
                    "status": "reattempt_scheduled",
                    "timeline": [{"event_type": "reattempt_scheduled", "description": "2026-12-28"}],
                },
            )
        return httpx.Response(404)

    client = TMSClient(api_key="test-key", mode="live", transport=httpx.MockTransport(handler))
    client.max_retries = 0  # Fail immediately to trigger uncertain-write reconciliation

    op = asyncio.run(
        client.schedule_reattempt(
            db_session,
            awb=ship.awb,
            date_str="2026-12-28",
            slot="evening",
            note="Test lost response",
        )
    )
    assert op.status == "succeeded"
    assert op.reconciled is True
    assert post_calls["count"] == 1
    assert seen_idem_keys[0].startswith("reattempt:DLVRECON01:")

    # Calling again must NOT send a duplicate POST
    op2 = asyncio.run(
        client.schedule_reattempt(
            db_session,
            awb=ship.awb,
            date_str="2026-12-28",
            slot="evening",
            note="Duplicate attempt",
        )
    )
    assert op2.id == op.id
    assert post_calls["count"] == 1


# ---------------------------------------------------------------------------
# AI Agent Multilingual, Safety, & Workflow Tests
# ---------------------------------------------------------------------------
def test_agent_reattempt_english_and_sunday_skip(db_session):
    # 2026-12-26 is Saturday; +1 day is Sunday -> should adjust to Monday 2026-12-28
    from datetime import datetime, timezone, timedelta
    sat = datetime(2026, 12, 26, 12, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    date_str, eff, sun_adj = resolve_reattempt_date(1, base_dt=sat)
    assert sun_adj is True
    assert date_str == "2026-12-28"

    ship = _make_shipment(db_session, awb="DLVEN01", reason="CUSTOMER_NOT_REACHABLE", lang="en")
    agent = NDRRecoveryAgent()
    tms = TMSClient(mode="local_sandbox")

    conv, _ = asyncio.run(agent.start_conversation(db_session, shipment=ship, reason_code="CUSTOMER_NOT_REACHABLE"))
    r1 = asyncio.run(agent.process_customer_message(db_session, conv=conv, customer_text="Please deliver tomorrow evening", tms_client=tms))
    assert "confirm" in r1[0].text.lower()
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == ship.awb).count() == 0

    r2 = asyncio.run(agent.process_customer_message(db_session, conv=conv, customer_text="Yes, correct", tms_client=tms))
    assert "scheduled" in r2[0].text.lower()
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == ship.awb, TMSOperation.status == "succeeded").count() == 1


def test_agent_wrong_address_invalid_pincode_then_valid_hinglish(db_session):
    ship = _make_shipment(db_session, awb="DLVADDR01", reason="ADDRESS_ISSUE", lang="hinglish")
    agent = NDRRecoveryAgent()
    tms = TMSClient(mode="local_sandbox")
    conv, _ = asyncio.run(agent.start_conversation(db_session, shipment=ship, reason_code="ADDRESS_ISSUE"))

    r1 = asyncio.run(
        agent.process_customer_message(
            db_session,
            conv=conv,
            customer_text="Address galat hai. Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 41102",
            tms_client=tms,
        )
    )
    assert "41102" in r1[0].text
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == ship.awb).count() == 0

    r2 = asyncio.run(agent.process_customer_message(db_session, conv=conv, customer_text="Sorry, 411021 hai", tms_client=tms))
    assert "411021" in r2[0].text
    r3 = asyncio.run(agent.process_customer_message(db_session, conv=conv, customer_text="Haan sahi hai", tms_client=tms))
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == ship.awb, TMSOperation.operation_type == "address_update", TMSOperation.status == "succeeded").count() == 1
    assert "411021" in r3[0].text


def test_agent_hindi_prepaid_and_tamil_rto(db_session):
    ship_hi = _make_shipment(db_session, awb="DLVHI01", reason="COD_NOT_READY", lang="hi")
    agent = NDRRecoveryAgent()
    tms = TMSClient(mode="local_sandbox")
    conv_hi, _ = asyncio.run(agent.start_conversation(db_session, shipment=ship_hi, reason_code="COD_NOT_READY", language="hi"))
    asyncio.run(agent.process_customer_message(db_session, conv=conv_hi, customer_text="नकद नहीं था। क्या मैं ऑनलाइन भुगतान कर सकता हूँ?", tms_client=tms))
    asyncio.run(agent.process_customer_message(db_session, conv=conv_hi, customer_text="हाँ, सही है", tms_client=tms))
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == "DLVHI01", TMSOperation.operation_type == "payment_mode").count() == 1

    ship_ta = _make_shipment(db_session, awb="DLVTA01", reason="CUSTOMER_REFUSED", lang="ta")
    conv_ta, _ = asyncio.run(agent.start_conversation(db_session, shipment=ship_ta, reason_code="CUSTOMER_REFUSED", language="ta"))
    asyncio.run(agent.process_customer_message(db_session, conv=conv_ta, customer_text="நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்.", tms_client=tms))
    asyncio.run(agent.process_customer_message(db_session, conv=conv_ta, customer_text="ஆம், சரி", tms_client=tms))
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == "DLVTA01", TMSOperation.operation_type == "rto").count() == 1


def test_safety_stop_abuse_offtopic_nopromise_and_takeover(db_session):
    agent = NDRRecoveryAgent()
    tms = TMSClient(mode="local_sandbox")

    # 1. STOP opt-out (and verify same phone is globally blocked across new shipments)
    s1 = _make_shipment(db_session, awb="DLVSTOP01", phone="9876543211")
    c1, _ = asyncio.run(agent.start_conversation(db_session, shipment=s1, reason_code="CUSTOMER_NOT_REACHABLE"))
    r_stop = asyncio.run(agent.process_customer_message(db_session, conv=c1, customer_text="STOP", tms_client=tms))
    assert len(r_stop) == 1
    assert c1.status == "opted_out"
    r_after = asyncio.run(agent.process_customer_message(db_session, conv=c1, customer_text="hello", tms_client=tms))
    assert r_after == []

    s1_dup = _make_shipment(db_session, awb="DLVSTOP02", phone="9876543211")
    with pytest.raises(ValueError, match="opted out"):
        asyncio.run(agent.start_conversation(db_session, shipment=s1_dup, reason_code="CUSTOMER_NOT_REACHABLE"))

    # 2. Abusive -> closed politely, no TMS write
    s2 = _make_shipment(db_session, awb="DLVABUSE01", phone="9876543212")
    c2, _ = asyncio.run(agent.start_conversation(db_session, shipment=s2, reason_code="CUSTOMER_NOT_REACHABLE"))
    asyncio.run(agent.process_customer_message(db_session, conv=c2, customer_text="You people are useless idiots", tms_client=tms))
    assert c2.status == "closed_abusive"
    assert db_session.query(TMSOperation).filter(TMSOperation.awb == "DLVABUSE01").count() == 0

    # 3. Discount demand -> no promise
    s3 = _make_shipment(db_session, awb="DLVDISC01", reason="COD_NOT_READY", phone="9876543213")
    c3, _ = asyncio.run(agent.start_conversation(db_session, shipment=s3, reason_code="COD_NOT_READY"))
    r_disc = asyncio.run(agent.process_customer_message(db_session, conv=c3, customer_text="Give me 20% discount and I will accept it", tms_client=tms))
    assert "cannot offer" in r_disc[0].text.lower() or "cannot" in r_disc[0].text.lower()

    # 4. Off-topic -> redirect
    r_off = asyncio.run(agent.process_customer_message(db_session, conv=c3, customer_text="What is the cricket score today?", tms_client=tms))
    assert "delivery" in r_off[0].text.lower() or "order" in r_off[0].text.lower()

    # 5. Human takeover pauses AI
    c3.human_takeover = True
    db_session.commit()
    r_paused = asyncio.run(agent.process_customer_message(db_session, conv=c3, customer_text="Tomorrow morning please", tms_client=tms))
    assert r_paused == []


def test_webhook_deduplication_and_single_reminder_rule(db_session):
    payload = NDRWebhookPayload(
        ndr_id="NDR_WH_001",
        awb="DLVWH001",
        brand="boAt",
        reason_code="CUSTOMER_NOT_REACHABLE",
        courier_remark="Switched off",
        customer=NDRWebhookCustomer(name="Riya Sen", phone="9876500001", preferred_language="en"),
        address=NDRWebhookAddress(line1="22 Park St", city="Mumbai", pincode="400001"),
    )
    res1 = asyncio.run(ingest_webhook_ndr(db_session, payload))
    assert res1["status"] == "ingested"
    res2 = asyncio.run(ingest_webhook_ndr(db_session, payload))
    assert res2["status"] == "duplicate_ignored"

    # Single reminder then escalate
    conv_id = res1["conversation_id"]
    rem1 = process_due_reminders(db_session, force_conversation_id=conv_id)
    assert rem1["reminders_sent"] == 1
    rem2 = process_due_reminders(db_session, force_conversation_id=conv_id)
    assert rem2["reminders_sent"] == 0
    assert rem2["escalated"] == 1


def test_pii_masking():
    assert mask_phone("9167021521") == "+91-91******21"
    assert "9876543210" not in sanitize_for_llm("Call me on 9876543210 at Flat 302, Green Park")
    assert "Flat 302" not in sanitize_for_llm("Call me on 9876543210 at Flat 302, Green Park")
    assert "108" not in mask_address("108, Civil Lines", city="Mumbai", pincode="400013")
