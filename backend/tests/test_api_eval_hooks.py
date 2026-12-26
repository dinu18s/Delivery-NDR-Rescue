from __future__ import annotations

import os
import json
import httpx
from fastapi.testclient import TestClient

os.environ["ENABLE_EVAL_ENDPOINTS"] = "true"
os.environ["TMS_MODE"] = "local_sandbox"

from app.main import app  # noqa: E402
from app.db.database import Base, engine, SessionLocal  # noqa: E402
from app.services.seed_service import seed_pilot_pack_if_empty  # noqa: E402


def test_health_and_eval_endpoints_end_to_end():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_pilot_pack_if_empty(db)

    with TestClient(app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["ok"] is True

        # Start eval conversation via mandatory hook using LOCAL_SANDBOX adapter
        start_resp = client.post(
            "/api/eval/conversations",
            json={"awb": "DLVSAMPLE100000", "tms_api_key": "LOCAL_SANDBOX"},
        )
        assert start_resp.status_code == 200
        data = start_resp.json()
        assert "conversation_id" in data
        assert len(data["messages"]) == 1
        conv_id = data["conversation_id"]

        # Send customer message 1
        m1 = client.post(
            f"/api/eval/conversations/{conv_id}/messages",
            json={"text": "Please deliver tomorrow evening"},
        )
        assert m1.status_code == 200
        assert len(m1.json()["messages"]) == 1

        # Confirm
        m2 = client.post(
            f"/api/eval/conversations/{conv_id}/messages",
            json={"text": "Yes, correct"},
        )
        assert m2.status_code == 200
        assert "scheduled" in m2.json()["messages"][0]["text"].lower()

        # Dashboard overview returns real DB metrics
        ov = client.get("/api/dashboard/overview")
        assert ov.status_code == 200
        assert ov.json()["kpis"]["total_ndr_events"] >= 2000
