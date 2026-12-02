"""Structured logging and per-run artifact directory helpers."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SECRET_PATTERNS = [
    re.compile(r"gsk_[A-Za-z0-9_-]{10,}"),
    re.compile(r"AIza[A-Za-z0-9_-]{15,}"),
]


def redact_secrets(text: str) -> str:
    """Redact known API key patterns from log lines."""
    out = text
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED_KEY]", out)
    return out


class JsonLineFormatter(logging.Formatter):
    """Format log records as single-line JSON for machine-readable run logs."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_secrets(record.getMessage()),
        }
        extra_data = getattr(record, "extra_data", None)
        if isinstance(extra_data, dict):
            payload["data"] = extra_data
        if record.exc_info:
            payload["exc"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(runs_dir: str | Path = "runs", level: int = logging.INFO) -> logging.Logger:
    """Configure root agenttrap logger with console output and JSONL file output."""
    runs_path = Path(runs_dir)
    runs_path.mkdir(parents=True, exist_ok=True)
    log_file = runs_path / "agenttrap.jsonl"

    logger = logging.getLogger("agenttrap")
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = False

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(JsonLineFormatter())

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    return logger


def ensure_task_run_dir(runs_dir: str | Path, task_id: str) -> Path:
    """Create and return the artifact directory for a single task."""
    task_dir = Path(runs_dir) / "tasks" / task_id
    task_dir.mkdir(parents=True, exist_ok=True)
    return task_dir
