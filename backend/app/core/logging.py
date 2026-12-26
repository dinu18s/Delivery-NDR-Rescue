from __future__ import annotations

import logging
import re
from app.core.config import get_settings

PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)")
BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


def scrub_sensitive_text(text: str) -> str:
    if not text:
        return text
    scrubbed = PHONE_RE.sub(lambda m: m.group(0)[:2] + "******" + m.group(0)[-2:], text)
    scrubbed = BEARER_RE.sub(r"\1[REDACTED]", scrubbed)
    return scrubbed


class PIIScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    scrub_sensitive_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: scrub_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def setup_logging() -> logging.Logger:
    settings = get_settings()
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    root_logger = logging.getLogger()
    pii_filter = PIIScrubFilter()
    for handler in root_logger.handlers:
        handler.addFilter(pii_filter)
    logger = logging.getLogger("dellivery")
    logger.setLevel(level)
    return logger
