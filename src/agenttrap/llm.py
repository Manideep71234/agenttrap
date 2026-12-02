"""Unified LLM provider interface with rate limiting, backoff, fallback, and disk cache."""

from __future__ import annotations

import logging
import os
import time
from collections import deque
from dataclasses import dataclass
from typing import Protocol

from google import genai
from google.genai import types as genai_types
from groq import Groq

from agenttrap.cache import DiskLLMCache
from agenttrap.config import LLMConfig, LLMProviderConfig

logger = logging.getLogger("agenttrap.llm")


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider call fails."""


class LLMBackend(Protocol):
    """Protocol for a single LLM provider backend."""

    def list_models(self) -> set[str]:
        """Return the set of model IDs available from this provider."""
        ...

    def complete(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        """Send prompts and return raw text completion."""
        ...


@dataclass
class RateLimiter:
    """In-memory RPM and RPD tracker for free-tier quotas."""

    rpm_limit: int
    rpd_limit: int
    _minute_window: deque[float] | None = None
    _day_count: int = 0
    _day_start: float = 0.0

    def __post_init__(self) -> None:
        self._minute_window = deque()
        self._day_start = time.monotonic()

    def acquire(self) -> None:
        """Enforce RPD cap and sleep if RPM window is full."""
        now = time.monotonic()
        if now - self._day_start >= 86400.0:
            self._day_start = now
            self._day_count = 0
        if self._day_count >= self.rpd_limit:
            raise LLMProviderError(f"Daily quota RPD limit ({self.rpd_limit}) reached.")

        assert self._minute_window is not None
        while self._minute_window and now - self._minute_window[0] >= 60.0:
            self._minute_window.popleft()

        if len(self._minute_window) >= self.rpm_limit:
            sleep_for = 60.0 - (now - self._minute_window[0]) + 0.1
            if sleep_for > 0:
                logger.info("Rate limit RPM=%d reached; sleeping %.2fs", self.rpm_limit, sleep_for)
                time.sleep(sleep_for)
            now = time.monotonic()
            while self._minute_window and now - self._minute_window[0] >= 60.0:
                self._minute_window.popleft()

        self._minute_window.append(time.monotonic())
        self._day_count += 1


class GroqBackend:
    """Groq API backend using the official groq SDK."""

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or os.environ.get("GROQ_API_KEY", "")
        if not key:
            raise LLMProviderError("GROQ_API_KEY is not set.")
        self._client = Groq(api_key=key)

    def list_models(self) -> set[str]:
        """Return available Groq model IDs."""
        models = self._client.models.list()
        return {m.id for m in models.data if getattr(m, "id", None)}

    def complete(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        resp = self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            response_format={"type": "json_object"},
        )
        content = resp.choices[0].message.content
        if not content:
            raise LLMProviderError(f"Empty response from Groq model {model}")
        return content


class GeminiBackend:
    """Google Gemini API backend using the official google-genai SDK."""

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
        if not key:
            raise LLMProviderError("GEMINI_API_KEY is not set.")
        self._client = genai.Client(api_key=key)

    def list_models(self) -> set[str]:
        """Return available Gemini model IDs (normalized without `models/` prefix)."""
        ids: set[str] = set()
        for m in self._client.models.list():
            name = getattr(m, "name", "") or ""
            if name:
                ids.add(name.removeprefix("models/"))
        return ids

    def complete(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        cfg = genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            response_mime_type="application/json",
        )
        resp = self._client.models.generate_content(
            model=model,
            contents=user_prompt,
            config=cfg,
        )
        text = getattr(resp, "text", None)
        if not text:
            raise LLMProviderError(f"Empty response from Gemini model {model}")
        return text


class ProviderRouter:
    """Routes completion requests across fallback providers with disk caching and backoff."""

    def __init__(
        self,
        llm_config: LLMConfig,
        cache: DiskLLMCache | None = None,
        backends: dict[str, LLMBackend] | None = None,
    ) -> None:
        self.config = llm_config
        self.cache = cache or DiskLLMCache(llm_config.cache_dir)
        self._custom_backends = backends
        self._limiters: dict[tuple[str, str], RateLimiter] = {
            (p.name, p.model): RateLimiter(rpm_limit=p.rpm_limit, rpd_limit=p.rpd_limit)
            for p in llm_config.providers
        }

    def _get_backend(self, provider_name: str) -> LLMBackend:
        if self._custom_backends is not None:
            if provider_name not in self._custom_backends:
                raise LLMProviderError(f"No backend registered for {provider_name}")
            return self._custom_backends[provider_name]
        if provider_name == "groq":
            return GroqBackend()
        if provider_name == "gemini":
            return GeminiBackend()
        raise LLMProviderError(f"Unknown LLM provider: {provider_name}")

    def validate_models(self) -> None:
        """Validate every configured model against its provider's list-models API."""
        for p_cfg in self.config.providers:
            backend = self._get_backend(p_cfg.name)
            available = backend.list_models()
            if p_cfg.model not in available:
                sample = sorted(available)[:8]
                raise LLMProviderError(
                    f"Configured model '{p_cfg.model}' not found on provider '{p_cfg.name}'. "
                    f"Available sample: {sample}"
                )
        logger.info(
            "Validated %d configured LLM model(s) via provider APIs", len(self.config.providers)
        )

    def _call_with_backoff(
        self,
        provider_cfg: LLMProviderConfig,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
    ) -> str:
        backend = self._get_backend(provider_cfg.name)
        limiter = self._limiters[(provider_cfg.name, provider_cfg.model)]
        last_err: Exception | None = None
        for attempt in range(self.config.max_retries):
            try:
                limiter.acquire()
                return backend.complete(
                    model=provider_cfg.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                )
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                backoff = min(2.0**attempt, 16.0)
                logger.warning(
                    "Provider %s/%s failed (attempt %d/%d): %s; sleeping %.1fs",
                    provider_cfg.name,
                    provider_cfg.model,
                    attempt + 1,
                    self.config.max_retries,
                    exc,
                    backoff,
                )
                if attempt + 1 < self.config.max_retries:
                    time.sleep(backoff)
        raise LLMProviderError(f"{provider_cfg.name}/{provider_cfg.model} failed: {last_err}")

    def complete(self, system_prompt: str, user_prompt: str) -> tuple[str, str]:
        """Return (response_text, provider_model_used), using disk cache first."""
        for p_cfg in self.config.providers:
            key = self.cache.compute_key(
                p_cfg.name,
                p_cfg.model,
                system_prompt,
                user_prompt,
                self.config.temperature,
            )
            cached = self.cache.get(key)
            if cached is not None:
                logger.info("LLM cache hit for %s/%s (%s)", p_cfg.name, p_cfg.model, key[:10])
                return cached, f"{p_cfg.name}/{p_cfg.model} (cached)"

        errors: list[str] = []
        for p_cfg in self.config.providers:
            try:
                raw = self._call_with_backoff(
                    p_cfg, system_prompt, user_prompt, self.config.temperature
                )
                key = self.cache.compute_key(
                    p_cfg.name,
                    p_cfg.model,
                    system_prompt,
                    user_prompt,
                    self.config.temperature,
                )
                self.cache.set(key, raw, provider=p_cfg.name, model=p_cfg.model)
                return raw, f"{p_cfg.name}/{p_cfg.model}"
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{p_cfg.name}/{p_cfg.model}: {exc}")

        raise LLMProviderError("All LLM providers failed: " + " | ".join(errors))
