from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}{uid}" if prefix else uid


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    tone: Mapped[str] = mapped_column(String(40), default="warm_professional", nullable=False)
    supported_languages: Mapped[List[str]] = mapped_column(JSON, default=lambda: ["en", "hi", "hinglish", "ta"])
    allowed_actions: Mapped[List[str]] = mapped_column(
        JSON,
        default=lambda: ["reattempt", "address_update", "prepaid", "rto"],
    )
    allow_cod_to_prepaid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reminder_delay_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    escalation_rules: Mapped[Dict[str, Any]] = mapped_column(
        JSON,
        default=lambda: {
            "escalate_after_no_reply": True,
            "escalate_on_abuse": True,
            "escalate_on_high_value_cod_inr": 2500,
        },
    )
    templates: Mapped[Dict[str, str]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    awb: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    brand_id: Mapped[Optional[int]] = mapped_column(ForeignKey("brands.id"), nullable=True, index=True)
    brand_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_phone_masked: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_phone_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    preferred_language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    address_line1: Mapped[str] = mapped_column(String(255), nullable=False)
    address_landmark: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    city: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    state: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    pincode: Mapped[str] = mapped_column(String(16), nullable=False, index=True)

    payment_mode: Mapped[str] = mapped_column(String(20), default="COD", nullable=False)
    cod_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    items: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)

    status: Mapped[str] = mapped_column(String(40), default="ndr_open", nullable=False, index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ai_resolution_status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False, index=True)
    assigned_agent: Mapped[str] = mapped_column(String(80), default="AI Recovery Agent", nullable=False)
    last_reason_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    last_courier_remark: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_ndr_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    tms_source: Mapped[str] = mapped_column(String(40), default="local_sandbox_adapter", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    ndr_events: Mapped[List["NDREvent"]] = relationship(back_populates="shipment", cascade="all, delete-orphan")
    conversations: Mapped[List["Conversation"]] = relationship(back_populates="shipment", cascade="all, delete-orphan")


class NDREvent(Base):
    __tablename__ = "ndr_events"
    __table_args__ = (
        UniqueConstraint("ndr_id", name="uq_ndr_events_ndr_id"),
        Index("ix_ndr_events_reason_status", "reason_code", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ndr_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True)
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    brand_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    courier_remark: Mapped[str] = mapped_column(String(255), nullable=False)
    attempt_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(40), default="seed", nullable=False)
    raw_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    shipment: Mapped["Shipment"] = relationship(back_populates="ndr_events")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("conv_"))
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False, index=True)
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ndr_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    brand_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(20), default="en", nullable=False, index=True)

    status: Mapped[str] = mapped_column(String(40), default="active", nullable=False, index=True)
    # active | awaiting_confirmation | resolved | rto_confirmed | opted_out | closed_abusive | human_handover | escalated
    workflow_stage: Mapped[str] = mapped_column(String(64), default="initiated", nullable=False)
    current_intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    human_takeover: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    assigned_operator: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    # Stores partial extracted slots (date, slot, line1, landmark, pincode, etc.) across turns
    state_data: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    tms_api_key_override: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_eval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    reminder_sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    shipment: Mapped["Shipment"] = relationship(back_populates="conversations")
    messages: Mapped[List["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="Message.created_at"
    )
    outcomes: Mapped[List["ConversationOutcomeRecord"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("msg_"))
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender: Mapped[str] = mapped_column(String(24), nullable=False)  # customer | ai | operator | system
    text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_reminder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dedupe_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class ConversationOutcomeRecord(Base):
    __tablename__ = "conversation_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    outcome: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(20), nullable=False)
    preferred_date: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    preferred_slot: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    corrected_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    pincode: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    landmark: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    customer_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_human: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tms_synced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    raw_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    conversation: Mapped["Conversation"] = relationship(back_populates="outcomes")


class TMSOperation(Base):
    __tablename__ = "tms_operations"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_tms_ops_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("op_"))
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    conversation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    operation_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    # reattempt | address_update | payment_mode | rto | opt_out
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    # pending | succeeded | failed | uncertain
    source: Mapped[str] = mapped_column(String(40), default="live_tms_api", nullable=False)
    # live_tms_api | local_sandbox_adapter
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    request_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    response_payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reconciled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ShipmentTimelineEvent(Base):
    __tablename__ = "shipment_timeline"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)  # tms | ai_agent | customer | operator | system
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="info", nullable=False)  # success | warning | error | info
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)


class CustomerPreference(Base):
    __tablename__ = "customer_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    awb: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    opted_out_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    preferred_language: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ReminderJob(Base):
    __tablename__ = "reminder_jobs"
    __table_args__ = (
        UniqueConstraint("conversation_id", name="uq_reminder_conversation_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False, index=True)
    # scheduled | sent | cancelled | escalated
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class HumanIntervention(Base):
    __tablename__ = "human_interventions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    awb: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    operator_id: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)  # takeover | reply | resume_ai | manual_resolve
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("eval_"))
    run_name: Mapped[str] = mapped_column(String(120), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    accuracy_pct: Mapped[float] = mapped_column(Float, nullable=False)
    intent_accuracy_pct: Mapped[float] = mapped_column(Float, nullable=False)
    language_accuracy_pct: Mapped[float] = mapped_column(Float, nullable=False)
    outcome_accuracy_pct: Mapped[float] = mapped_column(Float, nullable=False)
    safety_compliance_pct: Mapped[float] = mapped_column(Float, nullable=False)
    tms_correctness_pct: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_cost_per_rescue_inr: Mapped[float] = mapped_column(Float, nullable=False)
    breakdown_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    errors_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AgentMetric(Base):
    __tablename__ = "agent_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    metric_date: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    total_ndrs: Mapped[int] = mapped_column(Integer, default=0)
    customers_contacted: Mapped[int] = mapped_column(Integer, default=0)
    resolved_count: Mapped[int] = mapped_column(Integer, default=0)
    rescued_count: Mapped[int] = mapped_column(Integer, default=0)
    rto_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_resolution_minutes: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost_inr: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_rto_saved_inr: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
