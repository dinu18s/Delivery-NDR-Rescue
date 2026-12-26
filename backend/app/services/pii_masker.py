from __future__ import annotations

import hashlib
import re
from typing import Optional

PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[-\s]?)?([6-9]\d{9})(?!\d)")
HOUSE_ADDR_RE = re.compile(
    r"\b(?:Flat|House|Plot|H\.?\s*No\.?|Door|Apartment|Apt)\s*[#:\-]?\s*[A-Za-z0-9\-/]+",
    re.IGNORECASE,
)


def mask_phone(phone: str | None) -> str:
    if not phone:
        return "******"
    digits = re.sub(r"\D", "", phone)
    if len(digits) >= 10:
        core = digits[-10:]
        return f"+91-{core[:2]}******{core[-2:]}"
    if len(digits) >= 4:
        return f"{digits[:2]}****{digits[-2:]}"
    return "******"


def hash_phone(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) >= 10:
        digits = digits[-10:]
    return hashlib.sha256(digits.encode("utf-8")).hexdigest()


def mask_address(line1: str | None, landmark: Optional[str] = None, city: Optional[str] = None, pincode: Optional[str] = None) -> str:
    if not line1:
        parts = [p for p in [city, pincode] if p]
        return ", ".join(parts) if parts else "[REDACTED ADDRESS]"
    tokens = [t.strip() for t in line1.split(",") if t.strip()]
    if len(tokens) > 1:
        masked_first = re.sub(r"[A-Za-z0-9]", "*", tokens[0])
        masked = ", ".join([masked_first] + tokens[1:])
    else:
        masked = line1[:4] + "****" if len(line1) > 4 else "****"
    extras = [p for p in [city, pincode] if p]
    return f"{masked} ({', '.join(extras)})" if extras else masked


def mask_customer_name(name: str | None) -> str:
    if not name:
        return "Customer"
    parts = name.strip().split()
    if len(parts) == 1:
        return parts[0][0] + "***" if len(parts[0]) > 1 else parts[0]
    return f"{parts[0]} {parts[-1][0]}."


def sanitize_for_llm(text: str) -> str:
    """Scrub phone numbers and street/house numbers before sending any prompt to an external LLM."""
    if not text:
        return text
    cleaned = PHONE_RE.sub("[PHONE_MASKED]", text)
    cleaned = HOUSE_ADDR_RE.sub("[ADDRESS_UNIT]", cleaned)
    return cleaned
