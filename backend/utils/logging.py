"""Logging setup with automatic secret/API-key redaction."""

import logging
import re

SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_-]{12,})"),
    re.compile(r"(AIza[A-Za-z0-9_-]{20,})"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password|authorization)\s*[:=]\s*['\"]?([A-Za-z0-9._-]{8,})['\"]?"),
]


def redact_secrets(text: str) -> str:
    """Mask likely secrets or API keys inside log messages."""
    redacted = text
    redacted = SECRET_PATTERNS[0].sub("[REDACTED_KEY]", redacted)
    redacted = SECRET_PATTERNS[1].sub("[REDACTED_KEY]", redacted)
    redacted = SECRET_PATTERNS[2].sub(r"\1=[REDACTED]", redacted)
    return redacted


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips potential credentials from every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            record.args = tuple(
                redact_secrets(str(arg)) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger once with secret redaction."""
    root = logging.getLogger()
    root.setLevel(level.upper())
    if not any(isinstance(f, SecretRedactionFilter) for f in root.filters):
        root.addFilter(SecretRedactionFilter())
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        handler.addFilter(SecretRedactionFilter())
        root.addHandler(handler)
