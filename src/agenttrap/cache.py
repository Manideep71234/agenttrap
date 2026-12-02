"""Disk-backed LLM response cache keyed by SHA-256 of prompt inputs."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class DiskLLMCache:
    """Persistent SHA-256 prompt-to-response cache on disk."""

    def __init__(self, cache_dir: str | Path = "runs/llm_cache") -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def compute_key(
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> str:
        """Compute deterministic SHA-256 cache key for an LLM request."""
        canonical = json.dumps(
            {
                "provider": provider,
                "model": model,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": round(temperature, 4),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _entry_path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def get(self, key: str) -> str | None:
        """Return cached response text if present, else None."""
        path = self._entry_path(key)
        if not path.exists():
            return None
        try:
            data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            response = data.get("response")
            return response if isinstance(response, str) else None
        except (OSError, json.JSONDecodeError):
            return None

    def set(
        self,
        key: str,
        response: str,
        *,
        provider: str,
        model: str,
    ) -> Path:
        """Persist response text and metadata to disk."""
        path = self._entry_path(key)
        payload = {
            "key": key,
            "provider": provider,
            "model": model,
            "cached_at": datetime.now(UTC).isoformat(),
            "response": response,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return path
