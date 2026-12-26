from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


OutcomeType = Literal[
    "pending",
    "reattempt_scheduled",
    "address_updated",
    "prepaid_switched",
    "rto_confirmed",
    "opted_out",
    "closed_abusive",
    "no_reply_escalated",
    "human_handover",
    "no_promise_offered",
    "off_topic_redirect",
]

LanguageType = Literal["en", "hi", "hinglish", "ta"]


class ConversationOutcome(BaseModel):
    awb: str
    outcome: OutcomeType
    language: LanguageType
    preferred_date: Optional[str] = None
    preferred_slot: Optional[str] = None
    corrected_address: Optional[str] = None
    pincode: Optional[str] = None
    landmark: Optional[str] = None
    customer_confirmed: bool = False
    requires_human: bool = False

    @field_validator("pincode")
    @classmethod
    def validate_pincode_format(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return cleaned


# --- Mandatory Evaluation Endpoints (Section 17) ---
class EvalStartConversationRequest(BaseModel):
    awb: str = Field(..., min_length=1)
    tms_api_key: str = Field(..., min_length=1)


class EvalMessageItem(BaseModel):
    text: str


class EvalStartConversationResponse(BaseModel):
    conversation_id: str
    messages: List[EvalMessageItem]


class EvalSendMessageRequest(BaseModel):
    text: str = Field(..., min_length=1)


class EvalSendMessageResponse(BaseModel):
    messages: List[EvalMessageItem]


# --- Webhook & NDR Ingestion ---
class NDRWebhookCustomer(BaseModel):
    name: str
    phone: str
    preferred_language: Optional[str] = None


class NDRWebhookAddress(BaseModel):
    line1: str
    landmark: Optional[str] = None
    city: str
    state: Optional[str] = None
    pincode: str


class NDRWebhookItem(BaseModel):
    sku: Optional[str] = None
    name: str
    qty: int = 1


class NDRWebhookPayload(BaseModel):
    ndr_id: str
    awb: str
    brand: str
    reason_code: str
    courier_remark: str = ""
    attempt_no: int = 1
    attempted_at: Optional[datetime] = None
    payment_mode: str = "COD"
    cod_amount: float = 0.0
    customer: NDRWebhookCustomer
    address: NDRWebhookAddress
    items: List[NDRWebhookItem] = Field(default_factory=list)


# --- Dashboard & Operations API ---
class StartConversationRequest(BaseModel):
    awb: str
    language: Optional[LanguageType] = None
    force_new: bool = False


class CustomerChatMessageRequest(BaseModel):
    text: str = Field(..., min_length=1)


class OperatorActionRequest(BaseModel):
    operator_id: str = "ops_lead_fatima"
    text: Optional[str] = None
    notes: Optional[str] = None
    resolution_action: Optional[Literal["reattempt", "address_update", "prepaid", "rto"]] = None
    preferred_date: Optional[str] = None
    preferred_slot: Optional[Literal["morning", "afternoon", "evening"]] = None
    corrected_address: Optional[str] = None
    landmark: Optional[str] = None
    pincode: Optional[str] = None


class BrandConfigUpdate(BaseModel):
    tone: Optional[str] = None
    supported_languages: Optional[List[str]] = None
    allowed_actions: Optional[List[str]] = None
    allow_cod_to_prepaid: Optional[bool] = None
    reminder_delay_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    escalation_rules: Optional[Dict[str, Any]] = None
    templates: Optional[Dict[str, str]] = None


class SettingsUpdateRequest(BaseModel):
    tms_mode: Optional[Literal["auto", "live", "local_sandbox"]] = None
    tms_api_key: Optional[str] = None
    reminder_delay_seconds: Optional[int] = Field(default=None, ge=10, le=86400)
    estimated_ai_cost_per_conv_inr: Optional[float] = Field(default=None, ge=0.0)
    estimated_whatsapp_msg_cost_inr: Optional[float] = Field(default=None, ge=0.0)
    estimated_ops_cost_per_rescue_inr: Optional[float] = Field(default=None, ge=0.0)
    estimated_rto_savings_per_shipment_inr: Optional[float] = Field(default=None, ge=0.0)
