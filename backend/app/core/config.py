from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = Path(__file__).resolve().parents[2]

load_dotenv(ROOT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _parse_bool(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "Dellivery NDR Rescue")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'dellivery_ndr.db').as_posix()}")

    CORS_ORIGINS: List[str] = [
        o.strip()
        for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173").split(",")
        if o.strip()
    ]

    TMS_BASE_URL: str = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
    TMS_API_KEY: str = os.getenv("TMS_API_KEY", "").strip()
    TMS_MODE: str = os.getenv("TMS_MODE", "auto").strip().lower()
    TMS_RATE_LIMIT_PER_MIN: int = int(os.getenv("TMS_RATE_LIMIT_PER_MIN", "30"))
    TMS_TIMEOUT_SECONDS: float = float(os.getenv("TMS_TIMEOUT_SECONDS", "12"))
    TMS_MAX_RETRIES: int = int(os.getenv("TMS_MAX_RETRIES", "4"))

    ENABLE_EVAL_ENDPOINTS: bool = _parse_bool(os.getenv("ENABLE_EVAL_ENDPOINTS"), default=True)

    REMINDER_DELAY_SECONDS: int = int(os.getenv("REMINDER_DELAY_SECONDS", "1800"))
    ENABLE_BACKGROUND_POLLING: bool = _parse_bool(os.getenv("ENABLE_BACKGROUND_POLLING"), default=False)
    POLL_INTERVAL_SECONDS: int = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))

    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "none").strip().lower()
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "").strip()
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()

    ESTIMATED_AI_COST_PER_CONV_INR: float = float(os.getenv("ESTIMATED_AI_COST_PER_CONV_INR", "0.85"))
    ESTIMATED_WHATSAPP_MSG_COST_INR: float = float(os.getenv("ESTIMATED_WHATSAPP_MSG_COST_INR", "0.35"))
    ESTIMATED_OPS_COST_PER_RESCUE_INR: float = float(os.getenv("ESTIMATED_OPS_COST_PER_RESCUE_INR", "2.50"))
    ESTIMATED_RTO_SAVINGS_PER_SHIPMENT_INR: float = float(os.getenv("ESTIMATED_RTO_SAVINGS_PER_SHIPMENT_INR", "175.0"))

    PILOT_PACK_DIR: Path = ROOT_DIR / "pilot_pack"
    FRONTEND_DIST_DIR: Path = (
        ROOT_DIR / "frontend" / "dist"
        if (ROOT_DIR / "frontend" / "dist").exists()
        else ROOT_DIR / "dist"
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()
