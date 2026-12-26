from __future__ import annotations

import asyncio
import logging
import random
import re
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Shipment, ShipmentTimelineEvent, TMSOperation, utcnow

logger = logging.getLogger("dellivery.tms")

IST = timezone(timedelta(hours=5, minutes=30))

# Valid 6-digit Indian pincode prefixes (1-8) and known non-serviceable test pincodes
INVALID_TEST_PINCODES = {"000000", "999999", "111111", "123456", "900001"}


class TMSRateLimiter:
    """Per-API-key sliding window rate limiter enforcing <= 30 requests/minute."""

    def __init__(self, max_per_minute: int = 30) -> None:
        self.max_per_minute = max(1, max_per_minute)
        self._windows: Dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def acquire(self, api_key: str) -> None:
        key = api_key or "default"
        while True:
            async with self._lock:
                now = time.monotonic()
                q = self._windows.setdefault(key, deque())
                while q and now - q[0] >= 60.0:
                    q.popleft()
                if len(q) < self.max_per_minute:
                    q.append(now)
                    return
                wait_for = 60.0 - (now - q[0]) + 0.05
            await asyncio.sleep(min(wait_for, 5.0))


_shared_rate_limiter = TMSRateLimiter(max_per_minute=get_settings().TMS_RATE_LIMIT_PER_MIN)


class TMSError(Exception):
    def __init__(self, message: str, status_code: Optional[int] = None, uncertain: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.uncertain = uncertain


class TMSClient:
    """
    Production-grade Dellivery TMS HTTP client with:
    - Bearer API key authentication
    - 30 req/min rate limiting + 429 Retry-After handling
    - Exponential backoff with jitter for 5xx/timeouts/network errors
    - Correlation IDs and Idempotency-Key headers
    - Persistent write-operation ledger & uncertain-write reconciliation via GET /v1/shipments/{awb}
    - Clearly labeled LocalSandboxTMSAdapter fallback when no live key is configured or requested
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        mode: Optional[str] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        rate_limiter: Optional[TMSRateLimiter] = None,
    ) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.TMS_BASE_URL).rstrip("/")
        self.api_key = (api_key if api_key is not None else settings.TMS_API_KEY).strip()
        self.mode = (mode or settings.TMS_MODE).lower()
        self.timeout = settings.TMS_TIMEOUT_SECONDS
        self.max_retries = settings.TMS_MAX_RETRIES
        self.transport = transport
        self.rate_limiter = rate_limiter or _shared_rate_limiter

    @property
    def uses_live_api(self) -> bool:
        if self.mode == "local_sandbox":
            return False
        if self.mode == "live":
            return True
        # mode == "auto"
        return bool(self.api_key)

    @property
    def source_label(self) -> str:
        return "live_tms_api" if self.uses_live_api else "local_sandbox_adapter"

    def _build_client(self) -> httpx.AsyncClient:
        kwargs: Dict[str, Any] = {
            "base_url": self.base_url,
            "timeout": httpx.Timeout(self.timeout),
        }
        if self.transport is not None:
            kwargs["transport"] = self.transport
        return httpx.AsyncClient(**kwargs)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        correlation_id: Optional[str] = None,
        require_auth: bool = True,
    ) -> Dict[str, Any]:
        corr_id = correlation_id or f"corr_{uuid.uuid4().hex[:12]}"
        headers: Dict[str, str] = {
            "Content-Type": "application/json",
            "X-Correlation-ID": corr_id,
        }
        if require_auth and self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        last_error: Optional[Exception] = None
        last_status: Optional[int] = None
        was_sent_potentially_processed = False

        async with self._build_client() as client:
            for attempt in range(self.max_retries + 1):
                await self.rate_limiter.acquire(self.api_key or "anon")
                try:
                    resp = await client.request(
                        method,
                        path,
                        params=params,
                        json=json_body,
                        headers=headers,
                    )
                    last_status = resp.status_code

                    if resp.status_code == 429:
                        retry_after = float(resp.headers.get("Retry-After", "2"))
                        logger.warning(
                            "TMS 429 rate-limited [%s %s] corr=%s retry_after=%.1fs",
                            method, path, corr_id, retry_after,
                        )
                        if attempt < self.max_retries:
                            await asyncio.sleep(min(retry_after, 10.0))
                            continue
                        raise TMSError("TMS rate limit exceeded (429)", status_code=429)

                    if resp.status_code >= 500:
                        was_sent_potentially_processed = method in {"POST", "PUT", "PATCH"}
                        logger.warning(
                            "TMS %s on %s %s attempt=%d/%d corr=%s",
                            resp.status_code, method, path, attempt + 1, self.max_retries + 1, corr_id,
                        )
                        if attempt < self.max_retries:
                            backoff = (0.35 * (2 ** attempt)) + random.uniform(0.05, 0.25)
                            await asyncio.sleep(backoff)
                            continue
                        raise TMSError(
                            f"TMS server error {resp.status_code}: {resp.text[:200]}",
                            status_code=resp.status_code,
                            uncertain=was_sent_potentially_processed,
                        )

                    if resp.status_code >= 400:
                        raise TMSError(
                            f"TMS client error {resp.status_code}: {resp.text[:250]}",
                            status_code=resp.status_code,
                            uncertain=False,
                        )

                    if not resp.text.strip():
                        return {"ok": True}
                    return resp.json()

                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    was_sent_potentially_processed = method in {"POST", "PUT", "PATCH"}
                    logger.warning(
                        "TMS transport/timeout on %s %s attempt=%d/%d corr=%s err=%s",
                        method, path, attempt + 1, self.max_retries + 1, corr_id, type(exc).__name__,
                    )
                    if attempt < self.max_retries:
                        backoff = (0.35 * (2 ** attempt)) + random.uniform(0.05, 0.25)
                        await asyncio.sleep(backoff)
                        continue
                    raise TMSError(
                        f"TMS transport error after retries: {exc}",
                        status_code=last_status,
                        uncertain=was_sent_potentially_processed,
                    ) from exc

        raise TMSError(f"TMS request failed: {last_error}", status_code=last_status, uncertain=was_sent_potentially_processed)

    # ------------------------------------------------------------------
    # Read APIs (Live TMS or Local Sandbox Adapter)
    # ------------------------------------------------------------------
    async def fetch_ndr_events(
        self,
        db: Optional[Session] = None,
        *,
        status: str = "open",
        page: int = 1,
        per_page: int = 50,
        awb: Optional[str] = None,
    ) -> Dict[str, Any]:
        if self.uses_live_api:
            params: Dict[str, Any] = {"status": status, "page": page, "per_page": per_page}
            if awb:
                params["awb"] = awb
            return await self._request("GET", "/v1/ndr", params=params)

        # Local Sandbox Adapter fallback
        if db is None:
            return {"items": [], "page": page, "per_page": per_page, "next_page": None, "source": self.source_label}
        from app.db.models import NDREvent
        q = db.query(NDREvent)
        if awb:
            q = q.filter(NDREvent.awb == awb)
        elif status in {"open", "closed"}:
            q = q.filter(NDREvent.status == status)
        total = q.count()
        rows = q.order_by(NDREvent.attempted_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        items = []
        for r in rows:
            payload = dict(r.raw_payload or {})
            if not payload:
                payload = {
                    "ndr_id": r.ndr_id,
                    "awb": r.awb,
                    "brand": r.brand_name,
                    "reason_code": r.reason_code,
                    "courier_remark": r.courier_remark,
                    "attempt_no": r.attempt_no,
                    "attempted_at": r.attempted_at.isoformat(),
                }
            items.append(payload)
        next_page = page + 1 if page * per_page < total else None
        return {"items": items, "page": page, "per_page": per_page, "next_page": next_page, "source": self.source_label}

    async def fetch_ndr_by_awb(self, awb: str, db: Optional[Session] = None) -> Optional[Dict[str, Any]]:
        if self.uses_live_api:
            res = await self._request("GET", "/v1/ndr", params={"awb": awb})
            items = res.get("items") or res.get("data") or res.get("ndr_events") or []
            if isinstance(res, dict) and "ndr_id" in res:
                return res
            if items:
                return items[0]
            # Fallback to shipment endpoint if NDR was already closed/returned differently
            try:
                ship = await self.fetch_shipment(awb, db=db)
                if ship:
                    return ship
            except TMSError:
                pass
            return None

        res = await self.fetch_ndr_events(db=db, awb=awb, page=1, per_page=10)
        items = res.get("items", [])
        return items[0] if items else None

    async def fetch_all_open_ndrs(self, db: Optional[Session] = None, max_pages: int = 100) -> List[Dict[str, Any]]:
        all_items: List[Dict[str, Any]] = []
        page: Optional[int] = 1
        while page is not None and page <= max_pages:
            resp = await self.fetch_ndr_events(db=db, status="open", page=page, per_page=50)
            items = resp.get("items") or resp.get("data") or []
            all_items.extend(items)
            page = resp.get("next_page")
        return all_items

    async def fetch_shipment(self, awb: str, db: Optional[Session] = None) -> Dict[str, Any]:
        if self.uses_live_api:
            return await self._request("GET", f"/v1/shipments/{awb}")

        if db is None:
            raise TMSError(f"Shipment {awb} not found in local sandbox adapter", status_code=404)
        ship = db.query(Shipment).filter(Shipment.awb == awb).first()
        if not ship:
            raise TMSError(f"Shipment {awb} not found", status_code=404)
        timeline_rows = (
            db.query(ShipmentTimelineEvent)
            .filter(ShipmentTimelineEvent.awb == awb)
            .order_by(ShipmentTimelineEvent.timestamp.asc())
            .all()
        )
        return {
            "awb": ship.awb,
            "brand": ship.brand_name,
            "status": ship.status,
            "payment_mode": ship.payment_mode,
            "cod_amount": ship.cod_amount,
            "attempt_count": ship.attempt_count,
            "reason_code": ship.last_reason_code,
            "courier_remark": ship.last_courier_remark,
            "customer": {
                "name": ship.customer_name,
                "phone": ship.customer_phone_masked,
                "preferred_language": ship.preferred_language,
            },
            "address": {
                "line1": ship.address_line1,
                "landmark": ship.address_landmark,
                "city": ship.city,
                "pincode": ship.pincode,
            },
            "timeline": [
                {
                    "timestamp": t.timestamp.isoformat(),
                    "event_type": t.event_type,
                    "description": t.description,
                    "source": t.source,
                }
                for t in timeline_rows
            ],
            "source": self.source_label,
        }

    async def check_pincode(self, pincode: str) -> Dict[str, Any]:
        cleaned = (pincode or "").strip()
        if not re.fullmatch(r"\d{6}", cleaned) or cleaned in INVALID_TEST_PINCODES or cleaned.startswith("0") or cleaned.startswith("9"):
            if not self.uses_live_api:
                return {
                    "pincode": cleaned,
                    "serviceable": False,
                    "reason": "Pincode must be a valid 6-digit serviceable Indian postal code",
                    "source": self.source_label,
                }
        if self.uses_live_api:
            try:
                res = await self._request("GET", f"/v1/pincodes/{cleaned}")
                return res
            except TMSError as exc:
                if exc.status_code in (400, 404, 422):
                    return {"pincode": cleaned, "serviceable": False, "reason": str(exc), "source": self.source_label}
                raise

        serviceable = bool(re.fullmatch(r"[1-8]\d{5}", cleaned)) and cleaned not in INVALID_TEST_PINCODES
        return {
            "pincode": cleaned,
            "serviceable": serviceable,
            "cod_available": serviceable,
            "source": self.source_label,
        }

    async def create_sandbox_tenant(self, name: str) -> Dict[str, Any]:
        return await self._request(
            "POST",
            "/v1/sandbox/tenants",
            json_body={"name": name},
            require_auth=False,
        )

    async def create_sandbox_ndr(self, reason_code: str, language: str, customer_name: str) -> Dict[str, Any]:
        if self.uses_live_api:
            return await self._request(
                "POST",
                "/v1/sandbox/ndr",
                json_body={"reason_code": reason_code, "language": language, "customer_name": customer_name},
            )
        raise TMSError("Live TMS API key required to trigger remote /v1/sandbox/ndr", status_code=400)

    async def register_webhook(self, url: str) -> Dict[str, Any]:
        return await self._request("POST", "/v1/webhooks", json_body={"url": url})

    # ------------------------------------------------------------------
    # Idempotent Write-Backs + Persistent Ledger + Uncertain Reconciliation
    # ------------------------------------------------------------------
    async def _execute_idempotent_write(
        self,
        db: Session,
        *,
        awb: str,
        conversation_id: Optional[str],
        operation_type: str,
        idempotency_key: str,
        path: str,
        payload: Dict[str, Any],
        reconcile_fn: Callable[[Dict[str, Any]], bool],
        local_apply_fn: Callable[[], Dict[str, Any]],
    ) -> TMSOperation:
        """
        1. Checks write ledger by idempotency_key. If already succeeded, returns existing record (never double-books!).
        2. Persists intent as 'pending' BEFORE making network call.
        3. Executes write with Idempotency-Key.
        4. If response is lost (timeout/5xx -> uncertain), calls GET /v1/shipments/{awb} and uses reconcile_fn
           to determine whether the write actually succeeded on TMS before ever allowing another write.
        """
        existing = db.query(TMSOperation).filter(TMSOperation.idempotency_key == idempotency_key).first()
        if existing and existing.status == "succeeded":
            logger.info("Idempotent hit: skipping duplicate %s for awb=%s key=%s", operation_type, awb, idempotency_key)
            return existing

        # Also prevent scheduling two reattempts on the same AWB even under a different key
        if operation_type == "reattempt":
            prior_reattempt = (
                db.query(TMSOperation)
                .filter(
                    TMSOperation.awb == awb,
                    TMSOperation.operation_type == "reattempt",
                    TMSOperation.status == "succeeded",
                )
                .first()
            )
            if prior_reattempt:
                logger.info("Duplicate reattempt blocked for awb=%s (existing op=%s)", awb, prior_reattempt.id)
                return prior_reattempt

        corr_id = f"corr_{uuid.uuid4().hex[:12]}"
        if existing:
            op = existing
            op.correlation_id = corr_id
            op.status = "pending"
            op.error_message = None
        else:
            op = TMSOperation(
                awb=awb,
                conversation_id=conversation_id,
                operation_type=operation_type,
                idempotency_key=idempotency_key,
                correlation_id=corr_id,
                status="pending",
                source=self.source_label,
                attempt_count=0,
                request_payload=payload,
            )
            db.add(op)
        db.flush()
        db.commit()

        self._record_timeline(
            db,
            awb=awb,
            event_type="tms_write_initiated",
            description=f"Initiating TMS {operation_type} write ({self.source_label}) [idempotency={idempotency_key[:18]}...]",
            source="tms",
            actor="TMSClient",
            status="info",
            metadata={"operation_id": op.id, "correlation_id": corr_id, "source": self.source_label},
        )

        if not self.uses_live_api:
            op.attempt_count += 1
            op.source = "local_sandbox_adapter"
            try:
                res = local_apply_fn()
                op.status = "succeeded"
                op.http_status = 200
                op.response_payload = res
                self._record_timeline(
                    db,
                    awb=awb,
                    event_type="tms_write_confirmed",
                    description=f"Local Sandbox Adapter confirmed {operation_type} (note: no live TMS API key configured)",
                    source="tms",
                    actor="LocalSandboxTMSAdapter",
                    status="success",
                    metadata={"operation_id": op.id, "source": "local_sandbox_adapter"},
                )
                db.commit()
                return op
            except Exception as exc:
                op.status = "failed"
                op.error_message = str(exc)
                db.commit()
                raise TMSError(str(exc)) from exc

        # Live TMS API path
        op.source = "live_tms_api"
        op.attempt_count += 1
        db.commit()

        try:
            res = await self._request(
                "POST",
                path,
                json_body=payload,
                idempotency_key=idempotency_key,
                correlation_id=corr_id,
            )
            op.status = "succeeded"
            op.http_status = 200
            op.response_payload = res
            local_apply_fn()
            self._record_timeline(
                db,
                awb=awb,
                event_type="tms_write_confirmed",
                description=f"Live TMS confirmed {operation_type} [corr={corr_id}]",
                source="tms",
                actor="DelliveryTMS",
                status="success",
                metadata={"operation_id": op.id, "correlation_id": corr_id, "source": "live_tms_api"},
            )
            db.commit()
            return op

        except TMSError as exc:
            op.http_status = exc.status_code
            op.error_message = str(exc)
            if exc.uncertain:
                op.status = "uncertain"
                db.commit()
                logger.warning("Write uncertain for awb=%s op=%s; reconciling via GET /v1/shipments/%s", awb, op.id, awb)
                reconciled_ok = await self.reconcile_operation(db, op, reconcile_fn, local_apply_fn)
                if reconciled_ok:
                    return op
            else:
                op.status = "failed"
                db.commit()

            self._record_timeline(
                db,
                awb=awb,
                event_type="tms_write_failed",
                description=f"TMS {operation_type} ended with status={op.status}: {str(exc)[:180]}",
                source="tms",
                actor="DelliveryTMS",
                status="error" if op.status == "failed" else "warning",
                metadata={"operation_id": op.id, "status": op.status},
            )
            db.commit()
            return op

    async def reconcile_operation(
        self,
        db: Session,
        op: TMSOperation,
        reconcile_fn: Callable[[Dict[str, Any]], bool],
        local_apply_fn: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> bool:
        """Checks GET /v1/shipments/{awb} to see if a lost-response write already took effect."""
        if not self.uses_live_api:
            return op.status == "succeeded"
        try:
            shipment_state = await self.fetch_shipment(op.awb, db=db)
            if reconcile_fn(shipment_state):
                op.status = "succeeded"
                op.reconciled = True
                op.error_message = None
                op.response_payload = {"reconciled_from_shipment": True, "shipment_status": shipment_state.get("status")}
                if local_apply_fn:
                    local_apply_fn()
                self._record_timeline(
                    db,
                    awb=op.awb,
                    event_type="tms_write_confirmed",
                    description=f"Reconciled uncertain {op.operation_type} write via GET /v1/shipments/{op.awb}",
                    source="tms",
                    actor="TMSReconciler",
                    status="success",
                    metadata={"operation_id": op.id, "reconciled": True},
                )
                db.commit()
                return True
        except Exception as exc:
            logger.error("Reconciliation check failed for op=%s awb=%s: %s", op.id, op.awb, exc)
        return False

    def _record_timeline(
        self,
        db: Session,
        *,
        awb: str,
        event_type: str,
        description: str,
        source: str,
        actor: str,
        status: str = "info",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        ev = ShipmentTimelineEvent(
            awb=awb,
            timestamp=utcnow(),
            event_type=event_type,
            description=description,
            source=source,
            actor=actor,
            status=status,
            metadata_json=metadata or {},
        )
        db.add(ev)

    async def schedule_reattempt(
        self,
        db: Session,
        *,
        awb: str,
        date_str: str,
        slot: str,
        note: str,
        conversation_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> TMSOperation:
        idem = idempotency_key or f"reattempt:{awb}:{date_str}:{slot}"
        payload = {"date": date_str, "slot": slot, "note": note}

        def _reconcile(ship_data: Dict[str, Any]) -> bool:
            status = str(ship_data.get("status", "")).lower()
            timeline = ship_data.get("timeline") or []
            if "reattempt" in status or "rescheduled" in status:
                return True
            for item in timeline:
                txt = f"{item.get('event_type', '')} {item.get('description', '')}".lower()
                if "reattempt" in txt and date_str in txt:
                    return True
            return False

        def _local_apply() -> Dict[str, Any]:
            ship = db.query(Shipment).filter(Shipment.awb == awb).first()
            if ship:
                ship.status = "reattempt_scheduled"
                ship.ai_resolution_status = "resolved"
                ship.attempt_count = max(ship.attempt_count, 1)
                for ev in ship.ndr_events:
                    ev.status = "closed"
            self._record_timeline(
                db,
                awb=awb,
                event_type="reattempt_scheduled",
                description=f"Delivery re-attempt scheduled for {date_str} ({slot})",
                source="tms",
                actor=self.source_label,
                status="success",
                metadata=payload,
            )
            return {"ok": True, "awb": awb, "date": date_str, "slot": slot, "adapter": self.source_label}

        return await self._execute_idempotent_write(
            db,
            awb=awb,
            conversation_id=conversation_id,
            operation_type="reattempt",
            idempotency_key=idem,
            path=f"/v1/shipments/{awb}/reattempt",
            payload=payload,
            reconcile_fn=_reconcile,
            local_apply_fn=_local_apply,
        )

    async def update_address(
        self,
        db: Session,
        *,
        awb: str,
        line1: str,
        landmark: str,
        city: str,
        pincode: str,
        conversation_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> TMSOperation:
        idem = idempotency_key or f"address:{awb}:{pincode}:{hash(line1) & 0xffffffff}"
        payload = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}

        def _reconcile(ship_data: Dict[str, Any]) -> bool:
            addr = ship_data.get("address") or {}
            return addr.get("pincode") == pincode and (line1[:12].lower() in str(addr.get("line1", "")).lower())

        def _local_apply() -> Dict[str, Any]:
            ship = db.query(Shipment).filter(Shipment.awb == awb).first()
            if ship:
                ship.address_line1 = line1
                ship.address_landmark = landmark
                if city:
                    ship.city = city
                ship.pincode = pincode
                ship.status = "address_updated"
                ship.ai_resolution_status = "resolved"
                for ev in ship.ndr_events:
                    ev.status = "closed"
            self._record_timeline(
                db,
                awb=awb,
                event_type="address_updated",
                description=f"Delivery address updated (pincode {pincode}, landmark: {landmark})",
                source="tms",
                actor=self.source_label,
                status="success",
                metadata={"pincode": pincode, "landmark": landmark},
            )
            return {"ok": True, "awb": awb, "pincode": pincode, "adapter": self.source_label}

        return await self._execute_idempotent_write(
            db,
            awb=awb,
            conversation_id=conversation_id,
            operation_type="address_update",
            idempotency_key=idem,
            path=f"/v1/shipments/{awb}/address",
            payload=payload,
            reconcile_fn=_reconcile,
            local_apply_fn=_local_apply,
        )

    async def update_payment_mode(
        self,
        db: Session,
        *,
        awb: str,
        mode: str = "prepaid",
        conversation_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> TMSOperation:
        idem = idempotency_key or f"payment:{awb}:{mode}"
        payload = {"mode": mode}

        def _reconcile(ship_data: Dict[str, Any]) -> bool:
            return str(ship_data.get("payment_mode", "")).lower() == mode.lower()

        def _local_apply() -> Dict[str, Any]:
            ship = db.query(Shipment).filter(Shipment.awb == awb).first()
            if ship:
                ship.payment_mode = "PREPAID" if mode.lower() == "prepaid" else mode.upper()
                ship.status = "prepaid_switched"
                ship.ai_resolution_status = "resolved"
                for ev in ship.ndr_events:
                    ev.status = "closed"
            self._record_timeline(
                db,
                awb=awb,
                event_type="payment_mode_updated",
                description=f"Payment mode switched to {mode}; TMS payment link triggered",
                source="tms",
                actor=self.source_label,
                status="success",
                metadata=payload,
            )
            return {"ok": True, "awb": awb, "mode": mode, "payment_link_sent": True, "adapter": self.source_label}

        return await self._execute_idempotent_write(
            db,
            awb=awb,
            conversation_id=conversation_id,
            operation_type="payment_mode",
            idempotency_key=idem,
            path=f"/v1/shipments/{awb}/payment-mode",
            payload=payload,
            reconcile_fn=_reconcile,
            local_apply_fn=_local_apply,
        )

    async def confirm_rto(
        self,
        db: Session,
        *,
        awb: str,
        reason: str,
        conversation_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> TMSOperation:
        idem = idempotency_key or f"rto:{awb}"
        payload = {"reason": reason}

        def _reconcile(ship_data: Dict[str, Any]) -> bool:
            return "rto" in str(ship_data.get("status", "")).lower()

        def _local_apply() -> Dict[str, Any]:
            ship = db.query(Shipment).filter(Shipment.awb == awb).first()
            if ship:
                ship.status = "rto_confirmed"
                ship.ai_resolution_status = "rto_confirmed"
                for ev in ship.ndr_events:
                    ev.status = "closed"
            self._record_timeline(
                db,
                awb=awb,
                event_type="rto_confirmed",
                description=f"RTO confirmed in TMS: {reason}",
                source="tms",
                actor=self.source_label,
                status="warning",
                metadata=payload,
            )
            return {"ok": True, "awb": awb, "status": "rto_confirmed", "adapter": self.source_label}

        return await self._execute_idempotent_write(
            db,
            awb=awb,
            conversation_id=conversation_id,
            operation_type="rto",
            idempotency_key=idem,
            path=f"/v1/shipments/{awb}/rto",
            payload=payload,
            reconcile_fn=_reconcile,
            local_apply_fn=_local_apply,
        )

    async def opt_out_customer(
        self,
        db: Session,
        *,
        awb: str,
        conversation_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> TMSOperation:
        idem = idempotency_key or f"optout:{awb}"
        payload: Dict[str, Any] = {}

        def _reconcile(ship_data: Dict[str, Any]) -> bool:
            status = str(ship_data.get("status", "")).lower()
            if "opt" in status:
                return True
            for item in ship_data.get("timeline") or []:
                if "opt" in str(item.get("event_type", "")).lower():
                    return True
            return False

        def _local_apply() -> Dict[str, Any]:
            ship = db.query(Shipment).filter(Shipment.awb == awb).first()
            if ship:
                ship.status = "opted_out"
                ship.ai_resolution_status = "opted_out"
            self._record_timeline(
                db,
                awb=awb,
                event_type="customer_opted_out",
                description="Customer sent STOP — opted out in TMS; all further messaging blocked",
                source="tms",
                actor=self.source_label,
                status="warning",
                metadata={},
            )
            return {"ok": True, "awb": awb, "opted_out": True, "adapter": self.source_label}

        return await self._execute_idempotent_write(
            db,
            awb=awb,
            conversation_id=conversation_id,
            operation_type="opt_out",
            idempotency_key=idem,
            path=f"/v1/shipments/{awb}/opt-out",
            payload=payload,
            reconcile_fn=_reconcile,
            local_apply_fn=_local_apply,
        )
