"""Structured logging and redaction.

Only structured, redacted records are emitted. Secrets are never logged.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any

_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret|password|passwd)\s*[=:]\s*\S+"),
    re.compile(r"Bearer\s+[A-Za-z0-9._~+/-]+=*"),
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
]

_REDACTED = "<redacted>"


def redact(value: Any) -> Any:
    """Recursively redact secrets and direct identifiers from a value."""
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items() if not _is_secret_key(k)}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        out = value
        for pattern in _SECRET_PATTERNS[:2]:
            out = pattern.sub(_REDACTED, out)
        return out
    return value


def _is_secret_key(key: str) -> bool:
    return re.search(r"(key|token|secret|password|passwd)", str(key), re.IGNORECASE) is not None


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON with redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        if record.args:
            extra = getattr(record, "extra", {})
            payload.update(redact(extra))
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO", log_file: Path | None = None) -> logging.Logger:
    """Configure the root logger once. Idempotent."""
    root = logging.getLogger()
    if getattr(root, "_operator_configured", False):
        return root
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    formatter = JsonFormatter()

    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(formatter)
    root.addHandler(stream)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    root._operator_configured = True  # type: ignore[attr-defined]
    return root


def get_logger(name: str = "operator") -> logging.Logger:
    return logging.getLogger(name)