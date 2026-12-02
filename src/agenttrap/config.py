"""Configuration loading from .env and config.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field


class RepoConfig(BaseModel):
    """Target repository configuration."""

    url: str
    name: str
    base_commit: str
    python_version: str = "3.12"
    source_dir: str = "src"


class LLMProviderConfig(BaseModel):
    """Single LLM provider configuration."""

    name: str
    model: str
    rpm_limit: int = 20
    rpd_limit: int = 500


class LLMConfig(BaseModel):
    """LLM fallback chain and caching configuration."""

    providers: list[LLMProviderConfig] = Field(default_factory=list)
    max_retries: int = 3
    temperature: float = 0.2
    cache_dir: str = "runs/llm_cache"


class SynthesisConfig(BaseModel):
    """Task synthesis parameters."""

    target_tasks: int = 15
    enable_concurrency_traps: bool = False
    seed: int = 42


class VerifierConfig(BaseModel):
    """Three-layer verifier parameters."""

    partial_scores: bool = False
    hypothesis_max_examples: int = 300
    hypothesis_seed: int = 20261202
    hypothesis_deadline_ms: int = 500
    agent_timeout_sec: float = 300.0
    verifier_timeout_sec: float = 120.0


class ValidationConfig(BaseModel):
    """5-gate validation harness parameters."""

    tfidf_max_similarity: float = 0.70
    min_mutation_kill_rate: float = 0.80
    oracle_flakiness_runs: int = 5
    nop_flakiness_runs: int = 3
    docker_image_tag: str = "agenttrap-itsdangerous:py312"


class PathsConfig(BaseModel):
    """Workspace paths."""

    runs_dir: str = "runs"
    dataset_dir: str = "dataset"
    cache_repos_dir: str = ".cache_repos"


class AgentTrapConfig(BaseModel):
    """Top-level AgentTrap configuration."""

    repo: RepoConfig
    llm: LLMConfig = Field(default_factory=LLMConfig)
    synthesis: SynthesisConfig = Field(default_factory=SynthesisConfig)
    verifier: VerifierConfig = Field(default_factory=VerifierConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)


def load_config(
    config_path: str | Path = "config.yaml",
    env_path: str | Path = ".env",
) -> AgentTrapConfig:
    """Load environment variables from .env and settings from config.yaml."""
    env_file = Path(env_path)
    if env_file.exists():
        load_dotenv(dotenv_path=env_file, override=False)
    else:
        load_dotenv(override=False)

    cfg_file = Path(config_path)
    if not cfg_file.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_file}")

    raw: dict[str, Any] = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {}
    return AgentTrapConfig.model_validate(raw)
