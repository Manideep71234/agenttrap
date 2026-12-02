"""Unit tests for Phase 1 scaffold: config, logging, disk cache, and CLI."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from agenttrap.cache import DiskLLMCache
from agenttrap.cli import app
from agenttrap.config import load_config
from agenttrap.logging_utils import ensure_task_run_dir, setup_logging

runner = CliRunner()


def test_load_config_defaults() -> None:
    cfg = load_config("config.yaml")
    assert cfg.repo.name == "itsdangerous"
    assert cfg.repo.base_commit == "672971d66a2ef9f85151e53283113f33d642dabd"
    assert cfg.synthesis.enable_concurrency_traps is False
    assert len(cfg.llm.providers) == 3
    assert cfg.llm.providers[0].name == "groq"


def test_disk_llm_cache_roundtrip(tmp_path: Path) -> None:
    cache = DiskLLMCache(tmp_path / "llm_cache")
    key1 = cache.compute_key("groq", "llama-3.3-70b-versatile", "sys", "usr", 0.2)
    key2 = cache.compute_key("groq", "llama-3.3-70b-versatile", "sys", "usr", 0.2)
    key3 = cache.compute_key("groq", "llama-3.3-70b-versatile", "sys", "usr2", 0.2)
    assert key1 == key2
    assert key1 != key3
    assert cache.get(key1) is None

    cache.set(key1, '{"ok": true}', provider="groq", model="llama-3.3-70b-versatile")
    assert cache.get(key1) == '{"ok": true}'


def test_logging_and_task_run_dir(tmp_path: Path) -> None:
    logger = setup_logging(tmp_path)
    logger.info("hello phase 1")
    assert (tmp_path / "agenttrap.jsonl").exists()

    task_dir = ensure_task_run_dir(tmp_path, "task-001")
    assert task_dir.exists()
    assert task_dir.name == "task-001"


def test_cli_help_and_subcommands() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("analyze", "generate", "validate", "build", "report"):
        assert cmd in result.stdout
