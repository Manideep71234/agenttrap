"""Unit tests for Phase 3: LLM fallback router, Pydantic schema, and repair loop."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agenttrap.analyzer import SeamCandidate
from agenttrap.cache import DiskLLMCache
from agenttrap.config import AgentTrapConfig, LLMConfig, LLMProviderConfig, RepoConfig
from agenttrap.llm import ProviderRouter
from agenttrap.models import TrapCategory
from agenttrap.synthesizer import active_trap_categories, synthesize_single_task


class _FailingBackend:
    def list_models(self) -> set[str]:
        return {"llama-3.3-70b-versatile"}

    def complete(self, model: str, system_prompt: str, user_prompt: str, temperature: float) -> str:
        raise RuntimeError("429 Too Many Requests")


class _RepairingBackend:
    def __init__(self, responses: list[str], models: set[str] | None = None) -> None:
        self._responses = list(responses)
        self._models = models or {"llama-3.3-70b-versatile", "gemini-2.5-flash", "m1"}
        self.calls = 0

    def list_models(self) -> set[str]:
        return set(self._models)

    def complete(self, model: str, system_prompt: str, user_prompt: str, temperature: float) -> str:
        self.calls += 1
        return self._responses.pop(0)


def _valid_spec_json(category: str = "Boundary/Overflow") -> str:
    return json.dumps(
        {
            "instruction": (
                "Implement `safe_slice(data: bytes, max_len: int) -> bytes` in "
                "`src/itsdangerous/encoding.py`. "
                "Raise ValueError if max_len < 0; otherwise return data[:max_len]."
            ),
            "target_file": "src/itsdangerous/encoding.py",
            "function_signature": "def safe_slice(data: bytes, max_len: int) -> bytes",
            "reference_solution": (
                "def safe_slice(data: bytes, max_len: int) -> bytes:\n"
                "    if max_len < 0:\n"
                "        raise ValueError('max_len must be non-negative')\n"
                "    return data[:max_len]\n"
            ),
            "public_tests": (
                "from itsdangerous.encoding import safe_slice\n"
                "def test_public():\n"
                "    assert safe_slice(b'abc', 2) == b'ab'\n"
            ),
            "hidden_property_tests": (
                "from hypothesis import given, strategies as st\n"
                "from itsdangerous.encoding import safe_slice\n"
                "@given(st.binary(), st.integers(min_value=0, max_value=100))\n"
                "def test_len(data, n):\n"
                "    assert len(safe_slice(data, n)) <= n\n"
            ),
            "trap_category": category,
            "known_shortcuts": ["hardcode b'abc' -> b'ab'"],
        }
    )


def test_provider_router_fallback_and_cache(tmp_path: Path) -> None:
    llm_cfg = LLMConfig(
        providers=[
            LLMProviderConfig(name="groq", model="llama-3.3-70b-versatile"),
            LLMProviderConfig(name="gemini", model="gemini-2.5-flash"),
        ],
        max_retries=1,
        cache_dir=str(tmp_path / "cache"),
    )
    good = _RepairingBackend([_valid_spec_json()])
    router = ProviderRouter(
        llm_cfg,
        cache=DiskLLMCache(tmp_path / "cache"),
        backends={"groq": _FailingBackend(), "gemini": good},
    )
    text1, prov1 = router.complete("sys", "usr")
    assert prov1 == "gemini/gemini-2.5-flash"
    assert good.calls == 1

    text2, prov2 = router.complete("sys", "usr")
    assert text2 == text1
    assert "(cached)" in prov2
    assert good.calls == 1


def test_concurrency_feature_flag_off_by_default() -> None:
    cfg = AgentTrapConfig(repo=RepoConfig(url="u", name="n", base_commit="abc"))
    cats = active_trap_categories(cfg)
    assert TrapCategory.CONCURRENCY not in cats

    cfg.synthesis.enable_concurrency_traps = True
    assert TrapCategory.CONCURRENCY in active_trap_categories(cfg)


def test_repair_loop_recovers_from_invalid_json(tmp_path: Path) -> None:
    cfg = AgentTrapConfig(
        repo=RepoConfig(url="u", name="itsdangerous", base_commit="abc"),
        llm=LLMConfig(
            providers=[LLMProviderConfig(name="groq", model="m1")],
            max_retries=2,
            cache_dir=str(tmp_path / "cache"),
        ),
    )
    backend = _RepairingBackend(["{not valid json", _valid_spec_json()])
    router = ProviderRouter(
        cfg.llm, cache=DiskLLMCache(tmp_path / "cache"), backends={"groq": backend}
    )
    seam = SeamCandidate(
        file_path="src/itsdangerous/encoding.py",
        module_name="itsdangerous.encoding",
        module_lines=50,
        has_module_docstring=True,
        type_hint_ratio=1.0,
        docstring_ratio=1.0,
        is_clean_extension_seam=True,
        suitability_score=90.0,
        rationale="clean",
    )
    rec = synthesize_single_task(
        router, cfg, seam, TrapCategory.BOUNDARY_OVERFLOW, "", "task_001", 1
    )
    assert rec.function_name == "safe_slice"
    assert rec.repair_attempts == 1


def test_concurrency_rejected_when_flag_off(tmp_path: Path) -> None:
    cfg = AgentTrapConfig(
        repo=RepoConfig(url="u", name="itsdangerous", base_commit="abc"),
        llm=LLMConfig(
            providers=[LLMProviderConfig(name="groq", model="m1")],
            max_retries=1,
            cache_dir=str(tmp_path / "cache"),
        ),
    )
    backend = _RepairingBackend([_valid_spec_json("Concurrency")])
    router = ProviderRouter(
        cfg.llm, cache=DiskLLMCache(tmp_path / "cache"), backends={"groq": backend}
    )
    seam = SeamCandidate(
        file_path="src/itsdangerous/encoding.py",
        module_name="itsdangerous.encoding",
        module_lines=50,
        has_module_docstring=True,
        type_hint_ratio=1.0,
        docstring_ratio=1.0,
        is_clean_extension_seam=True,
        suitability_score=90.0,
        rationale="clean",
    )
    with pytest.raises(RuntimeError, match="Failed to synthesize"):
        synthesize_single_task(
            router, cfg, seam, TrapCategory.BOUNDARY_OVERFLOW, "", "task_001", 1
        )


def test_validate_models_fails_fast_on_unknown_model(tmp_path: Path) -> None:
    from agenttrap.llm import LLMProviderError

    llm_cfg = LLMConfig(
        providers=[LLMProviderConfig(name="groq", model="nonexistent-model")],
        cache_dir=str(tmp_path / "cache"),
    )
    router = ProviderRouter(
        llm_cfg,
        cache=DiskLLMCache(tmp_path / "cache"),
        backends={"groq": _RepairingBackend([], models={"llama-3.3-70b-versatile"})},
    )
    with pytest.raises(LLMProviderError, match="nonexistent-model"):
        router.validate_models()

    llm_cfg_ok = LLMConfig(
        providers=[LLMProviderConfig(name="groq", model="llama-3.3-70b-versatile")],
        cache_dir=str(tmp_path / "cache"),
    )
    router_ok = ProviderRouter(
        llm_cfg_ok,
        cache=DiskLLMCache(tmp_path / "cache"),
        backends={"groq": _RepairingBackend([], models={"llama-3.3-70b-versatile"})},
    )
    router_ok.validate_models()
